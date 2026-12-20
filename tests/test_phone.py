import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from app.services.phones import normalize_israeli_phone


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    expect(normalize_israeli_phone("050-123-4567") == "0501234567", "mobile with dashes")
    expect(normalize_israeli_phone("0501234567") == "0501234567", "mobile digits")
    expect(normalize_israeli_phone("+972 50 123 4567") == "0501234567", "mobile international")
    expect(normalize_israeli_phone("972541234567") == "0541234567", "mobile without plus")
    expect(normalize_israeli_phone("02-623-4567") == "026234567", "jerusalem landline")
    expect(normalize_israeli_phone("03-555-1234") == "035551234", "tel aviv landline")
    expect(normalize_israeli_phone("04-812-3456") == "048123456", "haifa landline")
    expect(normalize_israeli_phone("077-223-4567") == "0772234567", "national voip")
    expect(normalize_israeli_phone("+972 77 223 4567") == "0772234567", "voip international")
    expect(normalize_israeli_phone("+12025550123") is None, "us number rejected")
    expect(normalize_israeli_phone("12") is None, "short number rejected")
    expect(normalize_israeli_phone("050123456") is None, "short mobile rejected")
    expect(normalize_israeli_phone("0711234567") is None, "invalid 07 prefix rejected")
    expect(normalize_israeli_phone("061234567") is None, "reserved 06 prefix rejected")
    expect(normalize_israeli_phone("021234567") is None, "landline subscriber starting with 1 rejected")
    print("phone format ok")


if __name__ == "__main__":
    main()
