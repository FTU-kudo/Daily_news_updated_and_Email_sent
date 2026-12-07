/**
 * Kiểm thử phía trang web (docs/index.html) — chạy bằng Node, không cần trình duyệt.
 * =================================================================================
 *   node tests/frontend_test.js
 *
 * Kiểm tra:
 *   - Trang có đủ 3 lựa chọn tải PDF (Việt / Anh / Song ngữ) và nhãn song ngữ.
 *   - Mã JavaScript hợp lệ và có hàm dựng khối tải xuống.
 *   - Hàm pdfCho() chọn đúng file theo ngôn ngữ, có fallback dữ liệu cũ ("pdfs").
 *   - Đổi ngôn ngữ đổi cả nhãn nút tải.
 *   - Không có lỗi cú pháp trong khối <script>.
 */
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const GOC = path.resolve(__dirname, "..");
const html = fs.readFileSync(path.join(GOC, "docs", "index.html"), "utf8");
const script = html.match(/<script>([\s\S]*)<\/script>/)[1];

let so_test = 0;
function test(ten, fn) {
  so_test++;
  try { fn(); console.log("  ✓ " + ten); }
  catch (e) { console.error("  ✗ " + ten + "\n    " + e.message); process.exitCode = 1; }
}

console.log("Kiểm thử giao diện (docs/index.html)");

/* ---------- 1. Cấu trúc HTML ---------- */
test("có khối tải xuống với 3 lựa chọn", () => {
  assert.ok(/function downloadPanel/.test(script), "thiếu downloadPanel()");
  assert.ok(/DL_LOAI/.test(script), "thiếu danh sách loại báo cáo");
  for (const khoa of ["dl_vi", "dl_en", "dl_bi", "dl_title", "dl_na", "dl_ok", "dl_err"]) {
    const so_lan = (script.match(new RegExp(khoa, "g")) || []).length;
    assert.ok(so_lan >= 2, "thiếu nhãn i18n " + khoa);   // phải có ở cả vi và en
  }
});

test("CSS dùng design tokens và có bố cục responsive", () => {
  assert.ok(fs.existsSync(path.join(GOC, "docs", "design-tokens.css")), "thiếu design-tokens.css");
  assert.ok(/<link rel="stylesheet" href="design-tokens\.css">/.test(html), "trang chưa nạp design-tokens.css");
  assert.ok(/\.dlbar \.links/.test(html), "thiếu thanh hành động tải PDF");
  assert.ok(/@media \(max-width: 1023px\)/.test(html) && /@media \(max-width: 767px\)/.test(html), "thiếu breakpoint tablet/mobile");
});

test("không còn header xanh đậm, pill button hay gradient trang trí", () => {
  const css = html.slice(html.indexOf("<style>"), html.indexOf("</style>"));
  assert.ok(!/radial-gradient|linear-gradient/.test(css), "không dùng gradient trên trang tin");
  assert.ok(!/border-radius: 999px/.test(css), "không dùng pill button cho action");
  assert.ok(!/backdrop-filter|blur\(/.test(css), "không dùng glassmorphism");
});

/* ---------- 2. Chạy JavaScript trong sandbox ---------- */
function dungSandbox(indexJson) {
  const daNap = [];
  const sandbox = {
    console: console,
    document: {
      documentElement: {},
      getElementById: () => ({ innerHTML: "", textContent: "", value: "", checked: false,
        addEventListener() {}, querySelectorAll: () => [], querySelector: () => null,
        setAttribute() {}, getAttribute: () => null, contains: () => false, focus() {},
        selectedOptions: [] }),
      querySelectorAll: () => [],
      querySelector: () => null,
      addEventListener() {},
      title: "",
    },
    localStorage: { getItem: () => null, setItem() {} },
    location: { hash: "" },
    window: { addEventListener() {}, scrollTo() {} },
    URLSearchParams: URLSearchParams,
    fetch: () => new Promise(() => {}),        // không tải dữ liệu thật
    setTimeout: setTimeout,
    Math: Math,
  };
  sandbox.globalThis = sandbox;
  // Bỏ phần init() (cần DOM/mạng) để chỉ kiểm thử các hàm thuần.
  const maKiemThu = script.replace(/init\(\);\s*$/, "") +
    "\n;globalThis.state = state; globalThis.I18N = I18N; globalThis.t = t;";
  vm.createContext(sandbox);
  vm.runInContext(maKiemThu, sandbox);
  return sandbox;
}

let sb;
test("sandbox chạy được và đủ hàm dựng khối", () => {
  sb = dungSandbox();
  for (const ten of ["downloadPanel", "pdfCho", "ganSuKienTai", "switchLang", "itemHtml", "renderDay",
                     "renderSide", "segments", "heroNote", "renderStepper", "rankItem"]) {
    assert.strictEqual(typeof sb[ten], "function", "thiếu hàm " + ten);
  }
});

test("trang không còn badge phiên S / C trong sidebar", () => {
  assert.ok(!/i\.chip|class="chip/.test(html), "sidebar vẫn còn badge S/C");
  assert.ok(/d-dot/.test(html), "thiếu dot indicator cho ngày có bản dịch");
});

test("pdfCho() chọn đúng file theo ngôn ngữ", () => {
  sb.state.info["2026-12-07"] = {
    editions: ["sang", "chieu"],
    reports: {
      sang: { vi: "pdf/2026-12-07-sang.pdf", en: "pdf/2026-12-07-sang-en.pdf", bilingual: "pdf/2026-12-07-sang-bi.pdf" },
      chieu: { vi: "pdf/2026-12-07-chieu.pdf", en: "pdf/2026-12-07-chieu-en.pdf" },
    },
  };
  sb.state.ed = "";
  const co = sb.pdfCho("2026-12-07");
  // Thứ tự phiên là sáng -> chiều: lấy bản đầu tiên có sẵn của từng ngôn ngữ
  assert.strictEqual(co.vi.href, "pdf/2026-12-07-sang.pdf");
  assert.strictEqual(co.en.href, "pdf/2026-12-07-sang-en.pdf");
  assert.strictEqual(co.bilingual.href, "pdf/2026-12-07-sang-bi.pdf");
});

test("pdfCho() tôn trọng bộ lọc phiên", () => {
  sb.state.ed = "sang";
  const co = sb.pdfCho("2026-12-07");
  assert.strictEqual(co.vi.href, "pdf/2026-12-07-sang.pdf");
  assert.strictEqual(co.en.href, "pdf/2026-12-07-sang-en.pdf");
  sb.state.ed = "";
});

test("pdfCho() lùi về dữ liệu cũ (chỉ có pdfs tiếng Việt)", () => {
  sb.state.info["2026-11-01"] = { editions: ["sang"], pdfs: { sang: "pdf/2026-11-01-sang.pdf" } };
  const co = sb.pdfCho("2026-11-01");
  assert.strictEqual(co.vi.href, "pdf/2026-11-01-sang.pdf");
  assert.strictEqual(co.en, undefined, "ngày cũ chưa có bản tiếng Anh");
});

test("pdfCho() bỏ qua đường dẫn không hợp lệ", () => {
  sb.state.info["2026-11-02"] = { editions: ["sang"], reports: { sang: { en: "javascript:alert(1)" } } };
  assert.strictEqual(Object.keys(sb.pdfCho("2026-11-02")).length, 0);
});

test("downloadPanel() là thanh hành động phụ với 3 liên kết ngôn ngữ", () => {
  sb.state.lang = "vi";
  const htmlDay = sb.downloadPanel("2026-12-07");
  assert.ok(/data-pdf="pdf\/2026-12-07-sang-en.pdf"/.test(htmlDay), "thiếu nút tải bản tiếng Anh");
  assert.ok(/data-pdf="pdf\/2026-12-07-sang-bi.pdf"/.test(htmlDay), "thiếu nút tải bản song ngữ");
  assert.ok(/Tải báo cáo PDF/.test(htmlDay), "thiếu nhãn hành động tải");
  assert.ok(/class="dlbar"/.test(htmlDay), "phải là thanh hành động một dòng, không phải 3 card lớn");
  assert.ok(!/class="card/.test(htmlDay), "không dùng card lớn cho PDF");
  const htmlThieu = sb.downloadPanel("2026-11-02");
  assert.ok(/Chưa có/.test(htmlThieu), "phải báo thiếu file rõ ràng");
  assert.ok(/class="na"/.test(htmlThieu));
});

test("đổi ngôn ngữ đổi nhãn nút tải (không dịch tên riêng)", () => {
  sb.state.lang = "en";
  const htmlEn = sb.downloadPanel("2026-12-07");
  assert.ok(/Download the PDF/.test(htmlEn));
  assert.ok(/Bilingual/.test(htmlEn));
  assert.ok(/t\(/.test(script));       // nhãn lấy từ bảng i18n, không hard-code trong HTML
  sb.state.lang = "vi";
  assert.ok(/Tải báo cáo PDF/.test(sb.downloadPanel("2026-12-07")));
});

test("mỗi thẻ tải có aria/rel an toàn và không dùng javascript:", () => {
  sb.state.lang = "vi";
  const out = sb.downloadPanel("2026-12-07");
  assert.ok(!/href="javascript:/.test(out));
  assert.ok(/rel="noopener"/.test(out));
});

test("bản tiếng Anh của trang có nhãn tải đủ 3 ngôn ngữ", () => {
  const khoi = script.slice(script.indexOf("  en: {"), script.indexOf("};", script.indexOf("  en: {")));
  for (const khoa of ["dl_vi", "dl_en", "dl_bi"]) assert.ok(khoi.includes(khoa), "thiếu " + khoa + " trong bảng en");
});

/* ---------- 3. Dữ liệu thật trong repo: ngày mới nhất phải có đủ 3 bản ---------- */
test("index.json thật: ngày mới nhất có đủ vi/en/bilingual", () => {
  const idx = JSON.parse(fs.readFileSync(path.join(GOC, "docs", "data", "index.json"), "utf8"));
  const ngay = idx.days[0];
  const langs = new Set();
  Object.values(ngay.reports || {}).forEach((theoPhien) => Object.keys(theoPhien).forEach((l) => langs.add(l)));
  ["vi", "en", "bilingual"].forEach((l) => assert.ok(langs.has(l), "thiếu bản " + l + " cho " + ngay.date));
  // File PDF được khai báo trong index phải tồn tại thật trên đĩa
  Object.values(ngay.reports).forEach((theoPhien) =>
    Object.values(theoPhien).forEach((duongDan) =>
      assert.ok(fs.existsSync(path.join(GOC, "docs", duongDan)), "thiếu file " + duongDan)));
});

test("mọi ngày có khai báo báo cáo đều trỏ tới file tồn tại", () => {
  const idx = JSON.parse(fs.readFileSync(path.join(GOC, "docs", "data", "index.json"), "utf8"));
  let soFile = 0;
  idx.days.forEach((ngay) => {
    Object.values(ngay.reports || {}).forEach((theoPhien) =>
      Object.values(theoPhien).forEach((duongDan) => {
        soFile++;
        assert.ok(/^pdf\/[\w.-]+\.pdf$/.test(duongDan), "đường dẫn lạ: " + duongDan);
        assert.ok(fs.existsSync(path.join(GOC, "docs", duongDan)), "thiếu file " + duongDan);
      }));
  });
  assert.ok(soFile > 0);
});

console.log(so_test + " kiểm thử giao diện " + (process.exitCode ? "THẤT BẠI" : "hoàn tất"));
