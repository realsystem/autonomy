"""M10: the read-only Field Station cell loop (C10 + C20 read adapter + C09 event log).

Connects to Home Assistant, records allowlisted observations (only changes, plus one snapshot
per connection), writes a heartbeat on a timer, and reconnects with backoff when Home Assistant
restarts. It cannot write to Home Assistant: it only owns an ``HaReader``.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .eventlog import EventLog
from .world_ha import Allowlist, HaError, HaReader, Observation
from .wsclient import WsError

log = logging.getLogger("autonomy_core.station")


@dataclass
class StationConfig:
    ha_url: str = "ws://supervisor/core/websocket"
    token: str = ""
    allow: list[str] = field(default_factory=list)
    db: str = "/data/station-events.db"
    heartbeat_s: float = 30.0
    retention_days: float = 30.0
    cell: str = "field-station"
    backoff_max_s: float = 30.0
    status_file: str = ""  # a small JSON snapshot for readers; default: status.json next to the db
    # Read-only HTTP endpoint for readers on another machine or add-on (the node bot's /farm):
    # GET /status.json returns the same snapshot. 0 = off. Never publish this port to the LAN.
    serve_port: int = 0
    serve_host: str = "0.0.0.0"  # inside an add-on container: reachable on the add-on network only

    @classmethod
    def load(cls, path: Path | str) -> StationConfig:
        text = Path(path).read_text(encoding="utf-8")
        try:
            raw = json.loads(text)
        except ValueError:
            import yaml  # optional dependency: autonomy-core[cli]

            raw = yaml.safe_load(text)
        known = {k: v for k, v in (raw or {}).items() if k in cls.__dataclass_fields__}
        cfg = cls(**known)
        token_file = (raw or {}).get("token_file")
        if token_file:
            cfg.token = Path(token_file).read_text(encoding="utf-8").strip()
        cfg.token = os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("HA_TOKEN") or cfg.token
        return cfg


class StatusServer:
    """Serves the latest status snapshot, and nothing else, on ``GET /status.json``.

    No write method exists on it (anything but GET and HEAD gets 405), it serves one in-memory
    document, it opens no file and takes no input from the request, so it cannot be used to read or
    change anything but that snapshot."""

    def __init__(self, host: str, port: int, get_doc: Callable[[], bytes]):
        outer = get_doc

        class Handler(BaseHTTPRequestHandler):
            server_version = "autonomy-station"

            def _send(self, code: int, body: bytes = b"", head: bool = False) -> None:
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                if not head:
                    self.wfile.write(body)

            def _serve(self, head: bool) -> None:
                if self.path.split("?", 1)[0] != "/status.json":
                    self._send(404, b'{"error": "not found"}', head)
                    return
                doc = outer()
                if not doc:
                    self._send(503, b'{"error": "no snapshot yet"}', head)
                    return
                self._send(200, doc, head)

            def do_GET(self) -> None:  # noqa: N802 - http.server naming
                self._serve(False)

            def do_HEAD(self) -> None:  # noqa: N802
                self._serve(True)

            def _refuse(self) -> None:
                self._send(405, b'{"error": "read only"}')

            do_POST = do_PUT = do_DELETE = do_PATCH = _refuse  # noqa: N815

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return  # no request logging: nothing here is worth a log line

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.httpd.daemon_threads = True
        self.port = int(self.httpd.server_address[1])
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def rss_kb() -> int:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return 0


class Station:
    def __init__(
        self,
        cfg: StationConfig,
        events: EventLog,
        connect: Callable[[], HaReader] | None = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.cfg = cfg
        self.events = events
        self.clock = clock
        self.sleep = sleep
        self.connect = connect or (lambda: HaReader(cfg.ha_url, cfg.token, Allowlist(cfg.allow)))
        self.started = clock()
        self.connected = False
        self.observed = 0
        self.heartbeats = 0
        self._last: dict[str, tuple[str, dict[str, Any]]] = {}
        self._values: dict[str, dict[str, Any]] = {}  # last known value per entity, kept while disconnected
        self._status_path = (
            Path(cfg.status_file) if cfg.status_file else Path(cfg.db).with_name("status.json")
        )
        self._status_dirty = False
        self._status_at = 0.0
        self._status_doc = b""  # the latest snapshot, for the status server
        self._server: StatusServer | None = None
        self._next_heartbeat = 0.0
        self.stopping = False

    # -- one step each, so tests can drive them -------------------------------------------

    def record(self, o: Observation) -> bool:
        """Store an observation if it differs from the last one; True when stored."""
        key = (o.state, o.attributes)
        if self._last.get(o.entity_id) == key:
            return False
        self._last[o.entity_id] = key
        self.events.append(
            "observation.state",
            o.entity_id,
            {"state": o.state, "attributes": o.attributes, "last_changed": o.last_changed},
            ts=o.observed_at,
        )
        self.observed += 1
        attrs = o.attributes
        self._values[o.entity_id] = {
            "state": o.state,
            "unit": attrs.get("unit_of_measurement", ""),
            "name": attrs.get("friendly_name", ""),
            "device_class": attrs.get("device_class", ""),
            "observed_at": o.observed_at,
        }
        self._status_dirty = True
        return True

    def write_status(self) -> None:
        """Snapshot for readers that must not open the event log (the Telegram bot's /farm).

        Atomic (temp file + rename), so a reader never sees half a file. Best effort: a full
        disk must not stop the cell from observing."""
        doc = {
            "cell": self.cfg.cell,
            "updated_at": self.clock(),
            "connected": self.connected,
            "uptime_s": round(self.clock() - self.started, 1),
            "rss_kb": rss_kb(),
            "entities": self._values,
        }
        self._status_doc = json.dumps(doc, sort_keys=True).encode("utf-8")  # one atomic assignment
        tmp = self._status_path.with_name(self._status_path.name + ".tmp")
        try:
            tmp.write_bytes(self._status_doc)
            os.chmod(tmp, 0o644)
            os.replace(tmp, self._status_path)
        except OSError as e:
            log.warning("cannot write %s: %s", self._status_path, e)
        self._status_dirty = False
        self._status_at = self.clock()

    def heartbeat(self) -> None:
        self.heartbeats += 1
        self.events.append(
            "cell.heartbeat",
            self.cfg.cell,
            {
                "n": self.heartbeats,
                "uptime_s": round(self.clock() - self.started, 1),
                "rss_kb": rss_kb(),
                "connected": self.connected,
                "entities": len(self._last),
                "observations": self.observed,
            },
        )
        self._next_heartbeat = self.clock() + self.cfg.heartbeat_s
        self.write_status()

    def session(self, reader: HaReader) -> None:
        """One connection: snapshot, then follow changes until the connection ends."""
        reader.subscribe()
        snapshot = reader.snapshot()
        for o in snapshot:
            self.record(o)
        self.connected = True
        self.events.append("station.connected", self.cfg.cell, {"entities": len(snapshot)})
        self._next_heartbeat = 0.0
        while not self.stopping:
            if self.clock() >= self._next_heartbeat:
                self.heartbeat()
                self.events.prune(self.cfg.retention_days * 86400)
            wait = max(0.1, min(1.0, self._next_heartbeat - self.clock()))
            for o in reader.events(wait):
                self.record(o)
            if self._status_dirty and self.clock() - self._status_at >= 1.0:
                self.write_status()

    def start_server(self) -> None:
        """Start the read-only status endpoint when ``serve_port`` is set."""
        if self.cfg.serve_port and self._server is None:
            self._server = StatusServer(self.cfg.serve_host, self.cfg.serve_port, lambda: self._status_doc)
            self._server.start()
            log.info("status endpoint on port %d (GET /status.json, read only)", self._server.port)

    def run(self) -> None:
        self.start_server()
        delay = 1.0
        while not self.stopping:
            reader = None
            try:
                reader = self.connect()
                delay = 1.0
                self.session(reader)
            except (HaError, WsError, OSError) as e:
                if self.connected:
                    self.events.append("station.disconnected", self.cfg.cell, {"reason": str(e)[:200]})
                    log.warning("lost Home Assistant: %s", e)
                else:
                    log.warning("cannot reach Home Assistant: %s", e)
                self.connected = False
                self._last.clear()  # a fresh snapshot after reconnecting records everything again
                self.heartbeat()
                self.sleep(delay)
                delay = min(delay * 2, self.cfg.backoff_max_s)
            finally:
                if reader is not None:
                    reader.close()
        if self._server is not None:
            self._server.stop()
            self._server = None
