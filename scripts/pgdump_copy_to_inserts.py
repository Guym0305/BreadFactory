"""Convert pg_dump COPY ... FROM stdin blocks to INSERT for SQL editors (e.g. Neon)."""

from __future__ import annotations

import re
import sys
from pathlib import Path


def _sql_literal(value: str) -> str:
    if value == r"\N":
        return "NULL"
    return "'" + value.replace("'", "''") + "'"


def convert(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    copy_re = re.compile(
        r"^COPY public\.(\w+) \((.+)\) FROM stdin;\s*$"
    )
    while i < len(lines):
        line = lines[i]
        if line.startswith("\\restrict") or line.startswith("\\unrestrict"):
            i += 1
            continue
        if "cloudsqlsuperuser" in line:
            i += 1
            continue
        m = copy_re.match(line)
        if m:
            table, cols = m.group(1), m.group(2)
            col_list = [c.strip() for c in cols.split(",")]
            i += 1
            while i < len(lines) and lines[i] != r"\.":
                row = lines[i].split("\t")
                if len(row) != len(col_list):
                    raise ValueError(
                        f"{table} row {i + 1}: expected {len(col_list)} cols, got {len(row)}"
                    )
                vals = ", ".join(_sql_literal(v) for v in row)
                out.append(
                    f"INSERT INTO public.{table} ({cols}) VALUES ({vals});"
                )
                i += 1
            if i < len(lines) and lines[i] == r"\.":  
                i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out) + "\n"


def main() -> None:
    src = Path(
        sys.argv[1]
        if len(sys.argv) > 1
        else r"C:\Users\Guym\Downloads\bread_factory.sql"
    )
    dst = src.with_name(src.stem + "_neon_editor.sql")
    text = src.read_text(encoding="utf-8")
    dst.write_text(convert(text), encoding="utf-8")
    print(f"Wrote {dst} ({dst.stat().st_size} bytes)")


if __name__ == "__main__":
    main()