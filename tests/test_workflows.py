# -*- coding: utf-8 -*-
"""Kiểm thử cấu hình GitHub Actions — chặn những lỗi chỉ lộ ra khi chạy thật.

Sự cố đã xảy ra (08/12/2026):
  * `kho_lanh.yml` ghi sổ kho lạnh rồi `git push` bằng GITHUB_TOKEN → GitHub KHÔNG kích hoạt
    workflow "Trien khai web khi docs thay doi" (chặn vòng lặp), nên sổ đã đổi trên main mà
    trang web vẫn phục vụ bản cũ. Tương tự với `don_kho.yml`.
  * `tools/khoi_phuc_pdf.py` đọc PDF bằng `text=True` → UnicodeDecodeError.

Test ở đây đọc thẳng file YAML để bắt hai loại lỗi đó trước khi merge.
"""
import os
import re
import sys

import pytest

yaml = pytest.importorskip("yaml")

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(GOC, ".github", "workflows")


def _wf(ten):
    with open(os.path.join(WF, ten), encoding="utf-8") as f:
        return yaml.safe_load(f)


def _cac_buoc(bien_phap):
    job = list(bien_phap["jobs"].values())[0]
    return job, [b.get("name", "") for b in job["steps"]], job["steps"]


def _buoc(steps, tu_khoa):
    for b in steps:
        if tu_khoa in (b.get("name") or ""):
            return b
    return None


@pytest.mark.parametrize("ten_file", ["kho_lanh.yml", "don_kho.yml"])
def test_workflow_co_push_thi_phai_tu_deploy(ten_file):
    """Workflow nào `git push` vào main cũng phải tự deploy Pages.

    Vì push bằng GITHUB_TOKEN không kích hoạt workflow khác (GitHub chặn vòng lặp), nên nếu
    không tự deploy thì web sẽ mãi phục vụ bản cũ.
    """
    bp = _wf(ten_file)
    job, ten_buoc, steps = _cac_buoc(bp)

    co_push = any("git push" in (b.get("run") or "") for b in steps)
    if not co_push:
        pytest.skip(f"{ten_file} không push nên không cần tự deploy")

    assert "pages" in job.get("permissions", {}), f"{ten_file}: thiếu quyền pages: write"
    assert "id-token" in job.get("permissions", {}), f"{ten_file}: thiếu quyền id-token: write"
    assert _buoc(steps, "Dong goi lai trang web"), f"{ten_file}: thiếu bước đóng gói trang web"
    deploy = _buoc(steps, "Trien khai len GitHub Pages") or _buoc(steps, "GitHub Pages")
    assert deploy, f"{ten_file}: thiếu bước deploy-pages"
    assert "deploy-pages@" in str(deploy.get("uses") or ""), f"{ten_file}: không dùng actions/deploy-pages"


@pytest.mark.parametrize("ten_file", ["kho_lanh.yml", "don_kho.yml"])
def test_deploy_chi_chay_khi_that_su_co_thay_doi(ten_file):
    """Deploy lại tốn ~1 phút; chỉ chạy khi commit thật sự thay đổi dữ liệu."""
    bp = _wf(ten_file)
    _, _, steps = _cac_buoc(bp)
    goi = _buoc(steps, "Dong goi lai trang web")
    if not goi:
        pytest.skip("workflow này không deploy")
    dieu_kien = goi.get("if") or ""
    assert "co_thay_doi" in dieu_kien, "bước deploy phải có điều kiện 'co_thay_doi'"
    # bước ghi commit phải xuất biến đó ra GITHUB_OUTPUT
    luu = _buoc(steps, "Luu")
    assert luu and "GITHUB_OUTPUT" in (luu.get("run") or ""), "bước lưu phải ghi biến co_thay_doi"


def test_kho_lanh_luu_tru_truoc_khi_don():
    """Thứ tự trong don_kho.yml: lưu trữ + kiểm chứng link PHẢI đứng trước bước xoá file."""
    bp = _wf("don_kho.yml")
    _, ten_buoc, _ = _cac_buoc(bp)
    i_luu_tru = next(i for i, t in enumerate(ten_buoc) if "GitHub Release" in t or "kho lanh" in t.lower())
    i_don = next(i for i, t in enumerate(ten_buoc) if "don PDF cu" in t)
    assert i_luu_tru < i_don, "phải lưu trữ PDF lên Release TRƯỚC khi dọn khỏi Git"


def test_kho_lanh_kiem_chung_link_sau_khi_upload():
    bp = _wf("kho_lanh.yml")
    _, ten_buoc, _ = _cac_buoc(bp)
    i_upload = next(i for i, t in enumerate(ten_buoc) if "Release" in t)
    i_kiem = next(i for i, t in enumerate(ten_buoc) if "Kiem chung link" in t)
    assert i_upload < i_kiem, "phải kiểm chứng link SAU khi upload"


def test_ci_chay_ca_kho_lanh_va_kiem_tra_kho():
    bp = _wf("ci.yml")
    _, _, steps = _cac_buoc(bp)
    lenh = " ".join((b.get("run") or "") for b in steps)
    assert "tests/frontend_test.js" in lenh, "CI chưa chạy kiểm thử giao diện"
    assert "pytest" in lenh, "CI chưa chạy pytest"
    assert "tools.soat_du_lieu" in lenh, "CI chưa soát dữ liệu"


def test_daily_news_deploy_dung_chung_nhom_pages_va_co_thu_lai():
    """Job deploy trong daily_news.yml phải xếp hàng cùng workflow deploy khác.

    Sự cố run 48030085533: job build push commit bằng GITHUB_TOKEN (để lưu bản tin). Push đó
    kích hoạt workflow "Trien khai web khi docs thay doi", chạy deploy Pages SONG SONG với job
    deploy-site trong cùng run -> một lần báo "No artifacts named github-pages were found".
    """
    bp = _wf("daily_news.yml")
    job = bp["jobs"]["deploy-site"]
    assert job.get("concurrency", {}).get("group") == "pages", "deploy-site phải dùng chung nhóm pages"
    ten = [b.get("name", "") for b in job["steps"]]
    assert any("thu lai" in t for t in ten), "thiếu bước deploy thử lại khi Pages báo lỗi nhất thời"
    # lần deploy đầu phải continue-on-error để còn cơ hội thử lại
    dau = [b for b in job["steps"] if (b.get("uses") or "").startswith("actions/deploy-pages")]
    assert dau and dau[0].get("continue-on-error") is True, "lần deploy đầu chưa cho phép thử lại"


def test_daily_news_cho_phep_chay_lai_tung_phien_va_ghi_log_minh_bach():
    """Khôi phục sáng/chiều phải chọn được phiên; cron không input vẫn dùng auto."""
    bp = _wf("daily_news.yml")
    trigger = bp.get("on") or bp.get(True)  # PyYAML 1.1 có thể đọc khóa `on` thành True
    inputs = trigger["workflow_dispatch"]["inputs"]
    assert inputs["phien"]["default"] == "auto"
    assert set(inputs["phien"]["options"]) == {"auto", "sang", "chieu"}

    steps = bp["jobs"]["build-and-publish"]["steps"]
    chon = _buoc(steps, "Xac dinh phien")
    assert chon, "thiếu bước chọn/ghi nhận phiên trước khi thu thập tin"
    lenh_chon = chon.get("run") or ""
    assert 'echo "PHIEN=$PHIEN_HIEU_LUC" >> "$GITHUB_ENV"' in lenh_chon
    assert "Thoi diem chay that (VN)" in lenh_chon
    assert "${{ inputs.phien || 'auto' }}" == (chon.get("env") or {}).get("PHIEN_CHON")

    luu = _buoc(steps, "Luu ban tin vao kho")
    assert luu and 'PHIEN_TEN="$PHIEN"' in (luu.get("run") or ""), \
        "tên commit phải dùng đúng phiên đã chọn, không suy đoán lại theo giờ chạy muộn"


def test_khoi_phuc_phien_kiem_thu_hai_lan_va_deploy():
    """Workflow khôi phục phải xem trước, kiểm tra sau sửa và không commit sổ test."""
    bp = _wf("khoi_phuc_phien.yml")
    trigger = bp.get("on") or bp.get(True)
    assert trigger["workflow_dispatch"]["inputs"]["ngay"]["required"] is True

    job = bp["jobs"]["khoi-phuc"]
    steps = job["steps"]
    ten = [b.get("name", "") for b in steps]
    i_truoc = ten.index("Kiem thu truoc khi khoi phuc")
    i_xem = ten.index("Xem truoc thay doi nhan phien")
    i_apply = ten.index("Gan phien theo gio dang va dung lai PDF")
    i_sau = ten.index("Kiem thu va soat lai sau khi khoi phuc")
    assert i_truoc < i_xem < i_apply < i_sau
    lenh_sau = steps[i_sau].get("run") or ""
    for bat_buoc in ("pytest", "frontend_test.js", "soat_du_lieu", "kiem_tra_kho"):
        assert bat_buoc in lenh_sau

    assert job.get("env", {}).get("NGAY_KHOI_PHUC") == "${{ inputs.ngay }}"
    for buoc in (steps[i_xem], steps[i_apply]):
        assert "${{ inputs.ngay }}" not in (buoc.get("run") or ""), "input phải đi qua env, không chèn vào shell"

    luu = _buoc(steps, "Luu du lieu va PDF")
    lenh_luu = luu.get("run") or ""
    assert "${{ inputs.ngay }}" not in lenh_luu
    assert "git checkout -- docs/data/_pdf_luu_tru.json" in lenh_luu
    assert "git push" in lenh_luu
    deploy = bp["jobs"]["deploy-site"]
    assert deploy.get("needs") == "khoi-phuc"
    assert deploy.get("permissions", {}).get("pages") == "write"
    assert deploy.get("permissions", {}).get("id-token") == "write"


def test_workflow_chay_pytest_phai_cai_dat_pytest():
    """Sự cố run 49364878930 (don-kho, 07/12/2026): `No module named pytest`.

    `don_kho.yml` và `xuat_bu_pdf.yml` chỉ cài requirements.txt (không có pytest) rồi chạy
    `python -m pytest` → job chết ngay bước kiểm thử, kho không được dọn.
    Quy tắc: workflow nào chạy pytest thì phải cài pytest TRƯỚC — qua requirements-dev.txt,
    hoặc `pip install ... pytest` đứng trước `python -m pytest` trong cùng lệnh (như kho_lanh.yml).
    """
    for ten in sorted(os.listdir(WF)):
        if not ten.endswith((".yml", ".yaml")):
            continue
        bp = _wf(ten)
        for job in (bp.get("jobs") or {}).values():
            steps = job.get("steps") or []
            # gom lệnh theo thứ tự, cắt ở bước pytest đầu tiên
            vong = []
            for b in steps:
                lenh = b.get("run") or ""
                vong.append(lenh)
                if "pytest" in lenh:
                    break
            vong = "\n".join(vong)
            if "python -m pytest" not in vong:
                continue  # workflow này không chạy pytest
            truoc_lenh_pytest = vong.split("python -m pytest")[0]
            cai_du = "requirements-dev.txt" in truoc_lenh_pytest or re.search(
                r"pip install[^\n&]*pytest", truoc_lenh_pytest
            )
            assert cai_du, (
                f"{ten}: chạy pytest nhưng chưa cài pytest trước đó "
                "(cần pip install -r requirements-dev.txt hoặc pip install ... pytest)"
            )
