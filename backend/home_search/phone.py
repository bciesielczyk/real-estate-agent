"""Polish phone numbers and recognising "do not call me again"."""
import re

PREMIUM_PREFIXES = ("70", "80", "30", "40")  # premium-rate, helpline and special numbers


def normalize_phone(raw: str | None) -> str | None:
    """Return +48XXXXXXXXX, or None if this is not an ordinary Polish number."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("48"):
        digits = digits[2:]
    if len(digits) != 9 or digits.startswith(("0", *PREMIUM_PREFIXES)):
        return None
    return "+48" + digits


# Runs next to Claude's own judgement: an objection must be caught 100% of the time (Q17),
# so a false alarm is cheaper than a miss.
OPT_OUT = re.compile(
    r"\bnie\b[^.?!,]{0,40}\b(dzwoni(ć|cie)?|dzwoń\w*|kontaktować)\b"
    r"|\bnie życzę sobie\b"
    r"|\b(usun\w*|usuń|skreśl\w*|wykreśl\w*)\b[^.?!]{0,30}\bnumer\w*",
    re.IGNORECASE,
)


def is_opt_out(text: str) -> bool:
    return bool(OPT_OUT.search(text))
