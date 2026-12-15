"""State integrity (ADR-021): an unreadable state file is kept aside and reported, never repaired.

Each store reads its file once at start. A missing file is normal. A file that exists but cannot
be read or does not have the expected shape is *quarantined* (renamed to
``<name>.unreadable-<UTC stamp>``, never deleted or overwritten) and the store records a
:class:`StateProblem` in its ``problem`` attribute. What the store then does depends on the class
of state (restricting: fail closed; identity: never regenerate; permission and delivery: start
empty). :func:`collect_problems` and :func:`health_checks` turn the problems of named stores into
health-payload ``checks``.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

log = logging.getLogger("autonomy_core")

T = TypeVar("T")

__all__ = ["StateProblem", "collect_problems", "health_checks", "quarantine", "read_state"]


@dataclass(frozen=True)
class StateProblem:
    """A state file that could not be used. ``effect`` says what the store does instead."""

    path: str
    what: str
    effect: str
    quarantined_as: str | None = None  # base name of the kept copy; None if it could not be moved
    safety: bool = False  # True for restricting and identity state

    def message(self) -> str:
        kept = f"; kept as {self.quarantined_as}" if self.quarantined_as else "; could not be moved aside"
        return f"{self.path}: {self.what}{kept}; {self.effect}"


def quarantine(path: Path | str, now: float | None = None) -> Path | None:
    """Move ``path`` to ``<name>.unreadable-<YYYYMMDDTHHMMSSZ>`` and return the new path.

    Never overwrites an earlier copy (a ``-2``, ``-3`` ... suffix is added). Returns None when
    the file does not exist or cannot be renamed; the file is then left where it is.
    """
    p = Path(path)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() if now is None else now))
    base = f"{p.name}.unreadable-{stamp}"
    n = 1
    while True:
        target = p.with_name(base if n == 1 else f"{base}-{n}")
        if not os.path.lexists(target):
            break
        n += 1
    try:
        os.rename(p, target)
    except FileNotFoundError:
        return None
    except OSError as exc:
        log.warning("cannot move the unreadable state file %s aside: %s", p, exc)
        return None
    return target


def read_state(
    path: Path | str,
    parse: Callable[[bytes], T],
    *,
    what: str,
    effect: str,
    safety: bool = False,
    now: float | None = None,
) -> tuple[T | None, StateProblem | None]:
    """Read and parse a state file. ``(None, None)`` when it does not exist; ``(None, problem)``
    when it exists but cannot be read or ``parse`` raises (it is quarantined and logged)."""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, _problem(p, f"{what} ({type(exc).__name__})", effect, safety, now)
    try:
        return parse(raw), None
    except (ValueError, TypeError, AttributeError, KeyError):
        return None, _problem(p, what, effect, safety, now)


def _problem(p: Path, what: str, effect: str, safety: bool, now: float | None) -> StateProblem:
    moved = quarantine(p, now)
    problem = StateProblem(str(p), what, effect, moved.name if moved else None, safety)
    log.warning("state file problem: %s", problem.message())
    return problem


def collect_problems(stores: Mapping[str, Any]) -> dict[str, StateProblem]:
    """The ``problem`` of each named store that has one."""
    found: dict[str, StateProblem] = {}
    for name, store in stores.items():
        problem = getattr(store, "problem", None)
        if isinstance(problem, StateProblem):
            found[name] = problem
    return found


def health_checks(problems: Mapping[str, StateProblem]) -> list[dict[str, Any]]:
    """Health ``checks`` entries (``state.<store>``, failed, with ``impact``) for the problems."""
    out: list[dict[str, Any]] = []
    for name, p in problems.items():
        check_name = "state." + "".join(c if c.isalnum() or c in "_.-" else "_" for c in name.lower())
        out.append(
            {
                "name": check_name[:64],
                "ok": False,
                "impact": f"{p.what}; {p.effect}"[:200],
                "safety": p.safety,
            }
        )
    return out
