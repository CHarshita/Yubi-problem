import asyncio
import json
import math
import os
import platform
from collections import Counter
from pathlib import Path
from time import perf_counter

from .api import live_check
from .audit_log import AuditLog
from .classifier.train import train
from .engine import load_policy
from .invariants.rules import RULES
from .report import render
from .schema import LiveRequest
from .simulate.fresh import fresh_calls
from .simulate.generator import generate


def rate(numerator, denominator):
    if not denominator:
        return {"rate": None, "wilson_95": None, "n": 0}
    p = numerator / denominator
    z = 1.95996398454
    divisor = 1 + z * z / denominator
    center = (p + z * z / (2 * denominator)) / divisor
    radius = z * math.sqrt(p * (1 - p) / denominator + z * z / (4 * denominator ** 2)) / divisor
    return {"rate": p, "wilson_95": [max(0, center - radius), min(1, center + radius)], "n": denominator}


def evaluate(log, dataset, policy, detector):
    counts = {rule: Counter() for rule in RULES}
    verdicts = Counter()
    labelled_calls = Counter()
    unlabelled_calls = Counter()
    start = perf_counter()
    for call, expected in dataset:
        result = log.submit(call, policy, detector)
        verdicts[result["verdict"]] += 1
        outcomes = labelled_calls if expected else unlabelled_calls
        outcomes[result["verdict"]] += 1
        for rule, item in result["checks"].items():
            label = rule in expected
            failure = item["status"] == "FAIL"
            if label:
                counts[rule][item["status"]] += 1
            counts[rule]["tp"] += label and failure
            counts[rule]["fp"] += not label and failure
            counts[rule]["fn"] += label and not failure
            counts[rule]["unknown"] += item["status"] == "UNKNOWN"
    elapsed = perf_counter() - start
    total = len(dataset)
    outcomes = ("FAIL", "REVIEW", "PASS")
    return {
        "calls": total, "calls_per_second": total / elapsed,
        "labelled_violation_calls": {outcome: labelled_calls[outcome] for outcome in outcomes},
        "calls_without_labelled_violations": {outcome: unlabelled_calls[outcome] for outcome in outcomes},
        "verdicts": dict(verdicts), "human_queue_rate": (verdicts["FAIL"] + verdicts["REVIEW"]) / total,
        "rules": {
            rule: {
                "precision": rate(c["tp"], c["tp"] + c["fp"]),
                "recall": rate(c["tp"], c["tp"] + c["fn"]),
                "fnr": rate(c["fn"], c["tp"] + c["fn"]),
                "unknown": c["unknown"],
                "labelled_violations": {"FAIL": c["FAIL"], "REVIEW": c["UNKNOWN"], "PASS": c["PASS"]},
            }
            for rule, c in counts.items()
        },
    }


async def measure_live(calls, policy, detector):
    delays = []
    decisions = Counter()
    for call, _ in calls:
        draft_index = max(index for index, event in enumerate(call.events) if event.speaker == "agent")
        request = LiveRequest(
            call=call.model_copy(update={"events": call.events[:draft_index]}), draft=call.events[draft_index]
        )
        start = perf_counter()
        verdict = await live_check(request, policy, detector)
        delays.append((perf_counter() - start) * 1000)
        decisions[verdict["decision"]] += 1
    delays.sort()
    return {
        "ms": {f"p{p}": delays[math.ceil(len(delays) * p / 100) - 1] for p in (50, 95, 99)},
        "decisions": dict(decisions),
    }


def memory_bytes():
    if platform.system() == "Windows":
        import ctypes
        from ctypes import wintypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
                (name, ctypes.c_ulonglong) for name in
                ("total_phys", "avail_phys", "total_page", "avail_page",
                 "total_virtual", "avail_virtual", "avail_extended_virtual")
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise ctypes.WinError()
        return status.total_phys
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")


def benchmark(folder=Path("artifacts")):
    from tempfile import TemporaryDirectory
    from uuid import uuid4

    folder.mkdir(parents=True, exist_ok=True)
    detector, _, validation = train()
    policy = load_policy()
    generated = list(generate())
    held = list(generate(held_out=True))
    with TemporaryDirectory(dir=folder) as temp:
        log = AuditLog(Path(temp) / "audit.sqlite")
        results = {
            "environment": {"cpu": platform.processor() or platform.machine(), "logical_cpus": os.cpu_count(),
                            "ram_bytes": memory_bytes(), "python": platform.python_version(), "seed": 42},
            "classifier_validation": validation,
            "generated": evaluate(log, generated, policy, detector),
            "held_out": evaluate(log, held, policy, detector),
            "fresh_held_out": evaluate(log, fresh_calls(), policy, detector),
            "live": asyncio.run(measure_live(generated, policy, detector)),
            "estimated_cost_per_100k": {"llm_api_usd": 0, "human_and_compute": "Depends on local rates"},
        }
        assert log.verify(log.head())
        (folder / "report.html").write_text(render(log.results(), policy), encoding="utf-8")
        (folder / "audit-anchor.json").write_text(json.dumps(log.head()) + "\n", encoding="utf-8")
        destination = folder / ("audit-" + uuid4().hex[:8] + ".sqlite")
        (Path(temp) / "audit.sqlite").replace(destination)
    (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    benchmark()
