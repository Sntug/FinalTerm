"""Historical UI checker: selectors belong to the pre-simplification interface.

For current v5 use quality/checks/ui_demo_browser_check.py.
"""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect


def run(url, out):
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.username or parsed.password:
        raise ValueError("Only a local application URL is supported")
    out.mkdir(parents=True, exist_ok=True)
    checks, errors = [], []
    expect.set_options(timeout=30000)
    root = Path(__file__).resolve().parents[2]
    releases = json.loads((root / "config/active_release.json").read_text("utf-8"))
    release = releases["releases"][os.environ.get("MXH_RELEASE") or releases["default"]]
    manifest = json.loads((root / release["graph_dir"] / "snapshot_manifest.json").read_text("utf-8"))

    def home_graph(page, name):
        idle(page)
        page.locator("iframe").first.wait_for()
        frame = page.frames[1]
        frame.locator("canvas").wait_for()
        frame.wait_for_function("typeof network !== 'undefined' && network.physics.physicsEnabled === false", timeout=60000)
        expect(frame.locator("#loadingBar")).to_be_hidden(timeout=60000)
        assert frame.evaluate("network.body.data.nodes.length") == manifest["node_count"]
        assert frame.evaluate("network.body.data.edges.length") == manifest["edge_count"]
        assert frame.evaluate("Number.isFinite(network.getScale()) && network.getScale() > 0")
        assets = frame.evaluate("Array.from(document.querySelectorAll('script[src], link[rel=stylesheet]')).map(e => e.src || e.href)")
        assert not any(url.startswith(("http://", "https://", "//")) for url in assets), assets
        checks.append(name + "_full_graph_complete_and_local")

    def idle(page):
        expect(page.get_by_test_id("stApp")).to_have_attribute("data-test-script-state", "notRunning")
        expect(page.locator('[data-stale="true"]')).to_have_count(0)
        expect(page.get_by_test_id("stSkeleton")).to_have_count(0)
        expect(page.get_by_test_id("stException")).to_have_count(0)

    def capture(page, name):
        idle(page)
        assert page.get_by_test_id("stSidebar").locator("input, [role=combobox], [role=slider], [role=switch]").count() == 0, name + ": sidebar has filters"
        page.screenshot(path=str(out / (name + ".png")), full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2"), name + ": horizontal overflow"
        checks.append(name)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, reduced_motion="reduce")
        def local_route(route):
            return route.continue_() if (
                      urlsplit(route.request.url).scheme not in ("http", "https") or
                      urlsplit(route.request.url).netloc == parsed.netloc) else route.abort()
        context.route("**/*", local_route)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        expect(page.get_by_role("heading", name="Khám phá nghiên cứu Computer Vision")).to_be_visible()
        expect(page.get_by_text("1,750", exact=True)).to_be_visible()
        home_graph(page, "desktop")
        capture(page, "home_desktop")
        sidebar = page.get_by_test_id("stSidebar")
        sidebar.get_by_role("link", name="Tác giả & kết nối", exact=True).click()
        expect(page.get_by_role("heading", name="Phân tích mạng xã hội", exact=True)).to_be_visible()
        idle(page)
        page.locator("iframe").first.wait_for()
        frame = page.frames[1]
        frame.locator("canvas").wait_for()
        assert frame.evaluate("network.body.data.nodes.length") > 0
        assert frame.evaluate("network.body.data.edges.get().every(e => !e.arrows)")
        capture(page, "network_desktop")
        page.get_by_text("Tùy chọn hiển thị & lõi kết nối", exact=True).click()
        expect(page.get_by_text("Số kết nối tối thiểu trong lõi (k-core)", exact=True)).to_be_visible()
        page.get_by_text("Cách xếp hạng · PageRank", exact=True).click()
        expect(page.get_by_text("PageRank tính vị trí", exact=False)).to_be_visible()
        checks.append("advanced_network_controls_and_method")
        page.get_by_role("tab", name="Nhóm hợp tác", exact=True).click()
        expect(page.get_by_role("heading", name="Những cộng đồng nào cùng nghiên cứu?")).to_be_visible()
        capture(page, "communities_desktop")
        page.get_by_role("tab", name="Khoảng cách kết nối", exact=True).click()
        expect(page.get_by_text("Các tác giả cách nhau bao nhiêu bước?", exact=True)).to_be_visible()
        capture(page, "distances_desktop")
        page.get_by_role("tab", name="Dữ liệu & giới hạn").click()
        capture(page, "coverage_desktop")
        sidebar.get_by_role("link", name="Xu hướng nghiên cứu", exact=True).click()
        expect(page.get_by_role("heading", name="Xu hướng nghiên cứu", exact=True)).to_be_visible()
        expect(page.get_by_text("350/350", exact=True)).to_be_visible()
        capture(page, "trends_desktop")
        expect(page.get_by_role("combobox", name="Cặp kỳ so sánh", exact=True)).to_have_count(0)
        for label, name in [("Tăng / giảm", "changes"), ("Mới nổi", "emerging"), ("CVPR và ICCV 2025", "venue_gap")]:
            page.get_by_role("tab", name=label, exact=True).click()
            expect(page.get_by_role("combobox", name="Kỳ xem mức phổ biến", exact=True)).to_have_count(0)
            if name == "venue_gap":
                expect(page.get_by_role("combobox", name="Hội nghị", exact=True)).to_have_count(0)
            else:
                expect(page.get_by_role("combobox", name="Cặp kỳ so sánh", exact=True)).to_be_visible()
            capture(page, name + "_filters_desktop")
        page.get_by_role("tab", name="Phổ biến", exact=True).click()
        page.get_by_role("tab", name="Tăng / giảm", exact=True).click()
        expect(page.get_by_text("↑ Xanh:", exact=False)).to_be_visible()
        page.get_by_text("Đọc kết quả tăng / giảm như thế nào?", exact=True).click()
        expect(page.get_by_text("Từ 5% lên 8%", exact=False)).to_be_visible()
        page.get_by_role("tab", name="Phổ biến", exact=True).click()
        page.get_by_text("Xem bảng và chọn kết quả khác", exact=True).first.click()
        expect(page.get_by_test_id("stDataFrame").first).to_be_visible()
        checks.append("trend_methods_and_full_table")
        page.get_by_role("textbox", name="Tìm chủ đề", exact=True).fill("method:diffusion-model")
        page.get_by_role("textbox", name="Tìm chủ đề", exact=True).press("Enter")
        page.get_by_role("link", name="Xem chủ đề phổ biến: Diffusion Model").click()
        expect(page.get_by_role("heading", name="Diffusion Model", exact=True)).to_be_visible()
        capture(page, "topic_desktop")
        page.get_by_role("tab", name="Bài nguồn").click()
        idle(page)
        page.locator("iframe").first.scroll_into_view_if_needed()
        page.frames[1].locator("canvas").wait_for()
        capture(page, "evidence_desktop")
        sidebar.get_by_role("link", name="Nhóm nghiên cứu", exact=True).click()
        expect(page.get_by_role("heading", name="Nhóm nghiên cứu", exact=True)).to_be_visible()
        capture(page, "groups_desktop")
        sidebar.get_by_role("link", name="Hỏi đáp", exact=True).click()
        expect(page.get_by_role("heading", name="Hỏi đáp trên đồ thị", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Nhóm nào đang làm chủ đề đó?", exact=True)).to_be_disabled()
        capture(page, "chat_desktop")
        page.get_by_role("button", name="Chủ đề nào tăng mạnh nhất ở CVPR?", exact=True).click()
        expect(page.get_by_test_id("stChatMessage")).to_have_count(2)
        expect(page.get_by_role("button", name="Nhóm nào đang làm chủ đề đó?", exact=True)).to_be_enabled()
        capture(page, "chat_answer_desktop")

        # Fresh mobile sessions ensure responsive navigation starts collapsed.
        for path, name, heading in [
                ("", "home_mobile", "Khám phá nghiên cứu Computer Vision"),
                ("/Mang_luoi", "network_mobile", "Phân tích mạng xã hội"),
                ("/Xu_huong", "trends_mobile", "Xu hướng nghiên cứu"),
                ("/a_Chu_de?topic_id=method:diffusion-model&venue_edition=CVPR2025", "topic_mobile", "Khám phá chủ đề"),
                ("/b_Nhom", "groups_mobile", "Nhóm nghiên cứu"),
                ("/Hoi_dap", "chat_mobile", "Hỏi đáp trên đồ thị")]:
            mobile_context = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
            mobile_context.route("**/*", local_route)
            mobile = mobile_context.new_page()
            mobile.on("pageerror", lambda error: errors.append(str(error)))
            mobile.goto(url.rstrip("/") + path)
            expect(mobile.get_by_role("heading", name=heading, exact=True)).to_be_visible()
            if name == "home_mobile":
                home_graph(mobile, "mobile")
            capture(mobile, name)
            if name == "trends_mobile":
                for label, shot in [("Tăng / giảm", "changes"), ("Mới nổi", "emerging"), ("CVPR và ICCV 2025", "venue_gap")]:
                    mobile.get_by_role("tab", name=label, exact=True).click()
                    capture(mobile, shot + "_filters_mobile")
            if name == "topic_mobile":
                mobile.get_by_role("tab", name="Hợp tác quốc gia", exact=True).click()
                expect(mobile.get_by_test_id("stSlider").filter(visible=True)).to_have_count(1)
                capture(mobile, "country_filters_mobile")
            if name == "network_mobile":
                mobile.get_by_role("heading", name="Ai có vị trí nổi bật trong mạng?").scroll_into_view_if_needed()
                mobile.frames[1].locator("canvas").wait_for()
                capture(mobile, "network_mobile_detail")
            if name == "home_mobile":
                metrics = mobile.get_by_test_id("stMetric")
                first, second = metrics.nth(0).bounding_box(), metrics.nth(1).bounding_box()
                assert second["x"] > first["x"] and abs(first["y"] - second["y"]) < 2
                assert mobile.get_by_test_id("stMetricLabel").first.locator("p").evaluate(
                    "e => getComputedStyle(e).whiteSpace") == "normal"
                checks.append("mobile_metric_labels_wrap")
                mobile.get_by_test_id("stExpandSidebarButton").click()
                expect(mobile.get_by_test_id("stSidebar").get_by_role("link", name="Xu hướng nghiên cứu", exact=True)).to_be_visible()
                checks.append("mobile_navigation")
                mobile.get_by_test_id("stSidebar").get_by_role("link", name="Xu hướng nghiên cứu", exact=True).click()
                expect(mobile.get_by_role("heading", name="Xu hướng nghiên cứu", exact=True)).to_be_visible()
                mobile.get_by_test_id("stSidebar").get_by_role("button", name="Collapse sidebar", exact=True).click()
                expect(mobile.get_by_test_id("stSidebar")).to_have_attribute("data-collapsed", "true")
                idle(mobile)
                mobile.get_by_role("textbox", name="Tìm chủ đề", exact=True).fill("no-such-topic")
                mobile.get_by_role("textbox", name="Tìm chủ đề", exact=True).press("Enter")
                mobile.get_by_role("button", name="Xóa bộ lọc chủ đề", exact=True).click()
                expect(mobile.get_by_role("textbox", name="Tìm chủ đề", exact=True)).to_have_value("")
                checks.append("mobile_filter_and_reset")
            mobile_context.close()
        browser.close()
    result = {"checks": checks, "page_errors": errors}
    (out / "checks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(result, ensure_ascii=False))
    if errors:
        raise AssertionError(errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:18501")
    parser.add_argument("--out", type=Path, default=Path(".venv-a4/ui_ux_preview"))
    args = parser.parse_args()
    run(args.url, args.out)
