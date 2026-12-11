"""Current v5 UI smoke check using a fresh, headless browser session."""
import argparse
import json
from urllib.parse import urlsplit
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
parser=argparse.ArgumentParser(description="Current v5 UI desktop/mobile smoke checks")
parser.add_argument('--url',default='http://127.0.0.1:8505')
parser.add_argument('--out',type=Path,required=True)
parser.add_argument('--channel',default='msedge')
args=parser.parse_args()
parsed=urlsplit(args.url)
if parsed.scheme!='http' or parsed.hostname not in ('127.0.0.1','localhost') or parsed.username or parsed.password:
    raise ValueError('Only a local application URL without credentials is supported')
out=args.out
out.mkdir(parents=True,exist_ok=True)
expect.set_options(timeout=60000)
results=[]
def ready(page):
    expect(page.get_by_test_id('stApp')).to_have_attribute('data-test-script-state','notRunning')
    expect(page.locator('[data-stale="true"]')).to_have_count(0)
    expect(page.get_by_test_id('stSkeleton')).to_have_count(0)
    expect(page.get_by_test_id('stException')).to_have_count(0)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel=args.channel,headless=True)
    context=browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce')
    page=context.new_page()
    page.goto(args.url)
    expect(page.get_by_role('heading',name='Khám phá nghiên cứu Computer Vision',exact=True)).to_be_visible()
    ready(page)
    for label,name in [('Bắt đầu','home'),('Xu hướng nghiên cứu','trends'),('Tác giả & kết nối','network'),('Khám phá chủ đề','topic'),('Nhóm nghiên cứu','group'),('Hỏi đáp','chat')]:
        page.get_by_test_id('stSidebar').get_by_role('link',name=label,exact=False).click()
        ready(page)
        page.get_by_test_id('stMain').get_by_role('heading').first.wait_for()
        if name=='trends':expect(page.get_by_role('combobox').first).to_be_visible()
        if name=='network':expect(page.get_by_role('radio',name='Tác giả',exact=True)).to_be_visible()
        if name in ('topic','group'):expect(page.get_by_role('combobox').first).to_be_visible()
        if name=='chat':expect(page.get_by_placeholder('Hỏi bằng tiếng Việt hoặc tiếng Anh')).to_be_visible()
        ready(page)
        page.evaluate('document.fonts.ready')
        page.screenshot(path=str(out/(name+'.png')))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+2'),name
        results.append({'page':name,'clean':True})
        print(name,'clean',flush=True)
        if name=='trends':
            page.get_by_role('combobox').first.click()
            expect(page.get_by_role('listbox')).to_be_visible()
            page.screenshot(path=str(out/'dropdown.png'))
            page.keyboard.press('Escape')
            page.get_by_role('tab',name='Tăng / giảm',exact=True).click()
            ready(page)
            page.screenshot(path=str(out/'changes.png'))
    page.get_by_test_id('stSidebar').get_by_role('link',name='Xu hướng nghiên cứu',exact=False).click()
    ready(page)
    page.set_viewport_size({'width':390,'height':844})
    # Collapse the sidebar using the native control so content remains accessible.
    collapse=page.get_by_test_id('stSidebarCollapseButton').locator('button')
    if collapse.is_visible():collapse.click()
    page.screenshot(path=str(out/'mobile.png'))
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+2'),'mobile overflow'
    results.append({'page':'mobile','clean':True})
    (out/'browser.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    browser.close()
