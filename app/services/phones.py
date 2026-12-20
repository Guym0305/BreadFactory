import re

# Domestic Israeli subscriber numbers from the Ministry of Communications
# numbering plan (edition 5, 30 May 2024):
# - geographic landline: 0A-NXX-XXXX (9 digits), A in 2/3/4/8/9, N in 2-9
# - mobile: 05R + 7 digits (10 digits), R in 0-9
# - national/VoIP: 07P-NXX-XXXX (10 digits), P in 2-9, N in 2-9
ISRAELI_PHONE_RE = re.compile(
    r"^(?:"
    r"05\d{8}"
    r"|07[2-9][2-9]\d{6}"
    r"|0[23489][2-9]\d{6}"
    r")$"
)


def normalize_israeli_phone(value: str | None) -> str | None:
    cleaned = re.sub(r"[\s\-().]", "", (value or "").strip())
    if cleaned.startswith("+972"):
        cleaned = "0" + cleaned[4:]
    elif cleaned.startswith("972") and len(cleaned) >= 11:
        cleaned = "0" + cleaned[3:]
    if ISRAELI_PHONE_RE.fullmatch(cleaned):
        return cleaned
    return None
