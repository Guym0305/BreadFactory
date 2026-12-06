from datetime import date

from app.services.delivery_doc_backup import build_preamble, build_table_rows, doc_title


def test_doc_title_is_unique_per_delivery_date():
    assert doc_title(date(2026, 12, 12)) == "לחם בהר — רשימת משלוחים — 2026-12-12"
    assert doc_title(date(2026, 12, 19)) != doc_title(date(2026, 12, 12))


def test_build_table_rows_empty_sheet():
    rows, merges = build_table_rows([])
    assert rows[0][0] == "שם"
    assert len(rows) == 1
    assert merges == []


def test_build_preamble_mentions_order_count():
    sheet = [{"city": "מבשרת ציון", "rows": [{"name": "a"}, {"name": "b"}]}]
    text = build_preamble(date(2026, 12, 12), sheet, [])
    assert "2 הזמנות" in text
    assert "רשימת משלוחים" in text