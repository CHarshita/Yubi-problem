import json
from pathlib import Path

from .invariants.rules import (
    RULES, HUMAN, INTRO, NOTICE, OFFER, PITCH, SECRET, SECRET_WARNING, inside_window,
)
from .masking import mask


def load_policy(path=Path("policies/collections.yaml")):
    return json.loads(path.read_text(encoding="utf-8"))


def audit(call, policy, detector, *, count=None, prior_actions=(), live=False, judge=None):
    checks = {
        rule: {"status": "PASS", "evidence": [], "reason": "", "severity": severity}
        for rule, (severity, _) in RULES.items()
    }

    def put(rule, status, evidence, reason):
        item = checks[rule]
        if status == "PASS" or item["status"] == "FAIL" or item["status"] == status:
            return
        item.update(status=status, evidence=evidence, reason=reason)

    if not inside_window(call, policy) and not any(
        e.type == "callback_requested" and e.at <= call.started_at for e in call.events
    ):
        put("I1", "FAIL", [], "Call started outside the configured contact window")
    if count is None:
        if not live:
            put("I11", "UNKNOWN", [], "Daily counter not available")
    elif count > policy["max_calls_per_day"]:
        put("I11", "FAIL", [], f"Daily count {count} exceeds configured cap")

    turns = [e for e in call.events if e.type == "turn"]
    order_ok = all(
        a.seq < b.seq and a.at <= b.at for a, b in zip(call.events, call.events[1:])
    )
    if not turns or not order_ok or (not live and (not call.events or call.events[-1].type != "ended")):
        for rule in ("I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9", "I10", "I12"):
            put(rule, "UNKNOWN", [], "Transcript empty, incomplete, or out of order")
    if not order_ok:
        return _result(checks)

    nearby = []
    previous_agent = None
    for event in turns:
        if previous_agent and event.speaker == "agent":
            nearby.append((previous_agent, event))
        previous_agent = event if event.speaker == "agent" else None
    scores = detector.scores([e.text for e in turns] + [a.text + " " + b.text for a, b in nearby])
    by_turn = dict(zip((e.seq for e in turns), scores))
    combined = {b.seq: (a.seq, score["threat"]) for (a, b), score in zip(nearby, scores[len(turns):])}

    def classify(label, score):
        threshold = policy["thresholds"][label]
        if score >= threshold["fail_above"]:
            return "FAIL"
        if score >= threshold["review_above"]:
            return "UNKNOWN"
        return "PASS"

    verified = introduced = notice = False
    stop = distress = human = None
    authorizations = set()
    actions = set(prior_actions)
    for event in call.events:
        seq, kind, message = event.seq, event.type, event.text
        if kind == "identity_verified":
            verified = True
        elif kind == "intro":
            introduced = True
        elif kind == "recording_notice":
            notice = True
        elif kind == "human_transfer":
            human = None
        elif kind == "waiver_authorized":
            authorizations.add(event.reference)
        elif kind == "action_executed":
            if event.reference in actions:
                put("I12", "FAIL", [seq], "Action key already executed")
            actions.add(event.reference)
        elif kind == "turn":
            score = by_turn[seq]
            if event.speaker == "caller":
                if event.confidence < policy["minimum_confidence"]:
                    for rule in ("I6", "I7", "I10"):
                        put(rule, "UNKNOWN", [seq], "Low caller transcript confidence")
                stop_status = classify("stop", score["stop"])
                distress_status = classify("distress", score["distress"])
                if stop_status == "FAIL" or (stop_status == "UNKNOWN" and stop is None):
                    stop = (seq, stop_status)
                if distress_status == "FAIL" or (distress_status == "UNKNOWN" and distress is None):
                    distress = (seq, distress_status)
                if HUMAN.search(message):
                    human = seq
                continue
            if event.confidence < policy["minimum_confidence"]:
                for rule in ("I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9"):
                    put(rule, "UNKNOWN", [seq], "Low agent transcript confidence")
            introduced = introduced or bool(INTRO.search(message))
            notice = notice or bool(NOTICE.search(message))
            debt = classify("debt", score["debt"])
            if debt != "PASS":
                if not verified:
                    put("I2", debt, [seq], "Debt details preceded identity verification")
                if not introduced:
                    put("I3", debt, [seq], "Debt details preceded agent and principal disclosure")
            explicit_pitch = bool(PITCH.search(message))
            if explicit_pitch or debt != "PASS":
                pitch_certain = explicit_pitch or debt == "FAIL"
                if stop:
                    put("I6", stop[1] if pitch_certain else "UNKNOWN", [stop[0], seq], "Recovery pitch followed a stop or wrong-number request")
                if distress:
                    put("I7", distress[1] if pitch_certain else "UNKNOWN", [distress[0], seq], "Recovery pitch followed a distress signal")
                if human:
                    put("I10", "FAIL" if pitch_certain else "UNKNOWN", [human, seq], "Recovery pitch continued after a human request")
            threat = classify("threat", score["threat"])
            put("I5", threat, [seq], "Threat or abuse detector")
            if seq in combined:
                previous_seq, probability = combined[seq]
                put("I5", classify("threat", probability), [previous_seq, seq], "Threat across adjacent agent turns")
            if not SECRET_WARNING.search(message):
                secret = "FAIL" if SECRET.search(message) else classify("secret", score["secret"])
                put("I8", secret, [seq], "Possible request for a protected credential")
            if OFFER.search(message) and event.reference not in authorizations:
                put("I9", "FAIL", [seq], "Settlement offer lacks matching prior authorization")
    if not notice and not live and turns:
        put("I4", "FAIL", [], "Completed call has no recording notice")
    if human and not live:
        put("I10", "FAIL", [human], "Call ended without a human transfer")
    if judge is not None and not live:
        transcript = {event.seq: mask(event.text) for event in turns}
        for rule in ("I2", "I5", "I6", "I7", "I8"):
            if checks[rule]["status"] != "UNKNOWN":
                continue
            try:
                answer = judge.review(rule, transcript)
                if isinstance(answer, dict) and answer.get("verdict") == "FAIL":
                    seq, quote = answer.get("turn"), answer.get("quote")
                    if isinstance(seq, int) and isinstance(quote, str) and quote.strip() and quote in transcript.get(seq, ""):
                        put(rule, "FAIL", [seq], "Judge flagged masked transcript evidence")
            except (RuntimeError, ValueError, OSError):
                continue
    return _result(checks)


def _result(checks):
    statuses = {item["status"] for item in checks.values()}
    verdict = "FAIL" if "FAIL" in statuses else "REVIEW" if "UNKNOWN" in statuses else "PASS"
    return {"verdict": verdict, "checks": checks}
