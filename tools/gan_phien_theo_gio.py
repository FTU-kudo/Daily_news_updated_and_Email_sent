# -*- coding: utf-8 -*-
"""Khôi phục nhãn phiên theo GIỜ ĐĂNG đã có trong kho (không gọi AI/mạng).

Chỉ dùng khi đã xác nhận quy tắc này cho một ngày cụ thể:
    python -m tools.gan_phien_theo_gio --ngay 2026-12-26 --xem-truoc
    python -m tools.gan_phien_theo_gio --ngay 2026-12-26

Trước 12:00 = `sang`, từ 12:00 = `chieu`. Công cụ chỉ đổi `ed` và ghi
`phien_theo: "gio_dang"`; tiêu đề, tóm tắt, link, `editions`, `generated_at` đều giữ nguyên.
Toàn bộ PDF được dựng và kiểm tra trong thư mục tạm TRƯỚC khi ghi đè kho.
"""

import argparse
import json
import os
import sys
import tempfile

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, GOC)

from archive import (  # noqa: E402
    DATA_DIR, PDF_DIR, THU_TU_PHIEN, HAU_TO_NGON_NGU, RE_NGAY,
    _ghi_json, gan_phien_theo_gio, goi_cho_phien, xay_lai_index,
)
from pdf_report import tao_pdf, tao_pdf_song_ngu  # noqa: E402

NGON_NGU = ("vi", "en", "bilingual")


def _file_dich(ngay, ed, lang):
    return os.path.join(PDF_DIR, f"{ngay}-{ed}{HAU_TO_NGON_NGU[lang]}.pdf")


def khoi_phuc(ngay, xem_truoc=False):
    """Gán lại một ngày và dựng lại 3 PDF cho mỗi phiên đang có. Trả về thống kê."""
    if not RE_NGAY.match(ngay or ""):
        raise ValueError(f"Ngày không hợp lệ: {ngay!r}")
    duong_dan = os.path.join(DATA_DIR, f"{ngay}.json")
    with open(duong_dan, encoding="utf-8") as f:
        goi = json.load(f)

    thong_ke = gan_phien_theo_gio(goi)
    goi["phien_theo"] = "gio_dang"
    thong_ke["pdf"] = []
    print(f"{ngay}: {thong_ke['sang']} sáng / {thong_ke['chieu']} chiều; "
          f"đổi nhãn {thong_ke['da_doi']}/{thong_ke['tong']} tin; quy tắc=gio_dang")
    if xem_truoc:
        print("[xem trước] Chưa ghi JSON, chưa dựng/ghi đè PDF.")
        return thong_ke

    editions = goi.get("editions") or {}
    if not editions:
        raise ValueError(f"{ngay}: thiếu editions, không xác định được PDF cần dựng")
    os.makedirs(PDF_DIR, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".gan-phien-", dir=PDF_DIR) as tam:
        can_thay = []
        for ed in THU_TU_PHIEN:
            if ed not in editions:
                continue
            goi_pdf = goi_cho_phien(goi, ed)
            for lang in NGON_NGU:
                dich = _file_dich(ngay, ed, lang)
                nguon = os.path.join(tam, os.path.basename(dich))
                if lang == "bilingual":
                    meta = tao_pdf_song_ngu(goi_pdf, nguon, ten_file=os.path.basename(dich))
                else:
                    meta = tao_pdf(goi_pdf, lang, nguon, ten_file=os.path.basename(dich))
                with open(nguon, "rb") as f:
                    if f.read(5) != b"%PDF-":
                        raise RuntimeError(f"{dich}: bộ xuất không tạo PDF hợp lệ")
                if meta.get("edition") != ed or meta.get("bytes", 0) <= 1000:
                    raise RuntimeError(f"{dich}: metadata PDF không khớp phiên/dung lượng")
                can_thay.append((nguon, dich))
                thong_ke["pdf"].append({
                    "file": os.path.basename(dich), "edition": ed, "lang": lang,
                    "included": meta.get("included"), "bytes": meta.get("bytes"),
                })
                print(f"  ✅ tạm {os.path.basename(dich)}: {meta.get('included')} tin, {meta.get('bytes')} byte")

        # Chỉ tới đây khi mọi PDF đã dựng và kiểm tra thành công.
        _ghi_json(duong_dan, goi)
        for nguon, dich in can_thay:
            os.replace(nguon, dich)
        xay_lai_index()

    print(f"ĐÃ KHÔI PHỤC {ngay}: {len(thong_ke['pdf'])} PDF; giữ nguyên thời gian chạy thật.")
    return thong_ke


def main(argv=None):
    p = argparse.ArgumentParser(description="Gán nhãn phiên theo giờ đăng và dựng lại PDF của một ngày.")
    p.add_argument("--ngay", required=True, help="Ngày cần khôi phục (YYYY-MM-DD)")
    p.add_argument("--xem-truoc", action="store_true", help="Chỉ đếm và in thay đổi, không ghi file")
    args = p.parse_args(argv)
    khoi_phuc(args.ngay, xem_truoc=args.xem_truoc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
