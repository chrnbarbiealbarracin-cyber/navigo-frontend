"""Browser QA for a sticky desktop results map and normal mobile map flow.

Checks the public *staging* app. Does not deploy code or write user data.
"""
import json
import re
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = "https://navigo-trial.streamlit.app/"
OUT = Path("sticky-map-evidence")
OUT.mkdir(exist_ok=True)
RESULTS = []

def mark(name, condition, detail):
    RESULTS.append({"name": name, "passed": bool(condition), "detail": detail})
    print(("PASS" if condition else "FAIL") + " " + name + ": " + str(detail), flush=True)

def get_app(page):
    for _ in range(45):
        for frame in page.frames:
            try:
                text = frame.locator("body").inner_text(timeout=1300)
                if "Find the right care." in text and "How do you feel?" in text:
                    return frame
            except Exception: pass
        time.sleep(1.5)
    raise RuntimeError(f"No public Streamlit staging app frame: {[f.url for f in page.frames]}")

def inspect_layout(frame):
    return frame.evaluate("""() => {
       const col = document.querySelector('[data-testid="stColumn"]:has(.st-key-live_sticky_map)');
       const map = document.querySelector('.st-key-live_sticky_map');
       const root = document.querySelector('[data-testid="stMain"]');
       const rect = col?.getBoundingClientRect();
       return {found: !!col, mapFound: !!map, position: col ? getComputedStyle(col).position : null,
               topCss: col ? getComputedStyle(col).top : null,
               top: rect ? rect.top : null, bottom: rect ? rect.bottom : null,
               scrollTop: root?.scrollTop, maxScroll: root ? root.scrollHeight-root.clientHeight : null,
               innerWidth: innerWidth};
    }""")

def check(browser, label, viewport, mobile):
    context=browser.new_context(viewport=viewport,is_mobile=mobile,has_touch=mobile)
    page=context.new_page()
    try:
        page.goto(URL,wait_until="domcontentloaded",timeout=110000)
        app=get_app(page)
        search=app.get_by_placeholder(re.compile(r"Try cough", re.I)).first
        search.fill("fever",timeout=24000)
        search.press("Enter")
        fever=app.get_by_role("button",name=re.compile(r"^Fever$",re.I)).first
        fever.wait_for(state="visible",timeout=30000)
        fever.click()
        nav=app.get_by_role("button",name=re.compile("Find Healthcare",re.I))
        if not nav.count():nav=app.get_by_text("Find Healthcare",exact=True)
        nav.last.click(timeout=26000)
        app.wait_for_function(
            "() => document.body && document.body.innerText.includes('Healthcare matching how you feel')",
            timeout=65000)
        time.sleep(5)
        before=inspect_layout(app)
        mark(label+"-map-rendered",before["found"] and before["mapFound"],before)
        if not before["found"]:return
        expected="static" if mobile else "sticky"
        mark(label+"-css-position",before["position"]==expected,
             f"expected={expected}, observed={before['position']}, top={before['topCss']}")
        if not mobile:
            positions=[]
            for target in (1900,2700):
                app.evaluate("(v) => {document.querySelector('[data-testid=\"stMain\"]').scrollTop=v;}",target)
                time.sleep(1.0)
                positions.append(inspect_layout(app))
            page.screenshot(path=str(OUT/(label+"-sticky.png")),full_page=False,timeout=25000)
            tops=[v["top"] for v in positions]
            stable=(None not in tops and abs(tops[1]-tops[0])<=20)
            mark(label+"-map-stays-visible-while-scrolling",stable,
                 f"map top at scroll 1900/2700: {tops}; scroll roots: {[v['scrollTop'] for v in positions]}")
        else:
            page.screenshot(path=str(OUT/(label+"-normal-flow.png")),full_page=False,timeout=25000)
    except Exception as exc:
        mark(label+"-browser",False,repr(exc))
        try:page.screenshot(path=str(OUT/(label+"-failure.png")),full_page=True,timeout=15000)
        except Exception:pass
    finally:
        context.close()

if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True,args=["--no-sandbox"])
        try:
            check(browser,"desktop",{"width":1366,"height":850},False)
            check(browser,"mobile",{"width":390,"height":844},True)
        finally:browser.close()
    (OUT/"results.json").write_text(json.dumps(RESULTS,indent=2,ensure_ascii=False),encoding="utf-8")
    fail=[x["name"] for x in RESULTS if not x["passed"]]
    print(f"STICKY MAP SUMMARY: {len(RESULTS)-len(fail)}/{len(RESULTS)} pass; failed={fail}",flush=True)
    if fail:raise SystemExit(1)
