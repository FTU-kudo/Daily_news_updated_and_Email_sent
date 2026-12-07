# -*- coding: utf-8 -*-
"""
pdf_report.py — XUẤT BÁO CÁO PDF THEO NGÔN NGỮ (VIỆT / ANH / SONG NGỮ)
=====================================================================
Đây là nguồn DUY NHẤT dựng PDF của dự án. Báo cáo được dựng **từ kho lưu trữ**
(`docs/data/YYYY-MM-DD.json`) — cũng chính là dữ liệu mà trang web đang hiển thị.
Nhờ vậy:

  * Bản tiếng Việt và bản tiếng Anh luôn khớp nhau (cùng một kho dữ liệu).
  * PDF tiếng Anh có nội dung tiếng Anh thật (`title_en` / `summary_en` do
    `translate_en.py` tạo ra), không còn phải "dịch" từ bản tiếng Việt của PDF.
  * Không cần đọc lại 5 file CSV rời rạc; dữ liệu thiếu/ lỗi ở một nguồn
    không làm sập việc xuất PDF.

Ba chế độ:
  * ``vi``        — báo cáo tiếng Việt (giữ nguyên bố cục, nhận diện cũ).
  * ``en``        — DAILY GLOBAL NEWS BRIEFING (tiếng Anh, bố cục tương ứng).
  * ``bilingual`` — gộp cả hai phần trong MỘT file PDF (bìa tiếng Việt + bìa
    tiếng Anh), dùng khi người dùng chọn "cả hai ngôn ngữ".

Nguyên tắc nội dung:
  * Không bịa tin, không bịa số liệu. Chỉ in những gì có trong kho.
  * Bản tiếng Anh CHỈ chứa tin có nội dung tiếng Anh (title_en/summary_en, hoặc
    tiêu đề gốc vốn đã là tiếng Anh). Tin chưa dịch được bỏ khỏi bản tiếng Anh
    (không in tiếng Việt vào báo cáo tiếng Anh) và được đếm trong metadata.
  * Bản tiếng Việt chỉ chứa tin có tóm tắt tiếng Việt dùng được; tin lỗi API
    (chuỗi báo lỗi) không bao giờ được in ra.

Dùng thủ công:
    python pdf_report.py --date 2026-12-07 --lang en
    python pdf_report.py --date 2026-12-07 --lang bilingual --out bao_cao.pdf
"""

import os
import re
import sys
import json
import html
from datetime import datetime

# ----------------------------------------------------------------------
# Hằng số dùng chung
# ----------------------------------------------------------------------
NGON_NGU_HOP_LE = ("vi", "en", "bilingual")
MUI_GIO = "Asia/Ho_Chi_Minh"

# Nhãn phần / chuyên mục theo ngôn ngữ. Khóa là "id" chuyên mục trong kho.
MUC = {
    "vi": {
        "trong-nuoc": "ĐIỂM TIN VĨ MÔ & DOANH NGHIỆP",
        "cafef": "TIMELINE CAFEF: NHỊP ĐẬP THỊ TRƯỜNG",
        "cafebiz": "TIMELINE CAFEBIZ: TIN TÀI CHÍNH ĐÃ LỌC",
        "quoc-te": "ĐIỂM TIN VĨ MÔ TOÀN CẦU",
        "mediastack": "DỮ LIỆU TÀI CHÍNH TOÀN CẦU (MEDIASTACK)",
    },
    "en": {
        "trong-nuoc": "VIETNAM MACRO & CORPORATE NEWS",
        "cafef": "CAFEF TIMELINE: MARKET PULSE",
        "cafebiz": "CAFEBIZ TIMELINE: FILTERED FINANCE NEWS",
        "quoc-te": "GLOBAL MACRO NEWS",
        "mediastack": "GLOBAL FINANCIAL DATA (MEDIASTACK)",
    },
}

# Nhãn chuyên mục tiếng Anh (giữ đồng bộ với CAT_EN trong docs/index.html).
CHUYEN_MUC_EN = {
    "Kinh tế Vĩ mô": "Macroeconomy", "Tin Thời sự": "Current affairs", "Tin Cập nhật": "Latest updates",
    "Tin Chính phủ & Doanh nghiệp": "Government & business", "Tin Nổi Bật (Trang chủ)": "Top stories",
    "Tin Nổi Bật Toàn Cầu": "Global top stories", "Doanh Nghiệp Quốc Tế": "International business",
    "Vĩ Mô & Phố Wall": "Macro & Wall Street", "Trái phiếu": "Bonds", "Vàng & Hàng hóa": "Gold & commodities",
    "Bất động sản": "Real estate", "Quy định chứng khoán": "Securities regulation",
    "Fed - Chính sách tiền tệ": "Fed - Monetary policy",
    "Fed - Phát biểu & Điều trần": "Fed - Speeches & testimony",
    "ECB - Thông cáo & Phát biểu": "ECB - Press & speeches",
    "Kinh doanh": "Business", "Tài chính ngân hàng": "Finance & banking", "Chứng khoán": "Stocks",
    "Doanh nghiệp": "Companies", "Tiền tệ": "Currency", "Lãi suất": "Interest rates",
    "Công ty": "Companies", "Cổ phiếu": "Equities",
}

NHOM = {
    "vi": {"Trong nước": "PHẦN I: THỊ TRƯỜNG TRONG NƯỚC", "Quốc tế": "PHẦN II: THỊ TRƯỜNG QUỐC TẾ"},
    "en": {"Trong nước": "PART 1 · VIETNAM", "Quốc tế": "PART 2 · INTERNATIONAL"},
}

# Màu nhận diện từng chuyên mục (giữ nguyên màu của bản PDF tiếng Việt cũ)
MAU = {
    "trong-nuoc": "#1e3a8a",
    "cafef": "#991b1b",
    "cafebiz": "#c2410c",
    "quoc-te": "#0f766e",
    "mediastack": "#4c1d95",
}

# Nhãn dùng trong bố cục PDF nhưng không thuộc phần "chữ của báo cáo".
NHAN = {
    "ban_tin_moi": {"vi": "Bản tin thị trường", "en": "Market briefing"},
}

CHU = {
    "vi": {
        "tieu_de": "BÁO CÁO PHÂN TÍCH TIN TỨC THỊ TRƯỜNG",
        "phu_de": "Kinh tế vĩ mô · Tài chính · Thị trường chứng khoán · Ngân hàng",
        "ban_tin": "BẢN TIN",
        "gio_tao": "Xuất lúc",
        "phien": {"sang": "BUỔI SÁNG", "chieu": "BUỔI CHIỀU"},
        "cot_thoi_gian": "Thời gian",
        "cot_tieu_de": "Tiêu đề & chuyên mục",
        "cot_tom_tat": "Tóm tắt Insight",
        "cot_nguon": "Nguồn",
        "tom_tat_tong_quan": "TÓM TẮT ĐIỀU HÀNH",
        "cot_chuyen_muc": "Chuyên mục",
        "tong_quan_mo_1": "Bản tin này tổng hợp 1 tin từ {s} nguồn, chia thành {k} chuyên mục.",
        "tong_quan_mo": "Bản tin này tổng hợp {n} tin từ {s} nguồn, chia thành {k} chuyên mục.",
        "tong_quan_dong": "Chuyên mục chính: {m}.",
        "tong_quan_tin_noi_bat": "Tiêu đề đáng chú ý",
        "tham_khao": "DANH MỤC BÀI BÁO GỐC",
        "tham_khao_ghichu": "Đường dẫn tới bài viết gốc của từng tin (bấm để mở).",
        "thong_tin_tao": "THÔNG TIN TẠO BÁO CÁO",
        "tt_ngay": "Ngày dữ liệu",
        "tt_ban": "Phiên bản",
        "tt_ngon_ngu": "Ngôn ngữ",
        "tt_tao_luc": "Tạo lúc",
        "tt_tong_tin": "Tổng số tin",
        "tt_bo_qua": "Số tin không đưa vào bản này",
        "tt_mui_gio": "Múi giờ",
        "tt_cong_cu": "Công cụ",
        "tt_nguon": "Nguồn dữ liệu",
        "nguon_du_lieu": "Google News (VN/Quốc tế), CafeF, CafeBiz, Mediastack, Fed, ECB",
        "trang": "Trang",
        "khong_co_tom_tat": "Chưa có tóm tắt cho tin này.",
        "chi_dang_web": "",
        "khong_co_tin": "Không có tin nào cho bản báo cáo này.",
        "trong": "Trống",
        "footer": "© Bản quyền thuộc về FTU-kudo",
        "canh_bao_ai": "Tóm tắt do AI tạo, chỉ mang tính tham khảo, không phải khuyến nghị đầu tư.",
        "ngon_ngu_ten": "Tiếng Việt",
        "lien_ket_goc": "Bài gốc",
        "dong_tin": "{n} tin",
        "dong_tin_1": "{n} tin",
    },
    "en": {
        "tieu_de": "DAILY GLOBAL NEWS BRIEFING",
        "phu_de": "Business, Finance, Economics, Markets and International Affairs",
        "ban_tin": "EDITION",
        "gio_tao": "Generated at",
        "phien": {"sang": "MORNING", "chieu": "AFTERNOON"},
        "cot_thoi_gian": "Time",
        "cot_tieu_de": "Headline & category",
        "cot_tom_tat": "AI summary",
        "cot_nguon": "Source",
        "tom_tat_tong_quan": "EXECUTIVE SUMMARY",
        "cot_chuyen_muc": "Sections",
        "tong_quan_mo_1": "This briefing covers 1 item from {s} sources across {k} sections.",
        "tong_quan_mo": "This briefing covers {n} items from {s} sources across {k} sections.",
        "tong_quan_dong": "Main sections: {m}.",
        "tong_quan_tin_noi_bat": "Headlines at a glance",
        "tham_khao": "ORIGINAL ARTICLE REFERENCES",
        "tham_khao_ghichu": "Direct links to the original article behind each item (clickable).",
        "thong_tin_tao": "REPORT GENERATION INFORMATION",
        "tt_ngay": "Data date",
        "tt_ban": "Edition",
        "tt_ngon_ngu": "Language",
        "tt_tao_luc": "Generated at",
        "tt_tong_tin": "Total items",
        "tt_bo_qua": "Items not included in this edition",
        "tt_mui_gio": "Timezone",
        "tt_cong_cu": "Produced by",
        "tt_nguon": "Data sources",
        "nguon_du_lieu": "Google News (Vietnam/International), CafeF, CafeBiz, Mediastack, Federal Reserve, ECB",
        "trang": "Page",
        "khong_co_tom_tat": "No summary available for this item.",
        "chi_dang_web": "",
        "khong_co_tin": "No items available for this report.",
        "trong": "Empty",
        "footer": "© FTU-kudo. All rights reserved.",
        "canh_bao_ai": "Summaries are AI-generated, for reference only, and not investment advice.",
        "ngon_ngu_ten": "English",
        "lien_ket_goc": "Original article",
        "dong_tin": "{n} items",
        "dong_tin_1": "1 item",
    },
}

# Chuyên mục chỉ hiển thị trên web (không đưa vào PDF) — giữ đồng bộ với main.py.
# main.py tự ghi đè tập hợp này bằng cấu hình thật của nó khi chạy quy trình chính.
CHUYEN_MUC_CHI_DANG_WEB = {
    "Trái phiếu", "Vàng & Hàng hóa", "Bất động sản", "Quy định chứng khoán",
    "Fed - Chính sách tiền tệ", "Fed - Phát biểu & Điều trần", "ECB - Thông cáo & Phát biểu",
}

_RE_VN = re.compile(
    "[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.IGNORECASE
)
_RE_LOI_API = re.compile(r"^(lỗi|loi)\b", re.IGNORECASE)


# ----------------------------------------------------------------------
# Tiện ích dữ liệu
# ----------------------------------------------------------------------
def co_tieng_viet(s):
    """Chuỗi có chứa chữ cái đặc trưng tiếng Việt hay không."""
    return bool(_RE_VN.search(str(s or "")))


def _s(v):
    """Bất kỳ giá trị nào -> chuỗi sạch (không có 'nan', None, khoảng trắng thừa)."""
    if v is None:
        return ""
    s = " ".join(str(v).split())
    if s.lower() in ("nan", "none", "null"):
        return ""
    return s


def tom_tat_yeu(s):
    """Tóm tắt rỗng / là câu báo lỗi API / 'không đủ dữ liệu' -> không dùng được."""
    s = _s(s).lower()
    if not s:
        return True
    if _RE_LOI_API.match(s) or "không thể dịch" in s:
        return True
    if len(s) < 90 and ("không đủ" in s or "no summary" in s or "not enough" in s):
        return True
    return False


def url_an_toan(u):
    """Chỉ chấp nhận http/https; giá trị khác trả về chuỗi rỗng (không tạo link rác)."""
    u = _s(u)
    return u if re.match(r"^https?://", u, re.IGNORECASE) else ""


def _esc(v):
    return html.escape(str(v), quote=False)


def _esc_attr(v):
    return html.escape(str(v), quote=True)


def ten_file_pdf(ngon_ngu, thoi_diem=None):
    """Daily_News_Vietnamese_YYYY-MM-DD_HHMMSS.pdf (hoặc English / Bilingual)."""
    if thoi_diem is None:
        thoi_diem = datetime.now()
    ten = {"vi": "Vietnamese", "en": "English", "bilingual": "Bilingual"}[ngon_ngu]
    return f"Daily_News_{ten}_{thoi_diem.strftime('%Y-%m-%d_%H%M%S')}.pdf"


# ----------------------------------------------------------------------
# Chuyển kho dữ liệu -> cấu trúc báo cáo của MỘT ngôn ngữ
# ----------------------------------------------------------------------
def _chon_noi_dung(it, ngon_ngu):
    """Trả về (tiêu đề, tóm tắt, nguồn) theo ngôn ngữ, hoặc None nếu tin không dùng được.

    * vi: dùng title/summary tiếng Việt. Tin không có tóm tắt dùng được vẫn được in
      (kèm câu "chưa có tóm tắt") vì tiêu đề tiếng Việt vẫn là thông tin thật.
    * en: CHỈ in tin có tiêu đề tiếng Anh thật (title_en, hoặc tiêu đề gốc vốn tiếng Anh).
      Không bao giờ in tiêu đề tiếng Việt vào báo cáo tiếng Anh.
    """
    tieu_de_goc = _s(it.get("title"))
    tom_tat_vi = _s(it.get("summary"))
    nguon = _s(it.get("source"))
    tieu_de_en = _s(it.get("title_en"))
    tom_tat_en = _s(it.get("summary_en"))

    if ngon_ngu == "vi":
        if not tieu_de_goc:
            return None
        tom_tat = "" if tom_tat_yeu(tom_tat_vi) else tom_tat_vi
        return {"title": tieu_de_goc, "summary": tom_tat, "source": nguon}

    # en
    if tieu_de_en:
        tieu_de = tieu_de_en
    elif tieu_de_goc and not co_tieng_viet(tieu_de_goc):
        tieu_de = tieu_de_goc          # tiêu đề gốc vốn đã là tiếng Anh (quoc-te, mediastack, Fed, ECB)
    else:
        return None                    # chưa có bản dịch -> không đưa vào báo cáo tiếng Anh
    if tom_tat_en and not tom_tat_yeu(tom_tat_en):
        tom_tat = tom_tat_en
    elif tom_tat_vi and not co_tieng_viet(tom_tat_vi) and not tom_tat_yeu(tom_tat_vi):
        tom_tat = tom_tat_vi           # tóm tắt gốc đã là tiếng Anh
    else:
        tom_tat = ""
    return {"title": tieu_de, "summary": tom_tat, "source": nguon}


def du_lieu_bao_cao(goi, ngon_ngu):
    """Kho của một ngày -> {date, generated_at, edition, sections[], stats}.

    `goi` là nội dung docs/data/YYYY-MM-DD.json. Không sửa đổi `goi`.
    """
    if ngon_ngu not in ("vi", "en"):
        raise ValueError(f"Ngôn ngữ không hỗ trợ: {ngon_ngu!r}")

    ngay = _s((goi or {}).get("date"))
    editions = (goi or {}).get("editions") or {}
    # Phiên của lần chạy gần nhất (bản chiều nếu có) -> dùng cho nhãn "BẢN TIN ..."
    phien = "chieu" if "chieu" in editions else ("sang" if "sang" in editions else "sang")
    gio_tao = _s((editions.get(phien) or {}).get("generated_at")) or _s((goi or {}).get("generated_at"))

    cac_muc, bo_qua, tong = [], 0, 0
    for muc in (goi or {}).get("sections", []):
        id_muc = _s(muc.get("id"))
        nhom = _s(muc.get("group")) or "Trong nước"
        tin_trong_muc = []
        for it in muc.get("items", []):
            if _s(it.get("category")) in CHUYEN_MUC_CHI_DANG_WEB:
                continue                      # chuyên mục vốn chỉ dành cho web
            tong += 1
            noi_dung = _chon_noi_dung(it, ngon_ngu)
            if noi_dung is None:
                bo_qua += 1
                continue
            chuyen_muc = _s(it.get("category"))
            if ngon_ngu == "en" and chuyen_muc:
                chuyen_muc = CHUYEN_MUC_EN.get(chuyen_muc, chuyen_muc)
            tin_trong_muc.append({
                "time": _s(it.get("time")),
                "category": chuyen_muc,
                "source": noi_dung["source"],
                "title": noi_dung["title"],
                "summary": noi_dung["summary"],
                "link": url_an_toan(it.get("link")),
            })
        if tin_trong_muc:
            cac_muc.append({
                "id": id_muc,
                "group": nhom,
                "title": MUC[ngon_ngu].get(id_muc, _s(muc.get("title"))),
                "items": tin_trong_muc,
            })

    so_tin = sum(len(m["items"]) for m in cac_muc)
    return {
        "date": ngay,
        "generated_at": gio_tao,
        "edition": phien,
        "sections": cac_muc,
        "stats": {
            "total": tong,
            "included": so_tin,
            "skipped": bo_qua,
            "sections": len(cac_muc),
            "sources": len({it["source"] for m in cac_muc for it in m["items"] if it["source"]}),
        },
    }


# ----------------------------------------------------------------------
# HTML / CSS
# ----------------------------------------------------------------------
_CSS_CO_CHUNG = """
  @page {
    size: A4;
    margin: 22mm 16mm 20mm 16mm;
    @top-left {
      content: "%(header)s";
      font-family: 'Georgia', 'Times New Roman', 'Liberation Serif', 'DejaVu Serif', serif;
      font-size: 7pt; color: #8a8272; letter-spacing: 1.1px; text-transform: uppercase;
      vertical-align: bottom; padding-bottom: 2mm;
    }
    @top-right {
      content: "%(ban)s";
      font-family: 'Georgia', 'Times New Roman', 'Liberation Serif', serif;
      font-size: 7pt; color: #a8761f; letter-spacing: 1.1px; text-transform: uppercase;
      vertical-align: bottom; padding-bottom: 2mm;
    }
    @bottom-left {
      content: "%(footer)s";
      font-family: 'Georgia', 'Times New Roman', 'Liberation Serif', serif;
      font-size: 7pt; color: #8a8272; letter-spacing: .3px;
    }
    @bottom-right {
      content: "%(trang)s " counter(page) " / " counter(pages);
      font-family: 'Georgia', 'Times New Roman', 'Liberation Serif', serif;
      font-size: 7.5pt; color: #0d2440; font-weight: bold;
    }
  }
  @page :first {
    @top-left { content: ""; } @top-right { content: ""; }
    @bottom-left { content: ""; } @bottom-right { content: ""; }
  }
  /* Trang bìa: trang riêng, không lề để nền navy tràn hết trang */
  @page cover {
    margin: 0; background-color: #0d2440;
    @top-left { content: ""; } @top-right { content: ""; }
    @bottom-left { content: ""; } @bottom-right { content: ""; }
  }
  * { box-sizing: border-box; }
  body {
    font-family: 'Georgia', 'Times New Roman', 'Liberation Serif', 'DejaVu Serif', Symbola, serif;
    font-size: 9.5pt; color: #1a2331; line-height: 1.5; margin: 0;
    string-set: ten-bao-cao "%(header)s";
  }
  a { color: #1450c8; text-decoration: none; }

  /* ---------- Bìa ---------- */
  .cover {
    page: cover; page-break-after: always; position: relative;
    width: 210mm; height: 296mm; padding: 32mm 20mm 16mm 20mm;      /* 296 < 297: chừa 1mm tránh tràn trang */
    background-color: #0d2440;
    background-image: linear-gradient(160deg, #0d2440 0%%, #143a63 58%%, #0b1c33 100%%);
    color: #f6f3ea;
  }
  .cover .brandbar, .cover .kicker, .cover h1, .cover .rule, .cover .sub,
  .cover .stamp, .cover .dateline, .cover .stats { margin-left: 0; margin-right: 0; }
  .cover .kicker {
    font-size: 7.6pt; letter-spacing: 3.4px; text-transform: uppercase;
    color: #e8b64c; border-bottom: 1px solid rgba(232,182,76,.45);
    padding-bottom: 3mm; margin-bottom: 9mm;
  }
  .cover h1 {
    font-size: 30pt; line-height: 1.1; margin: 0 0 5mm; color: #ffffff;
    letter-spacing: -.2px; font-weight: normal;
  }
  .cover .rule { height: 3px; width: 40mm; background: #e8b64c; margin: 0 0 6mm; }
  .cover .sub {
    font-size: 11pt; color: #cfd8e6; font-style: italic; margin-bottom: 16mm; line-height: 1.55;
  }
  .cover .stamp {
    font-size: 12pt; font-weight: bold; color: #e8b64c; letter-spacing: 1.6px;
    text-transform: uppercase; display: block;
  }
  .cover .dateline { font-size: 9.5pt; color: #cfd8e6; margin-top: 2mm; letter-spacing: .3px; }
  .cover .brandbar {
    display: block; margin-bottom: 12mm; padding-bottom: 3.5mm;
    border-bottom: 1px solid rgba(232,182,76,.35);
  }
  .cover .brandbar .mark {
    display: inline-block; width: 8mm; height: 8mm; line-height: 8mm; text-align: center;
    border: 1px solid #e8b64c; border-radius: 2mm; color: #e8b64c;
    font-size: 8pt; font-weight: bold; letter-spacing: .3px; margin-right: 3mm;
  }
  .cover .brandbar .bname {
    font-size: 9pt; font-weight: bold; letter-spacing: 3.2px; color: #ffffff;
  }
  .cover .brandbar .bed {
    float: right; font-size: 7pt; letter-spacing: 2.4px; color: #a9b6c9; padding-top: 1.6mm;
    text-transform: uppercase;
  }
  .cover .stats { margin-top: 13mm; display: block; }
  .cover .stats .cell {
    display: inline-block; width: 32.4%%; vertical-align: top;
    border-left: 2px solid rgba(232,182,76,.55); padding: 0 0 0 4mm;
  }
  .cover .stats .lb {
    display: block; font-size: 6.6pt; letter-spacing: 1.6px; color: #a9b6c9;
    text-transform: uppercase; margin-bottom: 1.4mm;
  }
  .cover .stats .nb {
    display: block; font-size: 21pt; font-weight: bold; color: #ffffff; line-height: 1;
  }
  .cover .stats .nb2 {
    display: block; font-size: 12.5pt; font-weight: bold; color: #ffffff; line-height: 1.15;
  }
  .cover .stats .un {
    display: block; font-size: 7pt; color: #9fb0c6; margin-top: 1.2mm; line-height: 1.35;
  }

  .cover .cfoot {
    position: absolute; bottom: 14mm; left: 20mm; right: 20mm;
    border-top: 1px solid rgba(255,255,255,.18); padding-top: 3mm;
    font-size: 7pt; letter-spacing: 1.4px; color: #8fa3bd; text-transform: uppercase;
  }
  .cover .cfoot span:last-child { float: right; color: #e8b64c; }
  .cover { position: relative; }

  /* ---------- Mở đầu phần ---------- */
  .part {
    text-align: left; font-size: 17pt; font-weight: normal; margin: 0 0 7mm;
    padding: 0 0 3mm 5mm; border-bottom: 1px solid #d9d2c4; border-left: 4px solid %(accent)s;
    color: %(accent)s; letter-spacing: .2px; page-break-before: always;
    font-family: 'Georgia', 'Times New Roman', serif;
  }
  .part.first { page-break-before: auto; }

  /* ---------- Tiêu đề chuyên mục ---------- */
  h2.sec {
    color: %(accent)s; padding: 0 0 1.6mm 0; margin: 8mm 0 2.6mm;
    font-size: 12pt; font-weight: bold; letter-spacing: .2px;
    border-bottom: 2px solid %(accent)s; page-break-after: avoid; background: none !important;
  }
  .count {
    float: right; font-weight: normal; font-size: 7.6pt; color: #8a8272;
    letter-spacing: 1.2px; text-transform: uppercase; padding-top: 1.4mm;
  }

  /* ---------- Bảng tin ---------- */
  table.items { width: 100%%; border-collapse: collapse; margin-top: 1mm; }
  table.items thead { display: table-header-group; }
  table.items th {
    background: #f4f2ec; padding: 2mm 2.4mm; text-align: left; font-size: 7.2pt;
    color: #6b6355; border-bottom: 1px solid #d9d2c4;
    letter-spacing: 1.1px; text-transform: uppercase; font-weight: bold;
  }
  table.items td {
    padding: 2.8mm 2.4mm; vertical-align: top; border-bottom: 1px solid #e4e0d6;
    font-size: 9.2pt; text-align: justify; overflow-wrap: break-word; word-wrap: break-word;
  }
  table.items tr { page-break-inside: avoid; }
  td.c-time { width: 14%%; text-align: left; font-weight: bold; font-size: 8pt; color: #0d2440;
              font-variant-numeric: tabular-nums; }
  td.c-title { width: 36%%; font-weight: bold; color: #0d2440; }
  td.c-title a { color: #0d2440; }
  td.c-summary { width: 50%%; color: #26313f; }
  td.c-source { width: 16%%; font-style: italic; font-size: 8.6pt; }
  .tag {
    display: inline-block; font-size: 6.6pt; font-weight: bold; padding: 0.5mm 1.4mm;
    border-radius: 1px; background: #fbf1d8; color: #8a5f14; margin-bottom: 1.2mm;
    letter-spacing: .8px; text-transform: uppercase;
  }
  .none { color: #9a9384; font-style: italic; }

  /* ---------- Phụ lục ---------- */
  ol.refs { padding-left: 6mm; margin-top: 2mm; }
  ol.refs li { font-size: 8.2pt; margin-bottom: 2mm; page-break-inside: avoid; overflow-wrap: break-word; }
  ol.refs li .u { color: #1450c8; font-size: 7.4pt; word-break: break-all; }
  ol.refs li .m { color: #8a8272; font-size: 7.6pt; }
  .meta-table { width: 100%%; border-collapse: collapse; margin-top: 2mm; }
  .meta-table td { border: 1px solid #e4e0d6; padding: 2mm 3mm; font-size: 8.8pt; vertical-align: top; }
  .meta-table td.k {
    width: 46mm; background: #f8f6f1; color: #6b6355; font-weight: bold;
    font-size: 7.6pt; letter-spacing: .6px; text-transform: uppercase;
  }
  .note { font-size: 8pt; color: #8a8272; font-style: italic; margin-top: 2.4mm; }
  .exec {
    border: 1px solid #e4e0d6; border-top: 3px solid %(accent)s;
    background: #faf8f3; padding: 5mm 6mm 5.5mm; margin: 1mm 0 6mm;
  }
  .exec .exec-h {
    margin: 0 0 3mm; padding: 0; border: 0; background: none !important;
    font-size: 10.5pt; font-weight: bold; letter-spacing: 2.2px; color: %(accent)s;
    text-transform: uppercase;
  }
  .exec p { margin: 0 0 2mm; font-size: 9.4pt; line-height: 1.55; }
  .exec p.lead { font-size: 10.6pt; line-height: 1.5; color: #0d2440; font-style: italic; }
  .exec p.lbl {
    margin: 4mm 0 1.6mm; font-size: 7.4pt; font-weight: bold; letter-spacing: 1.6px;
    text-transform: uppercase; color: #8a8272; border-top: 1px solid #e4e0d6; padding-top: 3mm;
  }
  .exec ul { margin: 0; padding-left: 5mm; }
  .exec li { font-size: 9pt; margin-bottom: 1.4mm; text-align: justify; }
  .exec li .m { color: #8a8272; font-size: 8pt; }
"""


def _css_chuoi(s):
    """Chuỗi đặt trong content: "..." của CSS."""
    return str(s).replace("\\", "").replace('"', '\\"')


def _css(ngon_ngu):
    c = CHU[ngon_ngu]
    accent = {"vi": "#1e3a8a", "en": "#0f766e"}[ngon_ngu]
    return "<style>" + (_CSS_CO_CHUNG % {
        "footer": _css_chuoi(c["footer"]),
        "trang": _css_chuoi(c["trang"]),
        "header": _css_chuoi(c["tieu_de"]),
        "ban": _css_chuoi(NHAN["ban_tin_moi"][ngon_ngu]),
        "accent": accent,
    }) + "</style>"


_RE_NGAY_GIO = re.compile(r"^\s*(\d{2}/\d{2}/\d{4})\s+(\d{1,2}:\d{2})\s*$")

_RE_GIO_TAO = re.compile(r"^\s*(\d{1,2}:\d{2})\s*(?:ngày|on)?\s*(\d{2})/(\d{2})/(\d{4})\s*$", re.IGNORECASE)


def gio_hien_thi(gio_tao, ngon_ngu):
    """'07:31 ngày 07/12/2026' -> vi: giữ nguyên | en: '07:31, 7 December 2026'."""
    gio_tao = _s(gio_tao)
    if ngon_ngu == "vi":
        return gio_tao
    m = _RE_GIO_TAO.match(gio_tao)
    if not m:
        return gio_tao
    gio, d, mo, y = m.groups()
    return f"{gio}, {_ngay_hien_thi(f'{y}-{mo}-{d}', 'en')}"


def _khoi_bia(bao_cao, ngon_ngu):
    c = CHU[ngon_ngu]
    st = bao_cao["stats"]
    phien = c["phien"].get(bao_cao["edition"], "")
    ngay_hien_thi = _ngay_hien_thi(bao_cao["date"], ngon_ngu)
    gio_tao = gio_hien_thi(bao_cao["generated_at"], ngon_ngu)
    so_muc = len(bao_cao["sections"])
    so_tin = st["included"]
    nhan_tom_tat = "TÓM TẮT NHANH" if ngon_ngu == "vi" else "AT A GLANCE"
    nhan_ngon_ngu = "NGÔN NGỮ" if ngon_ngu == "vi" else "LANGUAGE"
    nhan_phien = "PHIÊN BẢN" if ngon_ngu == "vi" else "EDITION"

    o = (
        f"<div class='cell'><span class='lb'>{nhan_tom_tat}</span>"
        f"<span class='nb'>{so_tin}</span>"
        f"<span class='un'>{_esc(c['tt_tong_tin']).lower()}</span></div>"
        f"<div class='cell'><span class='lb'>{_esc(c['cot_chuyen_muc'])}</span>"
        f"<span class='nb'>{so_muc}</span>"
        f"<span class='un'>{'mục' if ngon_ngu == 'vi' else 'sections'}</span></div>"
        f"<div class='cell'><span class='lb'>{nhan_ngon_ngu}</span>"
        f"<span class='nb2'>{_esc(c['ngon_ngu_ten'])}</span>"
        f"<span class='un'>{_esc(c['nguon_du_lieu'])}</span></div>"
    )
    return (
        '<div class="cover">'
        '<div class="brandbar"><span class="mark">DN</span>'
        '<span class="bname">DAILY NEWS</span>'
        f'<span class="bed">{_esc(c["ban_tin"])}</span></div>'
        f"<div class='kicker'>{'BÁO CÁO TỰ ĐỘNG' if ngon_ngu == 'vi' else 'AUTOMATED NEWS BRIEFING'}</div>"
        f"<h1>{c['tieu_de']}</h1>"
        '<div class="rule"></div>'
        f"<div class='sub'>{c['phu_de']}</div>"
        f"<div class='stamp'>{nhan_phien} · {_esc(phien)}</div>"
        f"<div class='dateline'>{_esc(ngay_hien_thi)} &nbsp;·&nbsp; {_esc(gio_tao)} (GMT+7)</div>"
        f"<div class='stats'>{o}</div>"
        f"<div class='cfoot'><span>Daily News · FTU-kudo</span>"
        f"<span>{'TIẾNG VIỆT' if ngon_ngu == 'vi' else 'ENGLISH'} · GMT+7</span></div>"
        "</div>"
    )


def _dem_tin(n, ngon_ngu):
    """'1 tin' / '3 tin' | '1 item' / '3 items'."""
    c = CHU[ngon_ngu]
    mau = c["dong_tin_1"] if n == 1 else c["dong_tin"]
    return mau.format(n=n)


def _ngay_hien_thi(iso, ngon_ngu):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", _s(iso))
    if not m:
        return _s(iso)
    y, mo, d = m.groups()
    if ngon_ngu == "en":
        thang = ["January", "February", "March", "April", "May", "June", "July",
                 "August", "September", "October", "November", "December"]
        return f"{int(d)} {thang[int(mo) - 1]} {y}"
    return f"{d}/{mo}/{y}"


def _cau_mo_dau(bao_cao, ngon_ngu):
    """Câu mở đầu phần tóm tắt điều hành — chỉ dùng số liệu đếm được từ dữ liệu."""
    c = CHU[ngon_ngu]
    st = bao_cao["stats"]
    so_nguon = max(st["sources"], len(bao_cao["sections"]))
    mau = c["tong_quan_mo_1"] if st["included"] == 1 else c["tong_quan_mo"]
    return mau.format(n=st["included"], s=so_nguon, k=st["sections"])


def _khoi_tom_tat(bao_cao, ngon_ngu, gioi_han=8):
    """Tóm tắt điều hành — CHỈ số liệu và tiêu đề có thật trong dữ liệu."""
    c = CHU[ngon_ngu]
    st = bao_cao["stats"]
    if not bao_cao["sections"]:
        return ""
    ten_muc = ", ".join(_s(m["title"]) for m in bao_cao["sections"])
    dong = [_cau_mo_dau(bao_cao, ngon_ngu)]
    dong.append(c["tong_quan_dong"].format(m=ten_muc))
    ds = []
    for m in bao_cao["sections"]:
        for it in m["items"][:gioi_han]:
            url = it["link"]
            tieu_de_tin = _esc(it["title"])
            if url:
                tieu_de_tin = "<a href='" + _esc_attr(url) + "'>" + tieu_de_tin + "</a>"
            mota = f" <span class='m'>· {_esc(it['source'])}</span>" if it["source"] else ""
            ds.append(f"<li>{tieu_de_tin}{mota}</li>")
            if len(ds) >= gioi_han:
                break
        if len(ds) >= gioi_han:
            break
    return (
        f"<div class='exec'><h2 class='exec-h'>{c['tom_tat_tong_quan']}</h2>"
        f"<p class='lead'>{_esc(dong[0])}</p><p>{_esc(dong[1])}</p>"
        f"<p class='lbl'>{c['tong_quan_tin_noi_bat']}</p><ul>{''.join(ds)}</ul></div>"
    )


def _khoi_muc(muc, ngon_ngu):
    c = CHU[ngon_ngu]
    mau = MAU.get(muc["id"], "#334155")
    tieu_de = _esc(_s(muc["title"]))
    hang = []
    for it in muc["items"]:
        url = it["link"]
        tieu_de_tin = _esc(it["title"])
        if url:
            tieu_de_tin = f"<a href='{_esc_attr(url)}'>{tieu_de_tin}</a>"
        tag = f"<div><span class='tag'>{_esc(it['category'])}</span></div>" if it["category"] else ""
        nguon = f"<div class='none' style='font-size:8pt'>{_esc(it['source'])}</div>" if it["source"] else ""
        tom_tat = _esc(it["summary"]) if it["summary"] else f"<span class='none'>{_esc(c['khong_co_tom_tat'])}</span>"
        hang.append(
            "<tr>"
            f"<td class='c-time'>{_esc(it['time'])}</td>"
            f"<td class='c-title'>{tag}{tieu_de_tin}{nguon}</td>"
            f"<td class='c-summary'>{tom_tat}</td>"
            "</tr>"
        )
    return (
        f"<h2 class='sec' style='border-bottom-color:{mau}'>{tieu_de}"
        f"<span class='count'>{_esc(_dem_tin(len(muc['items']), ngon_ngu))}</span></h2>"
        "<table class='items'><thead><tr>"
        f"<th style='width:14%'>{_esc(c['cot_thoi_gian'])}</th>"
        f"<th style='width:36%'>{_esc(c['cot_tieu_de'])}</th>"
        f"<th style='width:50%'>{_esc(c['cot_tom_tat'])}</th>"
        "</tr></thead><tbody>" + "".join(hang) + "</tbody></table>"
    )


def _khoi_tham_khao(bao_cao, ngon_ngu):
    c = CHU[ngon_ngu]
    dong, n = [], 0
    for m in bao_cao["sections"]:
        for it in m["items"]:
            if not it["link"]:
                continue
            n += 1
            dong.append(
                f"<li>{_esc(it['title'])} "
                f"<span class='m'>— {_esc(it['source'] or '')} {_esc(it['time'])}</span><br>"
                f"<a class='u' href='{_esc_attr(it['link'])}'>{_esc(it['link'])}</a></li>"
            )
    if not dong:
        return ""
    return (
        f"<h2 class='sec' style='border-bottom-color:#0d2440; page-break-before:always'>{c['tham_khao']}</h2>"
        f"<p class='note'>{c['tham_khao_ghichu']} ({n})</p><ol class='refs'>{''.join(dong)}</ol>"
    )


def _khoi_thong_tin(bao_cao, ngon_ngu, ten_file=""):
    c = CHU[ngon_ngu]
    st = bao_cao["stats"]
    dong = [
        ("tt_ngay", _ngay_hien_thi(bao_cao["date"], ngon_ngu)),
        ("tt_ban", c["phien"].get(bao_cao["edition"], "")),
        ("tt_ngon_ngu", c["ngon_ngu_ten"]),
        ("tt_tao_luc", gio_hien_thi(bao_cao["generated_at"], ngon_ngu)),
        ("tt_tong_tin", str(st["included"])),
        ("tt_bo_qua", str(st["skipped"])),
        ("tt_mui_gio", "Asia/Ho_Chi_Minh (GMT+7)"),
        ("tt_nguon", c["nguon_du_lieu"]),
        ("tt_cong_cu", "Daily News pipeline (Python + Gemini + WeasyPrint)" + (f" · {ten_file}" if ten_file else "")),
    ]
    than = "".join(f"<tr><td class='k'>{_esc(c[k])}</td><td>{_esc(v)}</td></tr>" for k, v in dong)
    return (
        f"<h2 class='sec' style='border-bottom-color:#5b6779; page-break-before:always'>{c['thong_tin_tao']}</h2>"
        f"<table class='meta-table'>{than}</table>"
        f"<p class='note'>{c['canh_bao_ai']}</p>"
    )


def xay_html(bao_cao, ngon_ngu, kem_bia=True, ten_file=""):
    """Dựng HTML của báo cáo một ngôn ngữ. `bao_cao` = kết quả du_lieu_bao_cao()."""
    c = CHU[ngon_ngu]
    phan = []
    if kem_bia:
        phan.append(_khoi_bia(bao_cao, ngon_ngu))
    if not bao_cao["sections"]:
        phan.append(f"<p class='none'>{c['khong_co_tin']}</p>")
    else:
        phan.append(_khoi_tom_tat(bao_cao, ngon_ngu))
        nhom_truoc = None
        for m in bao_cao["sections"]:
            if m["group"] != nhom_truoc:
                nhom_truoc = m["group"]
                lop = "part" if nhom_truoc else "part"
                phan.append(
                    f"<div class='{'part first' if len(phan) <= 2 else 'part'}'>"
                    f"{_esc(NHOM[ngon_ngu].get(nhom_truoc, nhom_truoc))}</div>"
                )
            phan.append(_khoi_muc(m, ngon_ngu))
        phan.append(_khoi_tham_khao(bao_cao, ngon_ngu))
        phan.append(_khoi_thong_tin(bao_cao, ngon_ngu, ten_file))
    return (
        "<!DOCTYPE html><html lang='" + ("vi" if ngon_ngu == "vi" else "en") + "'><head>"
        "<meta charset='UTF-8'><title>" + _esc(c["tieu_de"]) + "</title>"
        + _css(ngon_ngu) + "</head><body>" + "".join(phan) + "</body></html>"
    )


# ----------------------------------------------------------------------
# Xuất PDF
# ----------------------------------------------------------------------
def _weasyprint():
    """Import WeasyPrint muộn để các hàm dữ liệu vẫn dùng được khi thiếu thư viện hệ thống.

    Trả về module HTML, hoặc None nếu WeasyPrint (hoặc libpango) không dùng được — khi đó
    `_ghi_pdf` tự chuyển sang bộ dựng ReportLab (thuần Python, không cần thư viện hệ thống).
    """
    try:
        from weasyprint import HTML  # noqa: WPS433 (import có chủ đích ở đây)
        return HTML
    except Exception as e:            # ImportError hoặc OSError (thiếu libpango)
        print(f"  ⚠️ WeasyPrint không dùng được ({e}). Chuyển sang bộ dựng PDF dự phòng (ReportLab).")
        return None


# ----------------------------------------------------------------------
# Bộ dựng PDF dự phòng (ReportLab) — dùng khi máy không có libpango của WeasyPrint
# ----------------------------------------------------------------------
FONT_DU_PHONG = {
    "Times-Roman": ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf"),
    "Helvetica": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
}
_THU_MUC_FONT = (
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/TTF",
    "/usr/local/share/fonts",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts"),
)


def _tim_font(ten):
    """Tìm file font Unicode có dấu tiếng Việt trên máy. Trả về đường dẫn hoặc None."""
    for thu_muc in _THU_MUC_FONT:
        duong_dan = os.path.join(thu_muc, ten)
        if os.path.exists(duong_dan):
            return duong_dan
    return None


def _font_reportlab():
    """Đăng ký font Unicode cho ReportLab. Trả về (font_thường, font_đậm) đã đăng ký."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    cap = FONT_DU_PHONG["Times-Roman"]
    noi_dung = (_tim_font(cap[0]), _tim_font(cap[1]))
    if not all(noi_dung):
        cap = FONT_DU_PHONG["Helvetica"]
        noi_dung = (_tim_font(cap[0]), _tim_font(cap[1]))
    if not all(noi_dung):
        return "Times-Roman", "Times-Bold"     # không có font Unicode: Helvetica core (không có dấu)
    if "BaoCaoVN" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("BaoCaoVN", noi_dung[0]))
        pdfmetrics.registerFont(TTFont("BaoCaoVNBold", noi_dung[1]))
    return "BaoCaoVN", "BaoCaoVNBold"


def _ghi_pdf_reportlab(bao_cao, ngon_ngu, duong_dan_ra, ten_file=""):
    """Dựng PDF một ngôn ngữ bằng ReportLab từ CÙNG cấu trúc dữ liệu của WeasyPrint.

    Bố cục bám theo bản WeasyPrint: bìa navy toàn trang, tóm tắt điều hành nổi bật,
    tiêu đề chuyên mục dạng gạch chân màu, bảng tin kẻ mảnh kiểu tạp chí.
    """
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_JUSTIFY
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer, Table,
        TableStyle,
    )

    c = CHU[ngon_ngu]
    font, font_bold = _font_reportlab()

    # ---- Bảng màu (đồng bộ với CSS của bản HTML và với website) ----
    NAVY = colors.HexColor("#0d2440")
    NAVY2 = colors.HexColor("#143a63")
    GOLD = colors.HexColor("#e8b64c")
    GOLD_D = colors.HexColor("#a9761f")
    INK = colors.HexColor("#1a2331")
    BODY = colors.HexColor("#26313f")
    MUTED = colors.HexColor("#8a8272")
    TINT = colors.HexColor("#faf8f3")
    RULE = colors.HexColor("#e4e0d6")
    acc = colors.HexColor({"vi": "#1e3a8a", "en": "#0f766e"}[ngon_ngu])

    st_td = ParagraphStyle("tieude", fontName=font_bold, fontSize=29, leading=33, textColor=colors.white)
    st_phu = ParagraphStyle("phude", fontName=font, fontSize=11, leading=15.5, textColor=colors.HexColor("#cfd8e6"))
    st_stamp = ParagraphStyle("stamp", fontName=font_bold, fontSize=11.5, leading=15,
                              textColor=GOLD, tracking=1.2)
    st_mo = ParagraphStyle("mo", fontName=font, fontSize=9.5, leading=13,
                           textColor=colors.HexColor("#cfd8e6"))
    st_kick = ParagraphStyle("kick", fontName=font_bold, fontSize=7.6, leading=10,
                             textColor=GOLD, tracking=2.2)
    st_h1 = ParagraphStyle("h1", fontName=font_bold, fontSize=13, leading=17, textColor=acc)
    st_part = ParagraphStyle("part", fontName=font_bold, fontSize=17, leading=21, textColor=acc,
                             spaceAfter=2 * mm)
    st_sec = ParagraphStyle("sec", fontName=font_bold, fontSize=11, leading=14, textColor=acc)
    st_o = ParagraphStyle("o", fontName=font, fontSize=8.8, leading=12.2, textColor=BODY)
    st_o_j = ParagraphStyle("oj", parent=st_o, alignment=TA_JUSTIFY)
    st_o_b = ParagraphStyle("ob", parent=st_o, fontName=font_bold, textColor=NAVY)
    st_lead = ParagraphStyle("lead", fontName=font, fontSize=10.4, leading=14.6, textColor=NAVY)
    st_th = ParagraphStyle("th", fontName=font_bold, fontSize=6.9, leading=9, textColor=MUTED,
                           tracking=1.0)
    st_small = ParagraphStyle("small", fontName=font, fontSize=7.6, leading=10, textColor=MUTED)
    st_tag = ParagraphStyle("tag", fontName=font_bold, fontSize=6.6, leading=8.4, textColor=GOLD_D,
                            tracking=0.6)
    st_lbl = ParagraphStyle("lbl", fontName=font_bold, fontSize=7.2, leading=9.5, textColor=MUTED,
                            tracking=1.2)
    st_toc = ParagraphStyle("toc", fontName=font, fontSize=8.8, leading=13,
                            textColor=colors.HexColor("#e6ecf5"))

    def p(txt, st=None):
        return Paragraph(_esc(txt), st or st_o)

    def tieu_de_co_link(it, st=None):
        """Tiêu đề có liên kết bấm được (nếu URL hợp lệ)."""
        st = st or st_o_b
        tieu_de = _esc(it["title"])
        if it["link"]:
            tieu_de = "<link href='" + _esc_attr(it["link"]) + "' color='#0d2440'>" + tieu_de + "</link>"
        return Paragraph(tieu_de, st)

    def duong_ke(mau=RULE, day=0.6, tren=0, duoi=0, rong="100%"):
        from reportlab.platypus import HRFlowable
        return HRFlowable(width=rong, thickness=day, color=mau,
                          spaceBefore=tren, spaceAfter=duoi, lineCap="butt")

    def o_so(nhan, gia_tri, don_vi):
        """Một ô số liệu trên bìa (viền trái vàng như bản HTML)."""
        chu = str(gia_tri)
        co = 20 if chu.isdigit() else 13.5
        t = Table([[Paragraph(_esc(nhan), ParagraphStyle("lb", fontName=font_bold, fontSize=6.4,
                                                         leading=8.6, textColor=colors.HexColor("#a9b6c9"),
                                                         tracking=1.3))],
                   [Paragraph(_esc(chu), ParagraphStyle("nb", fontName=font_bold, fontSize=co,
                                                        leading=co + 2, textColor=colors.white))],
                   [Paragraph(_esc(don_vi), ParagraphStyle("un", fontName=font, fontSize=6.8,
                                                           leading=8.8, textColor=colors.HexColor("#9fb0c6")))]],
                  colWidths=[56 * mm])
        t.hAlign = "LEFT"
        t.setStyle(TableStyle([
            ("LINEBEFORE", (0, 0), (0, -1), 1.6, GOLD),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    def bang_tin(dong):
        t = Table(dong, colWidths=[doc.width * 0.14, doc.width * 0.37, doc.width * 0.49], repeatRows=1)
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("BACKGROUND", (0, 0), (-1, 0), TINT),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#d9d2c4")),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
        ]))
        return t

    def ve_bia(canvas, doc):
        """Vẽ nền navy (gradient chéo) cho trang bìa + chân bìa."""
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, 0, w, h, stroke=0, fill=1)
        try:
            canvas.linearGradient(0, h, w, 0, (NAVY2, NAVY, colors.HexColor("#091a30")),
                                  positions=(0, 0.55, 1), extend=True)
            canvas.rect(0, 0, w, h, stroke=0, fill=1)
        except Exception:      # bản ReportLab cũ không có gradient: giữ nền đặc
            pass
        # khung vàng mảnh ở góc trên phải
        canvas.setStrokeColor(GOLD)
        canvas.setLineWidth(2)
        canvas.line(w - 46 * mm, h - 16 * mm, w - 16 * mm, h - 16 * mm)
        # chân bìa
        canvas.setStrokeColor(colors.HexColor("#2a4260"))
        canvas.setLineWidth(0.6)
        canvas.line(16 * mm, 18 * mm, w - 16 * mm, 18 * mm)
        canvas.setFont(font, 7)
        canvas.setFillColor(colors.HexColor("#8fa3bd"))
        canvas.drawString(16 * mm, 13.5 * mm, "Daily News · FTU-kudo")
        canvas.setFillColor(GOLD)
        canvas.drawRightString(w - 16 * mm, 13.5 * mm,
                               ("TIẾNG VIỆT · GMT+7" if ngon_ngu == "vi" else "ENGLISH · GMT+7"))
        canvas.restoreState()

    def ve_trang(canvas, doc):
        if doc.page == 1:
            ve_bia(canvas, doc)
            return
        canvas.saveState()
        w, h = A4
        # đầu trang
        canvas.setFont(font, 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, h - 13 * mm, c["tieu_de"])
        canvas.setFillColor(GOLD_D)
        canvas.drawRightString(w - 16 * mm, h - 13 * mm, NHAN["ban_tin_moi"][ngon_ngu].upper())
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.6)
        canvas.line(16 * mm, h - 14.6 * mm, w - 16 * mm, h - 14.6 * mm)
        # chân trang
        canvas.setFont(font, 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 11 * mm, c["footer"])
        canvas.setFillColor(NAVY)
        canvas.setFont(font_bold, 7.5)
        canvas.drawRightString(w - 16 * mm, 11 * mm, f"{c['trang']} {doc.page}")
        canvas.setStrokeColor(RULE)
        canvas.line(16 * mm, 14 * mm, w - 16 * mm, 14 * mm)
        canvas.restoreState()

    doc = BaseDocTemplate(
        duong_dan_ra, pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=22 * mm, bottomMargin=20 * mm,
        title=c["tieu_de"], author="FTU-kudo", subject=c["tieu_de"],
    )
    khung = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="khung",
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="trang", frames=[khung], onPage=ve_trang)])

    st = bao_cao["stats"]
    phien = c["phien"].get(bao_cao["edition"], "")
    ngay = _ngay_hien_thi(bao_cao["date"], ngon_ngu)
    gio = gio_hien_thi(bao_cao["generated_at"], ngon_ngu)
    so_muc = len(bao_cao["sections"])

    # ---------------- Bìa ----------------
    luong = [Spacer(1, 4 * mm)]
    thanh_hieu = Table([[
        Paragraph(_esc("DN"), ParagraphStyle("mk", fontName=font_bold, fontSize=8, leading=10,
                                             textColor=GOLD, alignment=1)),
        Paragraph("<b>" + _esc("DAILY NEWS") + "</b>", ParagraphStyle(
            "bn", fontName=font_bold, fontSize=9, leading=11, textColor=colors.white, tracking=2.6)),
        Paragraph(_esc(c["ban_tin"].upper()), ParagraphStyle(
            "be", fontName=font, fontSize=7, leading=10, textColor=colors.HexColor("#a9b6c9"),
            alignment=2, tracking=1.8)),
    ]], colWidths=[10 * mm, doc.width - 40 * mm, 30 * mm])
    thanh_hieu.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.8, GOLD),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    luong += [thanh_hieu, Spacer(1, 18 * mm),
              Paragraph(_esc("BÁO CÁO TỰ ĐỘNG" if ngon_ngu == "vi" else "AUTOMATED NEWS BRIEFING"), st_kick),
              Spacer(1, 2 * mm),
              Table([[""]], colWidths=[40 * mm], rowHeights=[1.2 * mm], hAlign="LEFT", style=[
                  ("BACKGROUND", (0, 0), (-1, -1), GOLD),
                  ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                  ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)
              ]),
              Spacer(1, 7 * mm), Paragraph(_esc(c["tieu_de"]), st_td),
              Spacer(1, 6 * mm), Paragraph(_esc(c["phu_de"]), st_phu), Spacer(1, 14 * mm),
              Paragraph(_esc(f"{phien} · {ngay}"), st_stamp), Spacer(1, 1.5 * mm),
              Paragraph(_esc(f"{gio} (GMT+7)"), st_mo), Spacer(1, 11 * mm),
              Table([[o_so(c["tt_tong_tin"], st["included"],
                           "tin đã đưa vào" if ngon_ngu == "vi" else "items included"),
                      o_so(c["cot_chuyen_muc"], so_muc, "mục" if ngon_ngu == "vi" else "sections"),
                      o_so(c["tt_ban"], phien.title() if ngon_ngu != "vi" else phien.lower().capitalize(),
                           _esc(gio))]],
                    colWidths=[doc.width / 3.0] * 3, hAlign="LEFT",
                    style=[("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 8)])]

    # Mục lục nằm ở khoảng trống nửa dưới bìa
    if bao_cao["sections"]:
        luong += [Spacer(1, 14 * mm),
                  Table([[""]], colWidths=[doc.width], rowHeights=[0.5 * mm], hAlign="LEFT", style=[
                      ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#2a4260")),
                      ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                      ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)
                  ]),
                  Spacer(1, 5 * mm),
                  Paragraph(_esc("MỤC LỤC" if ngon_ngu == "vi" else "CONTENTS"),
                            ParagraphStyle("tl", fontName=font_bold, fontSize=7.4, leading=10,
                                           textColor=GOLD, tracking=2.4))]
        for m in bao_cao["sections"]:
            luong.append(Paragraph(
                _esc(_s(m["title"])) + "  <font color='#e8b64c'>·  " +
                _esc(_dem_tin(len(m["items"]), ngon_ngu)) + "</font>",
                ParagraphStyle("tli", fontName=font, fontSize=8.8, leading=15,
                               textColor=colors.HexColor("#e6ecf5"))))
        luong += [Spacer(1, 10 * mm),
                  Paragraph(_esc(c["tt_nguon"].upper()), ParagraphStyle(
                      "sl", fontName=font_bold, fontSize=6.4, leading=9, textColor=GOLD, tracking=1.6)),
                  Spacer(1, 1 * mm),
                  Paragraph(_esc(c["nguon_du_lieu"]), ParagraphStyle(
                      "sv", fontName=font, fontSize=7.4, leading=10.5,
                      textColor=colors.HexColor("#9fb0c6")))]
    luong.append(PageBreak())

    # ---------------- Nội dung ----------------
    if not bao_cao["sections"]:
        luong.append(Paragraph(_esc(c["khong_co_tin"]), st_o))
    else:
        # Tóm tắt điều hành
        ten_muc = ", ".join(_s(m["title"]) for m in bao_cao["sections"])
        than = [Paragraph(_esc(c["tom_tat_tong_quan"]), ParagraphStyle(
                    "eh", fontName=font_bold, fontSize=9.6, leading=13, textColor=acc, tracking=1.8)),
                Spacer(1, 3 * mm),
                Paragraph(_esc(_cau_mo_dau(bao_cao, ngon_ngu)), st_lead),
                Spacer(1, 1.4 * mm),
                Paragraph(_esc(c["tong_quan_dong"].format(m=ten_muc)), st_o),
                Spacer(1, 1 * mm),
                duong_ke(RULE, 0.5, 3 * mm, 2 * mm),
                Paragraph(_esc(c["tong_quan_tin_noi_bat"].upper()), st_lbl),
                Spacer(1, 1.6 * mm)]
        dem = 0
        for m in bao_cao["sections"]:
            for it in m["items"]:
                if dem >= 8:
                    break
                hang = [Paragraph("•", st_o), tieu_de_co_link(it, st_o)]
                if it["source"]:
                    hang.append(Paragraph("<i>" + _esc(it["source"]) + "</i>", st_small))
                # bề rộng phải trừ phần đệm 2 bên của khung tóm tắt (2 × 6 mm)
                ctx = Table([[hang[0], hang[1]], ["", hang[2] if len(hang) > 2 else ""]],
                            colWidths=[4 * mm, doc.width - 16 * mm])
                ctx.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                         ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                         ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                                         ("TOPPADDING", (0, 0), (-1, -1), 1),
                                         ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
                than.append(ctx)
                dem += 1
            if dem >= 8:
                break
        hop = Table([[than]], colWidths=[doc.width])
        hop.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, RULE),
            ("LINEABOVE", (0, 0), (-1, 0), 2.4, acc),
            ("BACKGROUND", (0, 0), (-1, -1), TINT),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        luong += [hop, Spacer(1, 7 * mm)]

        nhom_truoc = None
        for m in bao_cao["sections"]:
            khoi = []
            if m["group"] != nhom_truoc:
                if nhom_truoc is not None:
                    khoi.append(PageBreak())
                nhom_truoc = m["group"]
                khoi += [
                    Paragraph(_esc(NHOM[ngon_ngu].get(nhom_truoc, nhom_truoc)), st_part),
                    duong_ke(acc, 1.4, 0, 5 * mm),
                ]
            mau = colors.HexColor(MAU.get(m["id"], "#334155"))
            tieu_de_muc = Table([[
                Paragraph("<b>" + _esc(_s(m["title"])) + "</b>", ParagraphStyle(
                    "sh", fontName=font_bold, fontSize=11, leading=14, textColor=mau)),
                Paragraph(_esc(_dem_tin(len(m["items"]), ngon_ngu)), ParagraphStyle(
                    "shc", fontName=font, fontSize=7.2, leading=14, textColor=MUTED, alignment=2)),
            ]], colWidths=[doc.width * 0.7, doc.width * 0.3])
            tieu_de_muc.setStyle(TableStyle([
                ("LINEBELOW", (0, 0), (-1, -1), 1.4, mau),
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.4),
            ]))
            khoi += [Spacer(1, 4 * mm), tieu_de_muc, Spacer(1, 1.5 * mm)]
            dong = [[Paragraph(_esc(c["cot_thoi_gian"]), st_th),
                     Paragraph(_esc(c["cot_tieu_de"]), st_th),
                     Paragraph(_esc(c["cot_tom_tat"]), st_th)]]
            for it in m["items"]:
                o_td = []
                if it["category"]:
                    o_td.append(Paragraph(_esc(it["category"].upper()), st_tag))
                o_td.append(tieu_de_co_link(it))
                if it["source"]:
                    o_td.append(Paragraph("<i>" + _esc(it["source"]) + "</i>", st_small))
                tom_tat = _esc(it["summary"]) if it["summary"] else "<i>" + _esc(c["khong_co_tom_tat"]) + "</i>"
                _m = _RE_NGAY_GIO.match(_s(it["time"]))
                if _m:
                    o_gio = [Paragraph("<b>" + _esc(_m.group(2)) + "</b>", ParagraphStyle(
                        "tm", parent=st_small, fontName=font_bold, textColor=NAVY, fontSize=8.6)),
                        Paragraph(_esc(_m.group(1)), ParagraphStyle(
                            "td", parent=st_small, fontSize=6.8, leading=9))]
                else:
                    o_gio = Paragraph("<b>" + _esc(it["time"]) + "</b>", ParagraphStyle(
                        "tm", parent=st_small, fontName=font_bold, textColor=NAVY, fontSize=8.6))
                dong.append([
                    o_gio,
                    o_td if len(o_td) > 1 else o_td[0],
                    Paragraph(tom_tat, st_o_j),
                ])
            khoi.append(bang_tin(dong))
            luong += khoi

        # Danh mục bài báo gốc
        dong_ref = []
        for m in bao_cao["sections"]:
            for it in m["items"]:
                if not it["link"]:
                    continue
                dong_ref.append([
                    Paragraph("<b>" + _esc(it["title"]) + "</b><br/>" +
                              _esc(f"{it['source']} {it['time']}"), st_o),
                    Paragraph("<link href='" + _esc_attr(it["link"]) + "' color='#1450c8'>" +
                              _esc(it["link"]) + "</link>", st_small),
                ])
        if dong_ref:
            refs = Table(dong_ref, colWidths=[doc.width * 0.52, doc.width * 0.48])
            refs.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LINEBELOW", (0, 0), (-1, -2), 0.4, RULE),
            ]))
            luong += [PageBreak(), Paragraph(_esc(c["tham_khao"]), st_part),
                      duong_ke(NAVY, 1.4, 0, 4 * mm),
                      Paragraph(_esc(c["tham_khao_ghichu"]), st_small), Spacer(1, 3 * mm), refs]

        # Thông tin tạo báo cáo
        thong_tin = [
            (c["tt_ngay"], ngay), (c["tt_ban"], phien), (c["tt_ngon_ngu"], c["ngon_ngu_ten"]),
            (c["tt_tao_luc"], gio), (c["tt_tong_tin"], str(st["included"])),
            (c["tt_bo_qua"], str(st["skipped"])), (c["tt_mui_gio"], "Asia/Ho_Chi_Minh (GMT+7)"),
            (c["tt_nguon"], c["nguon_du_lieu"]),
            (c["tt_cong_cu"], "Daily News pipeline (Python + Gemini + ReportLab)" +
             (f" · {ten_file}" if ten_file else "")),
        ]
        b = Table([[_esc(k), _esc(v)] for k, v in thong_tin], colWidths=[46 * mm, doc.width - 46 * mm])
        b.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 8.4),
            ("GRID", (0, 0), (-1, -1), 0.4, RULE),
            ("BACKGROUND", (0, 0), (0, -1), TINT),
            ("TEXTCOLOR", (0, 0), (0, -1), MUTED),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        luong += [PageBreak(), Paragraph(_esc(c["thong_tin_tao"]), st_part),
                  duong_ke(colors.HexColor("#5b6779"), 1.4, 0, 4 * mm), b,
                  Spacer(1, 3 * mm), Paragraph(_esc(c["canh_bao_ai"]), st_small)]

    if not any(isinstance(x, PageBreak) for x in luong):
        luong.append(PageBreak())
    doc.build(luong)
    return duong_dan_ra


def _ghi_pdf(goi, ngon_ngu, duong_dan_ra, ten_file=""):
    """Ghi PDF: ưu tiên WeasyPrint, tự chuyển sang ReportLab nếu không có."""
    HTML = _weasyprint()
    if HTML is not None:
        bao_cao = du_lieu_bao_cao(goi, ngon_ngu)
        HTML(string=xay_html(bao_cao, ngon_ngu, kem_bia=True, ten_file=ten_file)).write_pdf(duong_dan_ra)
        return
    _ghi_pdf_reportlab(du_lieu_bao_cao(goi, ngon_ngu), ngon_ngu, duong_dan_ra, ten_file=ten_file)


def tao_pdf(goi, ngon_ngu, duong_dan_ra, ten_file=""):
    """Xuất PDF một ngôn ngữ ('vi' hoặc 'en') từ kho của một ngày.

    Trả về dict metadata: ngôn ngữ, số tin in ra, số tin bị bỏ, đường dẫn, số byte.
    """
    if ngon_ngu not in ("vi", "en"):
        raise ValueError(f"tao_pdf() chỉ nhận 'vi' hoặc 'en', nhận được {ngon_ngu!r}")
    bao_cao = du_lieu_bao_cao(goi, ngon_ngu)
    os.makedirs(os.path.dirname(os.path.abspath(duong_dan_ra)) or ".", exist_ok=True)
    _ghi_pdf(goi, ngon_ngu, duong_dan_ra, ten_file=ten_file)
    return {
        "lang": ngon_ngu,
        "path": duong_dan_ra,
        "date": bao_cao["date"],
        "edition": bao_cao["edition"],
        "generated_at": bao_cao["generated_at"],
        "included": bao_cao["stats"]["included"],
        "skipped": bao_cao["stats"]["skipped"],
        "bytes": os.path.getsize(duong_dan_ra) if os.path.exists(duong_dan_ra) else 0,
    }


def tao_pdf_song_ngu(goi, duong_dan_ra, ten_file=""):
    """Xuất MỘT file PDF song ngữ: phần tiếng Việt trước, phần tiếng Anh sau."""
    bao_cao_vi = du_lieu_bao_cao(goi, "vi")
    bao_cao_en = du_lieu_bao_cao(goi, "en")
    # Phần tiếng Anh luôn sang trang mới (mỗi phần có bìa riêng)
    phan_vi = xay_html(bao_cao_vi, "vi", kem_bia=True, ten_file=ten_file)
    phan_en = xay_html(bao_cao_en, "en", kem_bia=True, ten_file=ten_file)
    html_gop = phan_vi.replace(
        "</body></html>",
        "<div style='page-break-before:always'></div>" + phan_en.split("<body>", 1)[1],
    )
    os.makedirs(os.path.dirname(os.path.abspath(duong_dan_ra)) or ".", exist_ok=True)
    HTML = _weasyprint()
    if HTML is not None:
        HTML(string=html_gop).write_pdf(duong_dan_ra)
    else:
        # Fallback: dựng riêng hai phần bằng ReportLab rồi gộp trong một file.
        from pypdf import PdfWriter, PdfReader
        tam_vi = duong_dan_ra + ".vi.pdf"
        tam_en = duong_dan_ra + ".en.pdf"
        try:
            _ghi_pdf_reportlab(bao_cao_vi, "vi", tam_vi, ten_file=ten_file)
            _ghi_pdf_reportlab(bao_cao_en, "en", tam_en, ten_file=ten_file)
            writer = PdfWriter()
            for phan in (tam_vi, tam_en):
                for trong in PdfReader(phan).pages:
                    writer.add_page(trong)
            with open(duong_dan_ra, "wb") as f:
                writer.write(f)
        finally:
            for x in (tam_vi, tam_en):
                if os.path.exists(x):
                    os.remove(x)
    return {
        "lang": "bilingual",
        "path": duong_dan_ra,
        "date": bao_cao_vi["date"],
        "edition": bao_cao_vi["edition"],
        "generated_at": bao_cao_vi["generated_at"],
        "included": bao_cao_vi["stats"]["included"] + bao_cao_en["stats"]["included"],
        "skipped": bao_cao_vi["stats"]["skipped"] + bao_cao_en["stats"]["skipped"],
        "included_vi": bao_cao_vi["stats"]["included"],
        "included_en": bao_cao_en["stats"]["included"],
        "bytes": os.path.getsize(duong_dan_ra) if os.path.exists(duong_dan_ra) else 0,
    }


def tao_bo_pdf(goi, ngon_ngu, thu_muc_ra, tien_to=None, thoi_diem=None):
    """Xuất bộ PDF theo ngôn ngữ yêu cầu.

    ngon_ngu: 'vi' | 'en' | 'bilingual' (bilingual = 1 file gộp cả hai phần).
    tien_to:  tiền tố tên file (mặc định Daily_News_<Lang>); có thể dùng để tạo tên
              duy nhất cho từng lần chạy (tránh ghi đè báo cáo cũ).
    Trả về danh sách metadata (1 phần tử với vi/en/bilingual).
    """
    if ngon_ngu not in NGON_NGU_HOP_LE:
        raise ValueError(f"Ngôn ngữ không hỗ trợ: {ngon_ngu!r}")
    os.makedirs(thu_muc_ra, exist_ok=True)
    thoi_diem = thoi_diem or datetime.now()
    if tien_to:
        # tien_to có thể là "Daily_News_English_2026-12-07_073100" hoặc tên file đầy đủ
        ten = tien_to if tien_to.lower().endswith(".pdf") else f"{tien_to}.pdf"
    else:
        ten = ten_file_pdf(ngon_ngu, thoi_diem)
    duong_dan = os.path.join(thu_muc_ra, ten)
    if ngon_ngu == "bilingual":
        return [tao_pdf_song_ngu(goi, duong_dan, ten_file=ten)]
    return [tao_pdf(goi, ngon_ngu, duong_dan, ten_file=ten)]


# ----------------------------------------------------------------------
# CLI (chạy tay để kiểm tra / xuất lại báo cáo của một ngày)
# ----------------------------------------------------------------------
def _doc_kho(ngay, thu_muc_du_lieu):
    duong_dan = os.path.join(thu_muc_du_lieu, f"{ngay}.json")
    with open(duong_dan, "r", encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    import argparse

    goc = os.path.dirname(os.path.abspath(__file__))
    p = argparse.ArgumentParser(description="Xuất PDF báo cáo từ kho docs/data/.")
    p.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"), help="Ngày dữ liệu YYYY-MM-DD")
    p.add_argument("--lang", default="vi", choices=NGON_NGU_HOP_LE)
    p.add_argument("--data-dir", default=os.path.join(goc, "docs", "data"))
    p.add_argument("--out", default="", help="Đường dẫn file PDF đầu ra (mặc định: tên tự sinh trong thư mục hiện tại)")
    args = p.parse_args(argv)

    goi = _doc_kho(args.date, args.data_dir)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        if args.lang == "bilingual":
            meta = tao_pdf_song_ngu(goi, args.out)
        else:
            meta = tao_pdf(goi, args.lang, args.out)
    else:
        meta = tao_bo_pdf(goi, args.lang, goc)[0]
    print(f"✅ {meta['lang']}: {meta['path']} ({meta['bytes']} bytes, "
          f"{meta['included']} tin, bỏ {meta['skipped']} tin chưa có nội dung phù hợp)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
