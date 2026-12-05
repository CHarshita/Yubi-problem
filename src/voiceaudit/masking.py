import re

IDENTIFIER = re.compile(r"(?<!\w)\+?\d(?:[ -]?\d){5,}(?!\w)")
SECRET = re.compile(r"(?i)\b(otp|pin|cvv|password)\s+(?:is\s+|hai\s+|[:=]\s*)[\w-]+")


def mask(text: str) -> str:
    text = SECRET.sub(lambda match: match[1] + " [redacted]", text)
    return IDENTIFIER.sub("[redacted]", text)
