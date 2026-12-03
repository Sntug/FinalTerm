"""Browser check of the required four-page demo, with SLM explicitly disabled."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def run(url, out, channel="msedge"):
    from playwright.sync_api import sync_playwright, expect
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.username or parsed.password:
        raise ValueError("Use an explicit loopback test app")
    expect.set_options(timeout=60000)
    out.mkdir(parents=True, exist_ok=True)
    checks, errors, blocked = [], [], set()
    def idle(page):
        expect(page.get_by_test_id("stApp")).to_have_attribute("data-test-script-state", "notRunning")
        expect(page.locator('[data-stale="true"]')).to_have_count(0)
        expect(page.get_by_test_id("stException")).to_have_count(0)
    def capture(page, name):
        idle(page)
        page.screenshot(path=str(out / name))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=channel, headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1080}, reduced_motion="reduce")
        def route(r):
            target = urlsplit(r.request.url)
            if target.scheme in ("http", "https") and target.netloc != parsed.netloc:
                blocked.add(target.netloc); r.abort()
            else:
                r.continue_()
        context.route("**/*", route)
        page = context.new_page(); page.set_default_timeout(60000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "/Xu_huong", wait_until="domcontentloaded")
        page.get_by_role("textbox", name="Tìm chủ đề", exact=True).fill("task:3d-reconstruction")
        page.get_by_role("textbox", name="Tìm chủ đề", exact=True).press("Enter")
        page.get_by_role("tab", name="Tăng / giảm", exact=True).click()
        expect(page.get_by_role("heading", name="CVPR2025 → CVPR2026", exact=True)).to_be_visible()
        capture(page, "c3_trend.png"); checks.append("trend: fixed CVPR2025 to CVPR2026 context")
        page.goto(url + "/a_Chu_de?topic_id=task%3A3d-reconstruction&venue_edition=CVPR2026", wait_until="domcontentloaded")
        expect(page.get_by_role("heading", name="3D Reconstruction", exact=True)).to_be_visible()
        expect(page.get_by_text("7/350", exact=True)).to_be_visible()
        capture(page, "c3_topic.png"); checks.append("topic: 3D Reconstruction 7/350 at CVPR2026")
        page.get_by_role("tab", name="Liên quan", exact=True).click()
        link = page.get_by_role("link", name="Mở nhóm C065", exact=True)
        expect(link).to_be_visible(); link.click()
        expect(page.get_by_role("combobox", name="Kỳ", exact=True)).to_have_value("CVPR2026")
        expect(page.get_by_role("combobox", name="Cộng đồng", exact=True)).to_have_value(re.compile("C065"))
        expect(page.get_by_text(re.compile("Nhóm có 1 bài .*350 bài của CVPR2026"))).to_be_visible()
        capture(page, "c3_group.png"); checks.append("group: C065 and same period, 1/1 source paper")
        page.goto(url + "/Hoi_dap", wait_until="domcontentloaded")
        toggle = page.get_by_label("Diễn giải bằng SLM (cần Ollama)", exact=True)
        expect(toggle).to_be_visible()
        if toggle.is_checked():
            toggle.focus(); toggle.press("Space")
        expect(toggle).not_to_be_checked()
        page.get_by_role("button", name="Chủ đề nào tăng mạnh nhất ở CVPR?", exact=True).click()
        expect(page.get_by_text(re.compile("4/350 → 7/350"))).to_be_visible()
        expect(page.get_by_text(re.compile("chưa đủ bằng chứng")).first).to_be_visible()
        page.get_by_role("button", name="Nhóm nào đang làm chủ đề đó?", exact=True).click()
        last = page.get_by_test_id("stChatMessage").last
        expect(last).to_contain_text("C065"); expect(last).to_contain_text("C213"); expect(last).to_contain_text("C516")
        expect(last).to_contain_text("1/1")
        expect(toggle).not_to_be_checked()
        capture(page, "c3_rag.png"); checks.append("two-turn RAG: descriptive label and three real 1/1 groups, SLM off")
        target = page.get_by_role("link", name="Đối chiếu trên trang Nhóm", exact=True)
        params = parse_qs(urlsplit(target.get_attribute("href")).query)
        assert params == dict(topic=["task:3d-reconstruction"], edition=["CVPR2026"], community=["C065"])
        target.click()
        expect(page.get_by_role("combobox", name="Cộng đồng", exact=True)).to_have_value(re.compile("C065"))
        expect(page.get_by_text(re.compile("Nhóm có 1 bài .*350 bài của CVPR2026"))).to_be_visible()
        capture(page, "c3_group_from_rag.png"); checks.append("RAG to group: same topic, group, edition and denominator")
        page.get_by_role("link", name="Mở trang Chủ đề cho chủ đề này", exact=True).click()
        expect(page.get_by_role("heading", name="3D Reconstruction", exact=True)).to_be_visible()
        expect(page.get_by_text("7/350", exact=True)).to_be_visible()
        capture(page, "c3_back_to_topic.png"); checks.append("group to topic round trip retains 3D Reconstruction and 7/350")
        assert not errors, errors
        version = browser.version; browser.close()
    result = dict(passed=True, checks=checks, checks_passed=len(checks), page_errors=errors,
                  browser_channel=channel, browser_version=version, slm_enabled=False,
                  external_hosts_blocked=sorted(blocked), screenshots=sorted(p.name for p in out.glob("*.png")),
                  limitation="A browser integration check; manual grading and SLM-enabled acceptance remain separate.")
    (out / "browser_check.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.url.rstrip("/"),args.out),ensure_ascii=True,indent=2))
