import hashlib
import hmac
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .engine import audit
from .invariants.rules import local_start
from .masking import mask


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(sequence, previous, input_hash, payload):
    return hashlib.sha256(canonical([sequence, previous, input_hash, payload]).encode()).hexdigest()


class Conflict(ValueError):
    pass


class AuditLog:
    def __init__(self, path):
        self.path = path
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS audit (
                    seq INTEGER PRIMARY KEY, call_id TEXT NOT NULL, version TEXT NOT NULL,
                    input_hash TEXT NOT NULL, payload TEXT NOT NULL, hash TEXT NOT NULL,
                    UNIQUE(call_id, version)
                );
                CREATE TABLE IF NOT EXISTS contact (
                    call_id TEXT NOT NULL, version TEXT NOT NULL, borrower TEXT NOT NULL, day TEXT NOT NULL,
                    PRIMARY KEY(call_id, version)
                );
                CREATE INDEX IF NOT EXISTS contact_day ON contact(version, borrower, day);
                CREATE TABLE IF NOT EXISTS action_event (
                    version TEXT NOT NULL, action_key TEXT NOT NULL, PRIMARY KEY(version, action_key)
                );
                CREATE TABLE IF NOT EXISTS reviews (
                    seq INTEGER PRIMARY KEY, audit_seq INTEGER NOT NULL REFERENCES audit(seq),
                    decision TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def submit(self, call, policy, detector):
        version = policy["version"]
        day = local_start(call, policy).date().isoformat()
        input_hash = hashlib.sha256(canonical(call.model_dump(mode="json")).encode()).hexdigest()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT input_hash, payload FROM audit WHERE call_id=? AND version=?", (call.call_id, version)
            ).fetchone()
            if existing:
                if not hmac.compare_digest(existing[0], input_hash):
                    raise Conflict("Call ID already exists with different input under this policy version")
                return json.loads(existing[1])

            db.execute("INSERT INTO contact VALUES (?, ?, ?, ?)", (call.call_id, version, call.borrower_id, day))
            count = db.execute(
                "SELECT COUNT(*) FROM contact WHERE version=? AND borrower=? AND day=?",
                (version, call.borrower_id, day),
            ).fetchone()[0]
            seen = []
            for key in {e.reference for e in call.events if e.type == "action_executed"}:
                row = db.execute("INSERT OR IGNORE INTO action_event VALUES (?, ?)", (version, key))
                if not row.rowcount:
                    seen.append(key)
            result = audit(call, policy, detector, count=count, prior_actions=seen)
            last = db.execute("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
            sequence, previous = (last[0] + 1, last[1]) if last else (1, "")
            trace = [
                {"seq": e.seq, "speaker": e.speaker, "text": mask(e.text), "type": e.type,
                 "at": e.at.isoformat()}
                for e in call.events
            ]
            actions = []
            if result["verdict"] != "PASS":
                actions.append("human_review")
            if any(i["status"] == "FAIL" and i["severity"] == "Critical" for i in result["checks"].values()):
                actions += ["alert", "hold_borrower"]
            result.update(call_id=call.call_id, policy_version=version, seq=sequence, trace=trace,
                          started_at=call.started_at.isoformat(), actions=actions)
            payload = canonical(result)
            db.execute("INSERT INTO audit VALUES (?, ?, ?, ?, ?, ?)", (
                sequence, call.call_id, version, input_hash, payload, digest(sequence, previous, input_hash, payload)
            ))
            return result

    def results(self):
        with self.connection() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT payload FROM audit ORDER BY seq")]

    def review(self, seq, decision):
        if decision not in {"confirm", "dismiss"}:
            raise ValueError("Invalid review decision")
        with self.connection() as db:
            if db.execute("SELECT 1 FROM audit WHERE seq=?", (seq,)).fetchone() is None:
                raise LookupError("Audit record not found")
            db.execute("INSERT INTO reviews(audit_seq, decision) VALUES (?, ?)", (seq, decision))

    def reviews(self):
        with self.connection() as db:
            return dict(db.execute("SELECT audit_seq, decision FROM reviews ORDER BY seq"))

    def head(self):
        with self.connection() as db:
            last = db.execute("SELECT seq, hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        return tuple(last) if last else (0, "")

    def verify(self, anchor=None):
        expected_seq, previous = 1, ""
        anchor_found = anchor is None or tuple(anchor) == (0, "")
        with self.connection() as db:
            for seq, call_id, version, input_hash, payload, recorded in db.execute(
                "SELECT seq, call_id, version, input_hash, payload, hash FROM audit ORDER BY seq"
            ):
                if seq != expected_seq or recorded != digest(seq, previous, input_hash, payload):
                    return False
                record = json.loads(payload)
                if (record["seq"], record["call_id"], record["policy_version"]) != (seq, call_id, version):
                    return False
                if anchor is not None and (seq, recorded) == tuple(anchor):
                    anchor_found = True
                expected_seq, previous = seq + 1, recorded
        return anchor_found
