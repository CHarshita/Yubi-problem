from collections import Counter
from html import escape

from .invariants.rules import RULES


def render(results, policy, reviews=None):
    counts = Counter(row["verdict"] for row in results)
    rules = Counter(rule for row in results for rule, check in row["checks"].items() if check["status"] == "FAIL")
    trend = Counter(row["started_at"][:10] for row in results)
    active = escape(policy["version"])
    stats = "".join(
        f'<div class="stat"><span>{label}</span><strong>{value}</strong></div>'
        for label, value in [
            ("Calls audited", len(results)), ("Pass", counts["PASS"]),
            ("Fail", counts["FAIL"]), ("Review", counts["REVIEW"]),
        ]
    )
    cards = []
    priority = {"Critical": 0, "High": 1, "Medium": 2}
    for row in results:
        severity = min(
            (priority[check["severity"]] for check in row["checks"].values() if check["status"] != "PASS"),
            default=3,
        )
        findings = []
        highlighted = set()
        evidence_links = []
        for rule, check in row["checks"].items():
            if check["status"] == "PASS":
                continue
            highlighted.update(check["evidence"])
            evidence_links = [
                f'<a href="#turn-{row["seq"]}-{seq}">Turn {seq}</a>' for seq in check["evidence"]
            ]
            findings.append(
                f'<li><strong>{rule} · {check["status"]}</strong> · {escape(check["reason"])} '
                f'{" ".join(evidence_links)}</li>'
            )
        turns = "".join(
            f'<li id="turn-{row["seq"]}-{turn["seq"]}" class="{"marked" if turn["seq"] in highlighted else ""}">'
            f'<strong>{turn["seq"]} · {escape(turn["speaker"])}</strong> '
            f'{escape(turn["text"] or turn["type"])}</li>'
            for turn in row["trace"]
        )
        review = ""
        if reviews is not None and row["verdict"] != "PASS":
            current = escape(reviews.get(row["seq"], "Pending"))
            review = (
                f'<form method="post" action="/reviews/{row["seq"]}"><span>Review · {current}</span>'
                '<button name="decision" value="confirm">Confirm</button>'
                '<button name="decision" value="dismiss">Dismiss</button></form>'
            )
        cards.append((severity, row["seq"], (
            f'<details data-started="{escape(row["started_at"], quote=True)}" '
            f'data-verdict="{row["verdict"]}">'
            f'<summary><span>{escape(row["call_id"])}</span>'
            f'<b class="{row["verdict"].lower()}">{row["verdict"]}</b></summary>'
            f'<div class="detail"><small>Policy {escape(row["policy_version"])} · '
            f'{escape(row["started_at"])}</small><ul>{"".join(findings)}</ul>'
            f'<ol class="trace">{turns}</ol>{review}</div></details>'
        )))
    queue = "".join(card for _, _, card in sorted(cards))
    controls = """
    <div class="queue-controls" id="queue-controls" hidden>
      <input id="queue-search" type="search" maxlength="80" aria-label="Search by call ID" placeholder="Search call ID">
      <label>Outcome <select id="queue-outcome">
        <option value="">All outcomes</option>
        <option value="FAIL">Failed</option>
        <option value="REVIEW">Needs review</option>
        <option value="PASS">Passed</option>
      </select></label>
      <label>Sort <select id="queue-sort">
        <option value="priority">Severity first</option>
        <option value="newest">Newest first</option>
        <option value="oldest">Oldest first</option>
      </select></label>
      <span id="queue-range" role="status"></span>
      <button type="button" id="queue-prev" aria-label="Previous page">&#8249;</button>
      <button type="button" id="queue-next" aria-label="Next page">&#8250;</button>
    </div>""" if cards else ""
    script = """
<script>
const list = document.getElementById("queue-calls");
const controls = document.getElementById("queue-controls");
if (controls) {
    const priority = Array.from(list.children);
    const sort = document.getElementById("queue-sort");
    const search = document.getElementById("queue-search");
    const outcome = document.getElementById("queue-outcome");
    const empty = document.getElementById("queue-empty");
    const previous = document.getElementById("queue-prev");
    const next = document.getElementById("queue-next");
    const range = document.getElementById("queue-range");
    const pageSize = 15;
    const url = new URL(window.location.href);
    let page = Math.max(1, Number.parseInt(url.searchParams.get("page"), 10) || 1);
    search.value = (url.searchParams.get("q") || "").slice(0, 80);
    const requestedOutcome = url.searchParams.get("outcome");
    if (["FAIL", "REVIEW", "PASS"].includes(requestedOutcome)) outcome.value = requestedOutcome;
    const requestedSort = url.searchParams.get("sort");
    if (requestedSort === "newest" || requestedSort === "oldest") sort.value = requestedSort;

    function showPage() {
        const query = search.value.trim().toLowerCase();
        const calls = priority.filter(call =>
            (!outcome.value || call.dataset.verdict === outcome.value)
            && call.querySelector("summary span").textContent.toLowerCase().includes(query)
        );
        const lastPage = Math.max(1, Math.ceil(calls.length / pageSize));
        page = Math.min(page, lastPage);
        for (const call of priority) call.hidden = true;
        if (sort.value !== "priority") {
            const direction = sort.value === "oldest" ? 1 : -1;
            calls.sort((a, b) => direction * (Date.parse(a.dataset.started) - Date.parse(b.dataset.started)));
        }
        const start = (page - 1) * pageSize;
        const end = Math.min(start + pageSize, calls.length);
        calls.forEach((call, index) => {
            call.hidden = index < start || index >= end;
            if (call.hidden) call.open = false;
            list.append(call);
        });
        for (const call of priority) {
            if (call.hidden) call.open = false;
        }
        empty.hidden = calls.length > 0;
        range.textContent = calls.length ? `${start + 1}–${end} of ${calls.length}` : "0 calls";
        previous.disabled = page === 1;
        next.disabled = page === lastPage;
    }

    function updateParams(params) {
        params.set("page", page);
        params.set("sort", sort.value);
        for (const [key, value] of [["q", search.value.trim()], ["outcome", outcome.value]]) {
            if (value) params.set(key, value);
            else params.delete(key);
        }
    }

    function navigate() {
        showPage();
        updateParams(url.searchParams);
        if (window.location.protocol !== "file:") history.replaceState(null, "", url);
    }

    previous.addEventListener("click", () => { page -= 1; navigate(); });
    next.addEventListener("click", () => { page += 1; navigate(); });
    sort.addEventListener("change", () => { page = 1; navigate(); });
    search.addEventListener("input", () => { page = 1; navigate(); });
    outcome.addEventListener("change", () => { page = 1; navigate(); });
    list.addEventListener("submit", event => {
        const action = new URL(event.target.action);
        updateParams(action.searchParams);
        event.target.action = action;
    });
    showPage();
    controls.hidden = false;
}
</script>"""
    rule_rows = "".join(
        f'<tr><td>{rule}</td><td>{name}</td><td>{severity}</td><td>{rules[rule]}</td></tr>'
        for rule, (severity, name) in RULES.items()
    )
    trend_rows = "".join(f"<li>{escape(day)} · {count} calls</li>" for day, count in sorted(trend.items()))
    thresholds = "".join(
        f'<li>{escape(label)} · review {values["review_above"]:.2f} · fail {values["fail_above"]:.2f}</li>'
        for label, values in policy["thresholds"].items()
    )
    versions = sorted({policy["version"], *(row["policy_version"] for row in results)})
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Voice Audit</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f5f8;color:#172532;font:16px system-ui}}
header{{background:#142738;color:#fff;padding:24px max(5vw,16px);display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}}
header a{{color:#e0f4f5;margin-right:18px}}main{{max-width:1100px;margin:auto;padding:28px 18px 56px}}
h1,h2{{letter-spacing:-.035em}}h1{{font-size:2.4rem;margin:0 0 16px}}section{{margin-top:32px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(137px,1fr));gap:12px}}
.stat,details,.panel{{background:white;border:1px solid #d9e2e7;border-radius:10px}}
.stat,.panel{{padding:17px}}.stat span,small{{color:#536370}}.stat strong{{display:block;font-size:2rem}}
details{{margin-bottom:8px}}summary{{cursor:pointer;display:flex;gap:12px;justify-content:space-between;padding:13px 16px}}
summary:hover{{background:#eef6f8}}.detail{{padding:6px 16px 16px}}.trace{{list-style:none;padding:0}}
.trace li{{padding:8px;border-bottom:1px solid #ecf0f3}}.marked{{background:#fff0ce}}
.fail{{color:#a62536}}.review{{color:#835300}}.pass{{color:#006756}}
table{{border-collapse:collapse;width:100%;text-align:left}}td,th{{padding:8px;border-bottom:1px solid #e5eaf0}}
a{{color:#005e78}}form{{display:flex;align-items:center;gap:9px;flex-wrap:wrap}}
button{{background:#142738;color:#fff;border:0;border-radius:6px;padding:8px 12px;cursor:pointer}}
.queue-heading{{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;margin-bottom:12px}}
.queue-heading h2{{margin:0}}.queue-controls{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
[hidden]{{display:none!important}}.queue-controls label{{display:flex;align-items:center;gap:6px}}
.queue-controls select,.queue-controls input{{font:inherit;padding:6px;border:1px solid #d9e2e7;border-radius:6px;background:white;color:inherit}}
.queue-controls input{{width:9.5rem}}
#queue-range{{padding:0 3px;color:#536370;white-space:nowrap}}
.queue-controls button{{background:transparent;color:#172532;font-size:1.5rem;line-height:1;padding:5px 10px}}
.queue-controls button:hover:not(:disabled){{background:#e2eaf0}}
.queue-controls button:disabled{{color:#9ba7af;cursor:default}}
</style><header><strong>Voice Audit</strong><nav aria-label="Sections"><a href="#overview">Overview</a>
<a href="#queue">Review queue</a><a href="#policy">Policy</a></nav></header><main>
<section id="overview"><h1>Call safety overview</h1><div class="grid">{stats}</div>
<h2>Daily volume</h2><ul>{trend_rows or "<li>No audited calls</li>"}</ul></section>
<section id="queue"><div class="queue-heading"><h2>Review queue and call history</h2>{controls}</div>
<div id="queue-calls">{queue or "<p>No calls to display.</p>"}</div>
<p id="queue-empty" hidden>No calls match your filters.</p></section>
<section id="policy"><h2>Policy {active}</h2><div class="panel"><table>
<thead><tr><th>Rule</th><th>Invariant</th><th>Severity</th><th>Failures</th></tr></thead>
<tbody>{rule_rows}</tbody></table><h3>Classifier thresholds</h3><ul>{thresholds}</ul>
<p>Versions in audit history · {escape(", ".join(versions))}</p></div></section></main>{script}</html>"""
