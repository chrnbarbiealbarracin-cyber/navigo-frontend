"""Actual staged Streamlit UI smoke: no production writes, no GPS, no personal data."""
import json
import os
import re
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = os.environ.get("NAVIGO_BROWSER_URL", "https://navigo-trial.streamlit.app/")
OUT = Path("staging-browser-evidence")
OUT.mkdir(exist_ok=True)
RESULTS = []

def report(name, passed, detail):
    RESULTS.append({"check":name,"passed":bool(passed),"detail":str(detail)[:500]})
    print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}",flush=True)

def app_frame(page):
    # Community Cloud may suspend idle apps. Wake the app before checking
    # the actual Streamlit interface, rather than treating the Zzzz page as a
    # broken deployment. This changes no app data or settings.
    wake_attempted = False
    for n in range(90):
        if not wake_attempted:
            wake = page.get_by_role("button", name=re.compile(r"get this app back up", re.I))
            if wake.count():
                wake.first.click(timeout=30000)
                wake_attempted = True
                print("WOKE SLEEPING STREAMLIT APP", URL, flush=True)
                time.sleep(3)
        for frame in page.frames:
            try:
                txt = frame.locator("body").inner_text(timeout=1500)
                if "Find the right care." in txt and "How do you feel?" in txt:
                    print("STREAMLIT APP FRAME", frame.url, flush=True)
                    return frame
            except Exception:
                pass
        if n % 8 == 0:
            print("Waiting for app frames", [(f.url[:140]) for f in page.frames], flush=True)
        time.sleep(2)
    raise RuntimeError("Production Streamlit content not loaded after wake attempt: " +
                       str([f.url for f in page.frames])[:500])

def visit(browser,kind,viewport,mobile=False):
    print(f"RECHECK {kind}: testing staging app accessibility after sharing update", flush=True)
    context=browser.new_context(viewport=viewport,is_mobile=mobile,has_touch=mobile,locale="en-US")
    page=context.new_page()
    app=None
    try:
        resp=page.goto(URL,wait_until="domcontentloaded",timeout=90000)
        app=app_frame(page)
        txt=app.locator("body").inner_text(timeout=16000)
        report(kind+"-homepage",("Find the right care." in txt and "Symptom timeline" in txt and app.locator('[data-testid="stException"]').count()==0),f"HTTP {resp.status if resp else 'none'}, text length={len(txt)}")
        page.screenshot(path=str(OUT/(kind+"-homepage.png")),full_page=True,timeout=30000)

        try:
            search=app.get_by_placeholder(re.compile(r"Try cough",re.I))
            search.first.fill("fever",timeout=20000)
            search.first.press("Enter",timeout=20000)
            fever=app.get_by_role("button",name=re.compile(r"^Fever$",re.I))
            fever.first.wait_for(state="visible",timeout=20000)
            fever.first.click(timeout=20000)
            report(kind+"-select-fever",True,"Fever picked in symptom selector")
        except Exception as exc:
            report(kind+"-select-fever",False,repr(exc))
            raise

        nav=app.get_by_role("button",name=re.compile(r"Find Healthcare",re.I))
        if nav.count()==0:nav=app.get_by_text("Find Healthcare",exact=True)
        nav.last.click(timeout=25000)
        app.wait_for_function("() => document.body && document.body.innerText.includes('Healthcare matching how you feel')",timeout=65000)
        time.sleep(6)
        txt=app.locator("body").inner_text(timeout=20000)
        report(kind+"-healthcare-view",
               "Type of healthcare facility" in txt and "Find nearby care" in txt,
               f"Healthcare opened. visible text={txt[-1100:]!r}")
        page.screenshot(path=str(OUT/(kind+"-healthcare-initial.png")),full_page=True,timeout=30000)

        try:
            # Location is opt-in. All three radio controls must begin unchecked.
            options = ("My location", "Choose district/area", "No location")
            radios = [app.get_by_role("radio", name=label, exact=True) for label in options]
            states = {label: control.first.is_checked() if control.count() else None
                      for label, control in zip(options, radios)}
            fresh_default = all(value is False for value in states.values())
            no_gps_banner = "Approximate location enabled for distance ranking." not in txt
            report(kind+"-location-opt-in-default", fresh_default and no_gps_banner,
                   f"Fresh session radio state={states}; no auto-location banner={no_gps_banner}")
        except Exception as exc:
            report(kind+"-location-opt-in-default", False, repr(exc))

        try:
            # The list has many pages for Fever in All facilities. Scroll to
            # the bottom Next control, then ensure page 2 scrolls back near the
            # heading / first clinic, not the pagination control at the bottom.
            next_button=app.get_by_role("button",name="Next",exact=True)
            next_button.last.scroll_into_view_if_needed(timeout=25000)
            next_button.last.click(timeout=25000)
            app.wait_for_function(
                "() => document.body && /Page 2 of [0-9]+/.test(document.body.innerText)",
                timeout=55000,
            )
            time.sleep(1.5)
            details=app.evaluate("""() => {
                const anchor=document.getElementById('navigo-results-page-top')
                    || document.querySelector('.st-key-live_result_cards');
                const marker=document.getElementById('navigo-pagination-scroll-trigger');
                return {
                    position: anchor ? Math.round(anchor.getBoundingClientRect().top) : null,
                    scroll_trigger: marker ? {...marker.dataset} : null,
                    scroll_root: document.querySelector('[data-testid="stMain"]')?.scrollTop,
                    scroll_doc: document.scrollingElement?.scrollTop
                };
            }""")
            position=details["position"]
            visible=isinstance(position,(int,float)) and 0<=position<=350
            report(kind+"-next-scroll-to-results",visible,
                   f"Page 2 scroll state={details}; expected 0-350px")
            page.screenshot(path=str(OUT/(kind+"-pagination-next.png")),
                            full_page=True,timeout=25000)
            prev_button=app.get_by_role("button",name="Previous",exact=True)
            prev_button.last.click(timeout=25000)
            app.wait_for_function(
                "() => document.body && /Page 1 of [0-9]+/.test(document.body.innerText)",
                timeout=55000,
            )
            time.sleep(1.5)
            details=app.evaluate("""() => {
                const anchor=document.getElementById('navigo-results-page-top')
                    || document.querySelector('.st-key-live_result_cards');
                const marker=document.getElementById('navigo-pagination-scroll-trigger');
                return {
                    position: anchor ? Math.round(anchor.getBoundingClientRect().top) : null,
                    scroll_trigger: marker ? {...marker.dataset} : null,
                    scroll_root: document.querySelector('[data-testid="stMain"]')?.scrollTop,
                    scroll_doc: document.scrollingElement?.scrollTop
                };
            }""")
            position=details["position"]
            visible=isinstance(position,(int,float)) and 0<=position<=350
            report(kind+"-previous-scroll-to-results",visible,
                   f"Page 1 scroll state={details}; expected 0-350px")
        except Exception as exc:
            report(kind+"-pagination-scroll",False,repr(exc))
            try:
                page.screenshot(path=str(OUT/(kind+"-pagination-error.png")),
                                full_page=True,timeout=5000)
            except Exception:pass

        try:
            area=app.get_by_text("Choose district/area",exact=True)
            area.first.click(timeout=20000)
            time.sleep(3)
            district_select=app.get_by_role("combobox",name=re.compile("Select a Kaohsiung district",re.I))
            if district_select.count()==0:
                district_select=app.get_by_text("Select a Kaohsiung district")
            select= district_select.first
            select.click(timeout=20000)
            time.sleep(1)
            print("DROPDOWN DIAGNOSTIC",kind,
                  "options=",app.get_by_role("option").all_text_contents()[:12],
                  "inputTag=",select.evaluate("(el)=>el.tagName"),
                  "readonly=",select.get_attribute("readonly"),flush=True)
            # Streamlit renders long selectbox option lists virtually. Typing into
            # the combobox filters the list; waiting for an offscreen option
            # directly can time out even though the dropdown works for users.
            try:
                select.fill("Yancheng",timeout=10000)
            except Exception:
                select.press("Y",timeout=10000)
                select.press("a",timeout=10000)
                select.press("n",timeout=10000)
            time.sleep(1)
            choice=app.get_by_text("Yancheng District",exact=True)
            if choice.count()==0: choice=app.get_by_role("option",name=re.compile("Yancheng",re.I))
            if choice.count()>0:
                choice.last.click(timeout=12000)
            else:
                select.press("Enter",timeout=12000)
            time.sleep(9)
            try:
                txt=app.locator("body").inner_text(timeout=20000)
            except Exception:
                # Streamlit reruns may replace the embedded iframe after a
                # selector change. Recover the active frame before assertions.
                app=app_frame(page)
                txt=app.locator("body").inner_text(timeout=20000)
            report(kind+"-yancheng-filter","Yancheng District" in txt and app.locator('[data-testid="stException"]').count()==0,
                   f"Yancheng chosen; page_text_tail={txt[-900:]!r}")
            page.screenshot(path=str(OUT/(kind+"-yancheng-results.png")),full_page=True,timeout=30000)
            label_en="General outpatient consultation available"
            label_zh="提供一般門診診療服務"
            expected_rank_caption="Nearest-first results"
            matches={k:k in txt for k in (
                label_en,label_zh,expected_rank_caption,"Get Directions","Google Maps"
            )}
            report(kind+"-code00-visible",
                   matches[label_en] and matches[expected_rank_caption]
                   and matches["Get Directions"] and matches["Google Maps"],
                   f"Markers={matches}; labels in rendered page body")
            report(kind+"-uniform-care-layout",
                   "GENERAL OUTPATIENT SERVICE" in txt
                   and "Why this facility?" not in txt
                   and "Entrance: not verified" not in txt,
                   "General outpatient service is shown directly in the uniform card panel; no Why this facility expander")
            report(kind+"-no-literal-html", "</div>" not in txt,
                   "Care cards have no raw </div> string in visible text")
            # Distances may be missing for some facilities. Compare only those
            # with actual distance values; backend puts unrankeable facilities last.
            known=[float(x) for x in re.findall(r"Approx\. ([0-9]+(?:\.[0-9]+)?) km",txt)]
            sorted_correct=all(known[i]<=known[i+1] for i in range(len(known)-1))
            report(kind+"-distance-order",sorted_correct and len(known)>=2,
                   f"Visible distance sequence (km): {known[:12]}")
        except Exception as exc:
            report(kind+"-district-code00",False,repr(exc))
            try:page.screenshot(path=str(OUT/(kind+"-district-error.png")),full_page=True,timeout=20000)
            except Exception:pass
    except Exception as exc:
        report(kind+"-browser-exception",False,repr(exc))
        try:page.screenshot(path=str(OUT/(kind+"-error.png")),full_page=True,timeout=15000)
        except Exception:pass
    finally:
        context.close()

def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
        try:
            visit(browser,"desktop",{"width":1366,"height":850})
            visit(browser,"mobile",{"width":390,"height":844},True)
        finally:browser.close()
    (OUT/"report.json").write_text(json.dumps(RESULTS,indent=2,ensure_ascii=False),encoding="utf-8")
    fails=[r["check"] for r in RESULTS if not r["passed"]]
    print(f"STAGING BROWSER SUMMARY: {len(RESULTS)-len(fails)}/{len(RESULTS)}; failed={fails}",flush=True)
    if fails:raise SystemExit(1)

if __name__=="__main__":main()
