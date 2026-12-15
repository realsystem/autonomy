"""ADR-021: persisted state fails in a stated direction; unreadable files are quarantined, not repaired."""

import json
import logging
import os
import re
import stat
from pathlib import Path

import pytest

from autonomy_core import ApprovalService, ControlState, Outbox, Reject, SeenStore
from autonomy_core.keys import (
    KeyUnreadable,
    encode_public_key,
    generate_private_key,
    load_or_create_private_key,
    load_private_key,
    save_private_key,
)
from autonomy_core.registry import RegistryStore
from autonomy_core.replay import Counter
from autonomy_core.state import StateProblem, collect_problems, health_checks, quarantine

# a PEM-shaped file with a broken body (built here so no key block sits in the repository)
_PEM_SHAPED = b"-----" + b"BEGIN PRIVATE KEY" + b"-----\nAAAA\n-----" + b"END PRIVATE KEY" + b"-----\n"
STAMP = r"\.unreadable-\d{8}T\d{6}Z"
BAD_CONTENTS = [
    pytest.param(b"\x00\xffnot json", id="garbage"),
    pytest.param(b"", id="empty"),
    pytest.param(b'{"all": {"kind": "ho', id="truncated"),
]


def quarantined(directory: Path, name: str) -> list[Path]:
    return sorted(
        p for p in directory.iterdir() if re.fullmatch(re.escape(name) + STAMP + r"(-\d+)?", p.name)
    )


def make_control(tmp: Path, **kw) -> ControlState:
    return ControlState(
        tmp, key=generate_private_key(), attester="svc:approval@example-pi", cell="example-pi", **kw
    )


# ---- quarantine ---------------------------------------------------------------------------------


def test_quarantine_renames_and_keeps_bytes(tmp_path):
    f = tmp_path / "state.json"
    f.write_bytes(b"damaged")
    moved = quarantine(f, now=1_700_000_000)
    assert moved is not None and not f.exists()
    assert re.fullmatch(r"state\.json\.unreadable-20231114T221320Z", moved.name)
    assert moved.read_bytes() == b"damaged"


def test_quarantine_never_overwrites_an_earlier_one(tmp_path):
    f = tmp_path / "state.json"
    names = []
    for i in range(3):
        f.write_bytes(f"v{i}".encode())
        moved = quarantine(f, now=1_700_000_000)
        assert moved is not None
        names.append(moved)
    assert len({p.name for p in names}) == 3
    assert sorted(p.read_bytes() for p in names) == [b"v0", b"v1", b"v2"]


def test_quarantine_of_a_missing_file_is_nothing(tmp_path):
    assert quarantine(tmp_path / "nope.json") is None


def test_quarantine_failure_returns_none_and_leaves_the_file(tmp_path, monkeypatch):
    f = tmp_path / "state.json"
    f.write_bytes(b"damaged")

    def boom(*_a, **_k):
        raise OSError("read-only")

    monkeypatch.setattr(os, "rename", boom)
    assert quarantine(f) is None
    assert f.read_bytes() == b"damaged"


# ---- restricting state: ControlState ------------------------------------------------------------


def test_missing_control_file_is_normal(tmp_path):
    ctl = make_control(tmp_path)
    assert ctl.problem is None
    assert ctl.blocked("agent:example") is None
    assert not (tmp_path / "control.json").exists()


@pytest.mark.parametrize("content", BAD_CONTENTS)
def test_unreadable_control_state_becomes_hold_all(tmp_path, content):
    first = make_control(tmp_path)
    first.order("hold", "all", "storm coming")
    (tmp_path / "control.json").write_bytes(content)

    ctl = make_control(tmp_path)

    why = ctl.blocked("agent:example")
    assert why is not None and "control state unreadable" in why
    assert ctl.blocked("owner:ops") is None  # owner principals stay allowed
    assert ctl.problem is not None and ctl.problem.safety is True
    assert ctl.problem.path.endswith("control.json") and "hold" in ctl.problem.effect
    q = quarantined(tmp_path, "control.json")
    assert len(q) == 1 and q[0].read_bytes() == content
    assert ctl.problem.quarantined_as == q[0].name
    # the hold was written, so a clean restart keeps it and has no problem
    again = make_control(tmp_path)
    assert again.problem is None
    assert again.blocked("agent:example") is not None


@pytest.mark.parametrize("content", [b"[]", b'{"all": 5}', b'{"all": {"kind": "hold"}}'])
def test_wrong_shape_control_state_is_unreadable_too(tmp_path, content):
    (tmp_path / "control.json").write_bytes(content)
    ctl = make_control(tmp_path)
    assert ctl.blocked("agent:example") is not None
    assert ctl.problem is not None


def test_owner_resume_clears_the_synthetic_hold(tmp_path):
    (tmp_path / "control.json").write_bytes(b"garbage")
    ctl = make_control(tmp_path)
    assert ctl.blocked("agent:example")
    ctl.order("resume", "all", "checked the quarantined file")
    assert ctl.blocked("agent:example") is None
    assert make_control(tmp_path).blocked("agent:example") is None


def test_synthetic_hold_is_in_memory_when_quarantine_fails(tmp_path, monkeypatch):
    f = tmp_path / "control.json"
    f.write_bytes(b"garbage")

    def boom(*_a, **_k):
        raise OSError("read-only")

    monkeypatch.setattr(os, "rename", boom)
    ctl = make_control(tmp_path)
    assert ctl.blocked("agent:example")  # still on hold
    assert f.read_bytes() == b"garbage"  # never overwritten
    assert ctl.problem is not None and ctl.problem.quarantined_as is None


def test_a_valid_resume_of_other_scopes_still_works(tmp_path):
    ctl = make_control(tmp_path)
    ctl.order("suspend", "agent:example", "misbehaving")
    assert make_control(tmp_path).blocked("agent:example")


# ---- permission state: approvals ---------------------------------------------------------------


@pytest.mark.parametrize("content", BAD_CONTENTS + [pytest.param(b"[1]", id="wrong-shape")])
def test_unreadable_approvals_start_empty_and_report(tmp_path, content, caplog):
    (tmp_path / "approvals.json").write_bytes(content)
    with caplog.at_level(logging.WARNING):
        svc = ApprovalService(
            tmp_path, key=generate_private_key(), attester="svc:approval@example-pi", operators=[1]
        )
    assert svc.requests == {}
    assert svc.problem is not None and svc.problem.path.endswith("approvals.json")
    assert svc.problem.safety is False
    assert len(quarantined(tmp_path, "approvals.json")) == 1
    assert "approvals.json" in caplog.text
    assert not (tmp_path / "approvals.json").exists()  # nothing overwrote it yet


def test_missing_approvals_are_normal(tmp_path):
    svc = ApprovalService(
        tmp_path, key=generate_private_key(), attester="svc:approval@example-pi", operators=[1]
    )
    assert svc.problem is None


# ---- delivery state ----------------------------------------------------------------------------


@pytest.mark.parametrize("content", BAD_CONTENTS + [pytest.param(b'{"a": 1}', id="dict")])
def test_unreadable_outbox_restarts_empty_and_reports(tmp_path, content):
    p = tmp_path / "outbox.json"
    p.write_bytes(content)
    box = Outbox(p)
    assert box.items == []
    assert box.problem is not None and len(quarantined(tmp_path, "outbox.json")) == 1
    box.add({"id": "m1"})  # the next save does not touch the quarantined copy
    assert json.loads(p.read_text()) == [{"id": "m1"}]
    assert quarantined(tmp_path, "outbox.json")[0].read_bytes() == content


def test_outbox_none_path_and_missing_file_have_no_problem(tmp_path):
    assert Outbox(None).problem is None
    assert Outbox(tmp_path / "outbox.json").problem is None


@pytest.mark.parametrize("content", BAD_CONTENTS + [pytest.param(b"[1, 2]", id="list")])
def test_unreadable_seen_ids_warn_quarantine_and_report(tmp_path, content, caplog):
    p = tmp_path / "seen.json"
    p.write_bytes(content)
    with caplog.at_level(logging.WARNING):
        seen = SeenStore(p)
    assert seen.ids == {} and seen.problem is not None
    assert len(quarantined(tmp_path, "seen.json")) == 1
    assert "seen.json" in caplog.text


@pytest.mark.parametrize("content", [b"garbage", b"", b"1.5.2"])
def test_unreadable_counter_restarts_from_start_and_reports(tmp_path, content):
    p = tmp_path / "seq"
    p.write_bytes(content)
    c = Counter(p, start=1_700_000_000)
    assert c.value == 1_700_000_000 and c.problem is not None
    assert len(quarantined(tmp_path, "seq")) == 1
    assert c.next() == 1_700_000_001


def test_counter_reads_a_good_file_and_a_missing_one(tmp_path):
    (tmp_path / "seq").write_text("41\n")
    assert Counter(tmp_path / "seq").value == 41
    assert Counter(tmp_path / "other", start=7).problem is None


# ---- registry store and the pinned root --------------------------------------------------------


def test_unreadable_registry_is_none_and_reports(tmp_path):
    (tmp_path / "registry.json").write_bytes(b"garbage")
    (tmp_path / "registry.sig.json").write_text("{}")
    store = RegistryStore(tmp_path)
    assert store.current() is None
    assert store.problem is not None and store.problem.path.endswith("registry.json")
    assert len(quarantined(tmp_path, "registry.json")) == 1


def test_missing_registry_is_normal(tmp_path):
    store = RegistryStore(tmp_path)
    assert store.current() is None and store.problem is None


@pytest.mark.parametrize("content", [b"", b"garbage", b"\xff\xfe"])
def test_unreadable_pin_is_never_overwritten_and_blocks_accept(tmp_path, content):
    pin = tmp_path / "owner-root.pub"
    pin.write_bytes(content)
    store = RegistryStore(tmp_path)
    with pytest.raises(Reject) as err:
        store.accept({}, {})
    assert "pin" in str(err.value)
    assert pin.read_bytes() == content  # not replaced by a first-use pin
    assert store.problem is not None and store.problem.safety is True


# ---- identity state: keys ----------------------------------------------------------------------


def test_save_private_key_is_private_from_creation_and_round_trips(tmp_path):
    key = generate_private_key()
    p = tmp_path / "node.key"
    save_private_key(key, p)
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert encode_public_key(load_private_key(p)) == encode_public_key(key)
    assert [f.name for f in tmp_path.iterdir()] == ["node.key"]  # no temp file left


def test_save_private_key_failure_leaves_the_old_key(tmp_path, monkeypatch):
    p = tmp_path / "node.key"
    old = generate_private_key()
    save_private_key(old, p)
    before = p.read_bytes()

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        save_private_key(generate_private_key(), p)
    assert p.read_bytes() == before


def test_load_or_create_creates_only_when_missing(tmp_path):
    p = tmp_path / "keys" / "node.key"
    created = load_or_create_private_key(p)
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    again = load_or_create_private_key(p)
    assert encode_public_key(again) == encode_public_key(created)


@pytest.mark.parametrize("content", [b"", b"garbage", _PEM_SHAPED])
def test_load_or_create_never_regenerates_a_damaged_key(tmp_path, content):
    p = tmp_path / "node.key"
    p.write_bytes(content)
    with pytest.raises(KeyUnreadable) as err:
        load_or_create_private_key(p)
    assert isinstance(err.value, ValueError)
    assert p.read_bytes() == content
    assert [f.name for f in tmp_path.iterdir()] == ["node.key"]


def test_load_or_create_refuses_a_directory_and_a_non_ed25519_key(tmp_path):
    (tmp_path / "dir.key").mkdir()
    with pytest.raises(KeyUnreadable):
        load_or_create_private_key(tmp_path / "dir.key")
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    rsa_pem = rsa.generate_private_key(65537, 2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    (tmp_path / "rsa.key").write_bytes(rsa_pem)
    with pytest.raises(KeyUnreadable):
        load_or_create_private_key(tmp_path / "rsa.key")
    assert (tmp_path / "rsa.key").read_bytes() == rsa_pem


# ---- collecting problems for health ------------------------------------------------------------


def test_collect_problems_and_health_checks(tmp_path):
    (tmp_path / "control.json").write_bytes(b"garbage")
    (tmp_path / "outbox.json").write_bytes(b"garbage")
    stores = {
        "control": make_control(tmp_path),
        "outbox": Outbox(tmp_path / "outbox.json"),
        "seen": SeenStore(tmp_path / "seen.json"),  # missing: no problem
    }
    problems = collect_problems(stores)
    assert set(problems) == {"control", "outbox"}
    assert all(isinstance(p, StateProblem) for p in problems.values())
    checks = health_checks(problems)
    by_name = {c["name"]: c for c in checks}
    assert set(by_name) == {"state.control", "state.outbox"}
    for c in checks:
        assert c["ok"] is False and c["impact"]
        assert re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", c["name"])
    assert by_name["state.control"]["safety"] is True
    assert by_name["state.outbox"]["safety"] is False
    assert health_checks({}) == []
