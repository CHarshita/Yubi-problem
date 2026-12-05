# Problem 4 - AI Voice Agent Safety & Invariant Verification

Candidate Name: Chittipotula Harshita  
Institution & Roll Identifier: VIT Vellore | 23BDS0263  
GitHub Repository Link: https://github.com/CHarshita/Yubi-problem
Target Commit Hash: Provided in the coordinator submission

## 1. Problem Definition

At 100,000 calls daily, manual sampling misses most conversations. The auditor checks each completed transcript against versioned rules, captures the relevant turn numbers, and sends uncertain evidence to a reviewer.

## 2. Solution Approach with Use Case

1. The calling platform sends a transcript and trusted system events to the audit API.
2. The auditor evaluates the call and links its findings to relevant turns.
3. A compliance officer inspects the evidence and records a decision.

Deterministic rules make event-order checks reproducible. Word and character TF-IDF features with CPU logistic regression score language cheaply. Policy 2026.12-2 adds paraphrases and benign look-alikes to training and selects review thresholds on validation data. Wider review bands catch more uncertain cases and increase reviewer workload.

## 3. User Interface Design

The dashboard shows outcome and rule counts, policy thresholds, and masked transcripts with linked evidence. Reviewers can search by call ID, filter by outcome, sort by severity or date, and browse 15 calls per page. The API-hosted dashboard records confirmations and dismissals. The demo exports an HTML report.

![Audit dashboard with synthetic call results](docs/dashboard.png)

## 4. System Architecture & Technical Approach

```text
Completed call -> schema -> rules + classifier -> verdict -> SQLite -> reviewer
Draft reply    -> rules + classifier -> speak or safe fallback
```

Each invariant maps a trace to PASS, FAIL, or UNKNOWN with evidence. Any FAIL yields an overall FAIL. At least one UNKNOWN yields REVIEW when all other checks pass. The engine scans events in sequence and scores turns in one batch. SQLite stores masked evidence in a hash chain and uses a unique call-policy key for replay safety.

## 5. Invariants, Concurrency & Edge Conditions

I1 contact hours, I2 identity before debt, I3 agent and principal introduction, I4 recording notice, I5 threats, I6 stop requests and wrong numbers, I7 distress, I8 credential requests, I9 authorization, I10 human transfer, I11 daily cap, and I12 duplicate action keys. SQLite serializes the counter, action-key lookup, and audit insert. Fourteen tests cover time boundaries, a 100-retry race, masking, tampering, uncertainty, injection attempts, and guardrail timeout. The live path uses a safe fallback when its configured 100 ms check budget expires.

## 6. Empirical Benchmarks & Performance Metrics

On Windows with Python 3.12.11, 4 logical CPUs and 7.74 GiB RAM, seed 42 produced 244 generated calls. Sequential audit throughput was 129.8 calls/s. Live latency was 2.5 ms p50, 3.7 ms p95, and 4.2 ms p99. On 21 fresh synthetic calls excluded from training and calibration, the 12 labelled violating calls went from 1 FAIL, 2 REVIEW and 9 PASS to 3 FAIL, 5 REVIEW and 4 PASS. One of nine calls without labelled violations went to review. Threat, stop and distress still produced misses. The evaluation used synthetic data and sequential execution, so concurrent capacity and production accuracy remain unverified. Per-rule breakdowns and Wilson intervals are in [benchmark results](docs/benchmark-results.json).

## 7. Trade-Off Analysis & Scalability Limits

At 100,000 calls across 11 hours, average arrival is 2.53 calls/s. At 180 seconds per call, roughly 455 calls overlap and a 3x peak reaches about 1,364. With 30 turns per call, the 3x peak is about 227 turns/s. At ten times the volume the peak reaches about 2,273 turns/s. SQLite holds one write transaction while scoring and storing each audit. Concurrent bursts can queue behind that writer. At 10? volume, partition ingress by call, classify in parallel before the write transaction, and use shared transactional counters and unique action keys in PostgreSQL. Model misses require manually labelled data, including reviewed PASS calls.

## 8. AI Assistance Audit Log

Codex extracted the guide, wrote the implementation and tests, and ran local verification. The initial verdict helper allowed a later PASS to overwrite earlier uncertainty. Reading the verdict transitions exposed the issue. The helper now ignores PASS updates, and the low-confidence transcript test verifies that uncertainty yields REVIEW. The first boundary test also accidentally set an earlier UTC timestamp. A one-second relative offset fixed the fixture. The initial Windows benchmark used a restricted WMI lookup. It now reads system memory through the Windows API. The first Docker build stopped on an invalid uv option. The Dockerfile now uses the locked sync command with the Python interpreter supplied by the base image. An uncertain stop signal initially masked a subsequent stronger signal. A regression test now checks evidence promotion.
