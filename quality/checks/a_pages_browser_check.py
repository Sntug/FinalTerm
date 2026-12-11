"""Historical UI checker: selectors belong to the pre-simplification interface.

For current v5 use quality/checks/ui_demo_browser_check.py.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qs


def run(url, out, channel="msedge"):
    from playwright.sync_api import sync_playwright, expect
    expect.set_options(timeout=60000)
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.username or parsed.password:
        raise ValueError("Browser check requires a local app URL")
    out.mkdir(parents=True, exist_ok=True)
    errors, blocked, checks = [], set(), []
    def idle(page):
        expect(page.get_by_test_id("stApp")).to_have_attribute("data-test-script-state", "notRunning", timeout=60000)
        expect(page.locator('[data-stale="true"]')).to_have_count(0, timeout=60000)
    def capture(page, name):
        idle(page)
        page.screenshot(path=str(out / name))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=channel, headless=True)
        browser_version = browser.version
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, reduced_motion="reduce")
        def route(request):
            parts = urlsplit(request.request.url)
            if parts.scheme in ("http", "https") and parts.netloc != parsed.netloc:
                blocked.add(parts.netloc)
                request.abort()
            else:
                request.continue_()
        context.route("**/*", route)
        page = context.new_page()
        page.set_default_timeout(60000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url.rstrip("/") + "/Xu_huong", wait_until="domcontentloaded")
        expect(page.get_by_role("heading", name="Xu hướng nghiên cứu", exact=True)).to_be_visible()
        expect(page.get_by_text("350/350", exact=True)).to_be_visible()
        expect(page.locator('[data-testid="stPlotlyChart"]').first.locator(".js-plotly-plot")).to_be_visible()
        capture(page, "trend_overview.png")
        checks.append("trend default: counts, Wilson chart, period labels")
        page.get_by_role("tab", name="Mới nổi", exact=True).click()
        expect(page.get_by_text("Chưa có chủ đề trong phạm vi lọc đạt điều kiện mới nổi ở cặp kỳ này.", exact=True)).to_be_visible()
        checks.append("emerging empty state")
        page.get_by_role("tab", name="CVPR và ICCV 2025", exact=True).click()
        expect(page.get_by_role("heading", name="CVPR 2025 − ICCV 2025", exact=True)).to_be_visible()
        checks.append("fixed 2025 cross-venue comparison")
        page.get_by_role("tab", name="Phổ biến", exact=True).click()
        page.get_by_role("combobox", name="Hội nghị", exact=True).click()
        page.get_by_role("option", name="ICCV", exact=True).click()
        expect(page.get_by_text(re.compile("ICCV2023 → ICCV2025 · Đủ điều kiện"))).to_be_visible()
        checks.append("venue change updates comparison and period")
        page.get_by_role("combobox", name="Hội nghị", exact=True).click()
        page.get_by_role("option", name="CVPR", exact=True).click()
        page.get_by_role("textbox", name="Tìm chủ đề", exact=True).fill("method:diffusion-model")
        page.get_by_role("textbox", name="Tìm chủ đề", exact=True).press("Enter")
        link = page.get_by_role("link", name=re.compile("Xem chủ đề phổ biến: Diffusion Model"))
        expect(link).to_be_visible()
        page.get_by_role("tab", name="Tăng / giảm", exact=True).click()
        expect(page.get_by_role("heading", name="CVPR2025 → CVPR2026", exact=True)).to_be_visible()
        capture(page, "trend_change.png")
        checks.append("search exact ID retains change labels and q")
        page.get_by_role("tab", name="Phổ biến", exact=True).click()
        link.click()
        expect(page.get_by_role("heading", name="Khám phá chủ đề", exact=True)).to_be_visible()
        expect(page.get_by_role("heading", name="Diffusion Model", exact=True)).to_be_visible()
        assert parse_qs(urlsplit(page.url).query)["topic_id"] == ["method:diffusion-model"]
        topic_path = urlsplit(page.url).path
        checks.append("trend-to-topic link preserves exact topic/period")
        page.get_by_role("combobox", name="Kỳ nghiên cứu", exact=True).click()
        page.get_by_role("option", name="CVPR2025", exact=True).click()
        expect(page.get_by_text("21/350", exact=True)).to_be_visible()
        capture(page, "topic_overview.png")
        page.get_by_text("Neo4j", exact=True).click()
        expect(page.get_by_role("radio", name="Neo4j", exact=True)).to_be_checked()
        expect(page.get_by_text(re.compile("Neo4j đối chiếu H8"))).to_be_visible()
        expect(page.get_by_text("21/350", exact=True)).to_be_visible()
        expect(page.locator('[data-testid="stException"]')).to_have_count(0)
        idle(page)
        checks.append("Neo4j mode: H8 binding and identical counts")
        page.get_by_role("tab", name="Bài nguồn", exact=True).click()
        idle(page)
        frames = [frame for frame in page.frames if frame != page.main_frame]
        if not frames:
            page.locator("iframe").first.wait_for()
            frames = [frame for frame in page.frames if frame != page.main_frame]
        graph_frame = frames[0]
        graph_frame.locator("canvas").wait_for(state="visible")
        nodes = graph_frame.evaluate("network.body.data.nodes.getIds().length")
        assert graph_frame.evaluate('document.body.innerHTML.includes("fitVisibleGraph")')
        assert nodes >= 3
        page.locator("iframe").first.scroll_into_view_if_needed()
        capture(page, "topic_graph.png")
        page.get_by_text("Bằng chứng trích xuất và ID để đối chiếu", exact=True).click()
        expect(page.get_by_text(re.compile("^evidence:[0-9a-f]{64}$")).first).to_be_visible()
        checks.append("real directed subgraph and extract evidence")
        page.get_by_role("tab", name="Liên quan", exact=True).click()
        expect(page.get_by_role("heading", name="Chủ đề tương tự", exact=True)).to_be_visible()
        group_link = page.get_by_role("link", name=re.compile("^Mở nhóm "))
        expect(group_link).to_be_visible()
        group_params = parse_qs(urlsplit(group_link.get_attribute("href")).query)
        assert group_params["edition"] == ["CVPR2025"]
        assert group_params["topic"] == ["method:diffusion-model"]
        group_id = group_params["community"][0]
        expect(page.get_by_text("Chưa có dữ liệu chủ đề tương tự đã xác nhận cùng bản dữ liệu này.", exact=True)).to_have_count(0)
        checks.append("bound real H9/H12 are displayed")
        group_link.click()
        expect(page.get_by_role("heading", name="Nhóm nghiên cứu", exact=True)).to_be_visible()
        expect(page.get_by_role("combobox", name="Kỳ", exact=True)).to_have_value("CVPR2025")
        expect(page.get_by_role("combobox", name="Cộng đồng", exact=True)).to_have_value(re.compile(re.escape(group_id)))
        capture(page, "group_leaders.png")
        back = page.get_by_role("link", name="Mở trang Chủ đề cho chủ đề này", exact=True)
        expect(back).to_be_visible()
        back.click()
        expect(page.get_by_role("heading", name="Diffusion Model", exact=True)).to_be_visible()
        expect(page.get_by_text("21/350", exact=True)).to_be_visible()
        checks.append("topic/group round trip preserves topic, group and edition")
        page.goto(url.rstrip("/") + topic_path + "?topic_id=missing-topic", wait_until="domcontentloaded")
        expect(page.get_by_text("Chủ đề trong liên kết không có trong bản dữ liệu này. Chọn một chủ đề hợp lệ ở thanh bên.", exact=True)).to_be_visible()
        expect(page.locator('[data-testid="stMetric"]')).to_have_count(0)
        checks.append("unknown topic link does not show unrelated data")
        page.goto(url.rstrip("/") + topic_path + "?topic_id=dataset%3Aade20k&venue_edition=CVPR2024", wait_until="domcontentloaded")
        expect(page.get_by_text("0/350", exact=True)).to_be_visible()
        checks.append("known topic with zero papers keeps full sample denominator")
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(url.rstrip("/") + "/Xu_huong", wait_until="domcontentloaded")
        expect(page.get_by_role("heading", name="Xu hướng nghiên cứu", exact=True)).to_be_visible()
        expect(page.get_by_text("350/350", exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        capture(page, "trend_mobile.png")
        page.goto(url.rstrip("/") + topic_path + "?topic_id=method%3Adiffusion-model&venue_edition=CVPR2025", wait_until="domcontentloaded")
        expect(page.get_by_text("21/350", exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        capture(page, "topic_mobile.png")
        checks.append("390px mobile: both pages without document overflow")
        assert not errors, errors
        browser.close()
    result = dict(passed=True, browser_channel=channel, browser_version=browser_version, checks=checks, checks_passed=len(checks),
                  page_errors=errors, external_hosts_blocked=sorted(blocked), graph_nodes=nodes,
                  screenshots=sorted(p.name for p in out.glob("*.png")))
    (out / "browser_check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()
    print(json.dumps(run(args.url, args.out, args.channel), ensure_ascii=True, indent=2))
