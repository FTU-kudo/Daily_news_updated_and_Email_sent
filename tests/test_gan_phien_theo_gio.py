# -*- coding: utf-8 -*-
"""Kiểm thử công cụ khôi phục phiên theo giờ đăng; mọi ghi file đều ở tmp_path."""

import json
import os
import re
import sys

import pytest

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, GOC)

import archive  # noqa: E402
import tools.gan_phien_theo_gio as tool  # noqa: E402


def _tin(gio, title, ed):
    return {
        "time": gio, "category": "Kinh tế Vĩ mô", "title": title,
        "title_en": "English " + title, "source": "Báo A",
        "summary": "Tóm tắt tiếng Việt đủ nội dung cho " + title,
        "summary_en": "English summary with enough detail for " + title,
        "link": "https://vidu.vn/" + title.lower(), "ed": ed,
    }


def _goi():
    return {
        "date": "2026-12-26", "generated_at": "19:02 ngày 26/12/2026",
        "editions": {"chieu": {"generated_at": "18:58 ngày 26/12/2026"},
                     "sang": {"generated_at": "19:02 ngày 26/12/2026"}},
        "sections": [{"id": "trong-nuoc", "group": "Trong nước", "title": "Điểm tin", "items": [
            _tin("26/12/2026 11:59", "Sớm", "chieu"),
            _tin("26/12/2026 12:00", "Trưa", "sang"),
            _tin("2026-12-26T17:49", "Tối", "sang"),
        ]}],
    }


@pytest.fixture
def kho_tam(tmp_path, monkeypatch):
    data = tmp_path / "data"
    pdf = tmp_path / "pdf"
    data.mkdir()
    pdf.mkdir()
    for module in (archive, tool):
        monkeypatch.setattr(module, "DATA_DIR", str(data))
        monkeypatch.setattr(module, "PDF_DIR", str(pdf))
    (data / "2026-12-26.json").write_text(
        json.dumps(_goi(), ensure_ascii=False), encoding="utf-8")
    return data, pdf


def test_xem_truoc_khong_ghi_file(kho_tam):
    data, pdf = kho_tam
    path = data / "2026-12-26.json"
    truoc = path.read_bytes()
    stats = tool.khoi_phuc("2026-12-26", xem_truoc=True)

    assert stats["sang"] == 1 and stats["chieu"] == 2
    assert stats["da_doi"] == 3 and stats["tong"] == 3
    assert path.read_bytes() == truoc
    assert list(pdf.iterdir()) == []


def test_khoi_phuc_tao_du_6_pdf_va_index_dung(kho_tam):
    data, pdf = kho_tam
    stats = tool.khoi_phuc("2026-12-26")

    assert len(stats["pdf"]) == 6
    assert {p["edition"] for p in stats["pdf"]} == {"sang", "chieu"}
    assert all(p["file"].startswith(f"2026-12-26-{p['edition']}") for p in stats["pdf"])
    expected = {f"2026-12-26-{ed}{suffix}.pdf"
                for ed in ("sang", "chieu") for suffix in ("", "-en", "-bi")}
    assert {p.name for p in pdf.glob("*.pdf")} == expected
    for path in pdf.glob("*.pdf"):
        assert path.read_bytes()[:5] == b"%PDF-"
        assert path.stat().st_size > 1000

    goi = json.loads((data / "2026-12-26.json").read_text(encoding="utf-8"))
    assert goi["phien_theo"] == "gio_dang"
    assert goi["generated_at"] == "19:02 ngày 26/12/2026"
    assert goi["editions"] == _goi()["editions"]  # vẫn giữ mốc chạy thật
    assert [it["ed"] for it in goi["sections"][0]["items"]] == ["sang", "chieu", "chieu"]
    assert [it["title"] for it in goi["sections"][0]["items"]] == ["Sớm", "Trưa", "Tối"]

    idx = json.loads((data / "index.json").read_text(encoding="utf-8"))
    ngay = idx["days"][0]
    assert ngay["count"] == 3
    assert ngay["ed_counts"] == {"sang": 1, "chieu": 2}
    assert set(ngay["reports"]) == {"sang", "chieu"}
    assert all(set(ngay["reports"][ed]) == {"vi", "en", "bilingual"} for ed in ("sang", "chieu"))

    from pypdf import PdfReader
    chu_sang = PdfReader(str(pdf / "2026-12-26-sang.pdf")).pages[0].extract_text()
    chu_chieu = PdfReader(str(pdf / "2026-12-26-chieu.pdf")).pages[0].extract_text()
    assert "BUỔI SÁNG" in re.sub(r"\s+", " ", chu_sang)
    assert "BUỔI CHIỀU" in re.sub(r"\s+", " ", chu_chieu)


def test_loi_dung_pdf_khong_ghi_de_du_lieu_cu(kho_tam, monkeypatch):
    data, pdf = kho_tam
    path = data / "2026-12-26.json"
    truoc = path.read_bytes()
    pdf_cu = pdf / "2026-12-26-sang.pdf"
    pdf_cu.write_bytes(b"PDF-CU-KHONG-DUOC-GHI-DE")
    that = tool.tao_pdf
    calls = {"n": 0}

    def hong_o_ban_anh(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("giả lập lỗi PDF tiếng Anh")
        return that(*args, **kwargs)

    monkeypatch.setattr(tool, "tao_pdf", hong_o_ban_anh)
    with pytest.raises(RuntimeError, match="giả lập lỗi PDF tiếng Anh"):
        tool.khoi_phuc("2026-12-26")

    assert path.read_bytes() == truoc
    assert pdf_cu.read_bytes() == b"PDF-CU-KHONG-DUOC-GHI-DE"
    assert not (data / "index.json").exists()
