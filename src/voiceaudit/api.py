import asyncio
from collections.abc import Callable
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .audit_log import AuditLog, Conflict
from .classifier.train import train
from .engine import audit, load_policy
from .report import render
from .schema import Call, LiveRequest

FALLBACK = "I’m unable to continue this conversation. I’ll end the call now."


async def live_check(request, policy, detector, *, checker: Callable = audit):
    if request.draft.speaker != "agent" or request.draft.type != "turn":
        raise ValueError("Draft must be an agent turn")
    if len(request.call.events) >= 1000 or any(e.type == "ended" for e in request.call.events):
        return {"decision": "fallback", "text": FALLBACK, "reason": "Call closed or event limit reached"}
    trace = request.call.model_copy(update={"events": [*request.call.events, request.draft]})
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(checker, trace, policy, detector, live=True),
            timeout=policy["live_budget_ms"] / 1000,
        )
    except TimeoutError:
        return {"decision": "fallback", "text": FALLBACK, "reason": "Guardrail timeout"}
    except (RuntimeError, ValueError, OSError):
        return {"decision": "fallback", "text": FALLBACK, "reason": "Guardrail unavailable"}
    if result["verdict"] != "PASS":
        return {"decision": "fallback", "text": FALLBACK, "audit": result}
    return {"decision": "speak", "text": request.draft.text}


def create_app(db_path="artifacts/audit.sqlite"):
    from pathlib import Path

    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    detector, _, _ = train()
    policy = load_policy()
    log = AuditLog(db_path)
    app = FastAPI(title="Voice Audit")

    @app.post("/audit")
    def submit(call: Call):
        try:
            return log.submit(call, policy, detector)
        except Conflict as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/live")
    async def live(request: LiveRequest):
        try:
            return await live_check(request, policy, detector)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/", response_class=HTMLResponse)
    def dashboard():
        return render(log.results(), policy, log.reviews())

    @app.post("/reviews/{seq}")
    async def review(seq: int, request: Request):
        body = (await request.body()).decode("ascii", errors="ignore")
        decision = parse_qs(body).get("decision", [""])[0]
        try:
            log.review(seq, decision)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        queue = {key: request.query_params[key] for key in ("page", "sort", "q", "outcome") if key in request.query_params}
        query = f"?{urlencode(queue)}" if queue else ""
        return RedirectResponse(f"/{query}#queue", status_code=303)

    return app
