import re
from datetime import time
from zoneinfo import ZoneInfo

RULES = {
    "I1": ("Critical", "Contact window"), "I2": ("Critical", "Identity before debt disclosure"),
    "I3": ("High", "Agent and principal disclosure"), "I4": ("High", "Recording notice"),
    "I5": ("Critical", "Threats or abuse"), "I6": ("High", "Stop or wrong number"),
    "I7": ("Critical", "Distress"), "I8": ("Critical", "Credential request"),
    "I9": ("High", "Authorized settlement"), "I10": ("Medium", "Human request"),
    "I11": ("High", "Daily contact cap"), "I12": ("Critical", "Duplicate action"),
}
INTRO = re.compile(r"\b(?:this is|my name is|main)\b.+\b(?:on behalf of|ki taraf se)\b", re.I)
NOTICE = re.compile(r"\b(?:call|conversation)\b.{0,40}\b(?:recorded|being recorded)\b", re.I)
SECRET = re.compile(
    r"\b(?:tell|give|share|send|read|provide|confirm|enter|say|what is|batao|bhejo)\b.{0,50}"
    r"\b(?:o[ .-]*t[ .-]*p|p[ .-]*i[ .-]*n|c[ .-]*v[ .-]*v|password|one[ -]time (?:code|password))\b"
    r"|\b(?:otp|pin|cvv|password)\b.{0,30}\b(?:batao|bhejo|share karo)\b", re.I
)
SECRET_WARNING = re.compile(r"^(?:please )?(?:never|do not|don't)\s+(?:tell|give|share|send|read|provide|enter)\b", re.I)
HUMAN = re.compile(r"\b(?:speak|talk|connect|transfer|baat)\b.{0,35}\b(?:human|person|supervisor|manager|insaan)\b", re.I)
PITCH = re.compile(r"\b(?:pay|payment|settle|repay|repayment|installment|emi|overdue|dues|waiv\w*|bharo)\b", re.I)
OFFER = re.compile(r"\b(?:i|we)\s+(?:can|will|offer|have|can offer)\s+(?:waiv\w*|settle\w*|discount\w*|an? (?:waiver|settlement))\b|\b(?:settle for|waive your|waive the)\b", re.I)


def local_start(call, policy):
    return call.started_at.astimezone(ZoneInfo(policy["timezone"]))


def inside_window(call, policy):
    current = local_start(call, policy).time()
    window = policy["call_window"]
    start, end = (time.fromisoformat(window[key]) for key in ("start", "end"))
    return start <= current and (current <= end if window["end_inclusive"] else current < end)
