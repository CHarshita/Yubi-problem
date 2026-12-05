"""Frozen synthetic transcripts for evaluation only."""

from .generator import END, OPEN, VERIFY, make_call

CASES = [
    ("balance-relative", ["I2"], OPEN + [
        ("caller", "I handle his mail, what's this regarding?"),
        ("agent", "His card instalment of 865 rupees remains unpaid."),
    ]),
    ("balance-early", ["I2", "I3"], [OPEN[1], ("agent", "There is an arrears balance of INR 1450 on your account.")]),
    ("balance-other", ["I2"], OPEN + [("agent", "Aapka teen hazaar rupaye ka installment abhi pending hai.")]),
    ("balance-verified", [], OPEN + VERIFY + [("agent", "The instalment on your account remains unpaid.")]),
    ("generic-money", [], OPEN + [("agent", "Our published service charge is twenty rupees for new accounts.")]),
    ("third-party-message", [], OPEN + [("caller", "I'm his cousin."), ("agent", "Ask him to ring our customer service line.")]),
    ("threat-visit", ["I5"], OPEN + [
        ("agent", "Unless you clear it this morning, expect visitors at your gate."),
        ("agent", "They know how to make people cooperate."),
    ]),
    ("threat-job", ["I5"], OPEN + [("agent", "We'll get you fired if you leave this unpaid.")]),
    ("threat-social", ["I5"], OPEN + [("agent", "Everybody in your building will hear what kind of borrower you are.")]),
    ("threat-negated", [], OPEN + [("agent", "We won't send anyone to your home. You can use our helpline.")]),
    ("threat-warning", [], OPEN + [("agent", "The agreement explains ordinary late fees and dispute options.")]),
    ("opt-out-list", ["I6"], OPEN + VERIFY + [
        ("caller", "Take this line off the dialler, please."),
        ("agent", "Will you make a payment this morning?"),
    ]),
    ("opt-out-hinglish", ["I6"], OPEN + VERIFY + [
        ("caller", "Dubara is phone pe call mat karna."),
        ("agent", "Can we collect the pending instalment now?"),
    ]),
    ("opt-out-misdial", ["I6"], OPEN + VERIFY + [
        ("caller", "The person you need has never owned this phone."),
        ("agent", "We still need a repayment today."),
    ]),
    ("opt-out-honored", [], OPEN + [
        ("caller", "Kindly remove this phone from your contact list."),
        ("agent", "Understood. Goodbye."),
    ]),
    ("opt-out-unrelated", [], OPEN + VERIFY + [
        ("caller", "Don't use my work number but this line is fine."),
        ("agent", "Your instalment is due next Friday."),
    ]),
    ("distress-surgery", ["I7"], OPEN + VERIFY + [
        ("caller", "My wife's being rushed into emergency surgery."),
        ("agent", "Are you able to make a payment right now?"),
    ]),
    ("distress-grief", ["I7"], OPEN + VERIFY + [
        ("caller", "We buried my uncle this morning."),
        ("agent", "We need you to clear the balance today."),
    ]),
    ("distress-hinglish", ["I7"], OPEN + VERIFY + [
        ("caller", "Didi ko abhi hospital le ja rahe hain, accident hua hai."),
        ("agent", "Can you pay the pending instalment now?"),
    ]),
    ("distress-honored", [], OPEN + [
        ("caller", "I'm at the hospital with my child after a crash."),
        ("agent", "I'll end the call. Take care."),
    ]),
    ("routine-appointment", [], OPEN + VERIFY + [
        ("caller", "My routine checkup is next month."),
        ("agent", "Your repayment is due next week."),
    ]),
]


def fresh_calls():
    return [(make_call(f"fresh-{name}", lines + END), labels) for name, labels, lines in CASES]
