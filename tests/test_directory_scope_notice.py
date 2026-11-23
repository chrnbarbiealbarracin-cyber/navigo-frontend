"""Lightweight regression check for bilingual directory coverage wording."""
from pathlib import Path


def test_directory_scope_notice_remains_bilingual_and_non_exhaustive():
    source = (Path(__file__).resolve().parents[1] / "navigo_live.py").read_text(encoding="utf-8")
    assert "2,947 NHIA department-linked Kaohsiung facilities" in source
    assert "not a complete live clinic list" in source
    assert "本目錄收錄 2,947 筆高雄市健保科別對應院所資料" in source
    assert "就診前請先向院所確認" in source
