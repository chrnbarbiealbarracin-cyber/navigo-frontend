"""Read-only smoke tests against the *currently public* Navigo website.

Run in GitHub Actions (networked runner), without modifying production.
This proves connectivity and current-live behavior only. Draft PR features
cannot be verified until a coordinated staging/preview deployment exists.
"""
import json
import os
import re
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout

FRONTEND = "https://chrnbarbiealbarracin-cyber-na-navigo-dashboard-connected-s2pz3b.streamlit.app/"
API = "https://navigo-backend-hd2l.onrender.com"
OUT = Path("live-smoke-evidence")
OUT.mkdir(exist_ok=True)
report = {"frontend": FRONTEND, "backend": API, "checks": [], "limitations": [
    "Checks the existing public deployments, not draft PR #3 or PR #1.",
    "No user data, location, or account details are collected.",
]}


def record(name, passed, detail):
    result = {"name": name, "passed": bool(passed), "detail": str(detail)[:600]}
    report["checks"].append(result)
    print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}", flush=True)
    return result["passed"]


def get_with_retry(url, **kwargs):
    last = None
    for attempt in range(2):
        try:
            return requests.get(url, timeout=105, **kwargs)
        except requests.RequestException as exc:
            last = exc
            print(f"Retry {url} because: {exc}", flush=True)
            if attempt == 0:
                time.sleep(5)
    raise last


def test_api():
    try:
        r = get_with_retry(API + "/api/health")
        body = r.json() if r.ok else r.text[:300]
        record("live-backend-health", r.status_code == 200,
               f"HTTP {r.status_code}, response {str(body)[:160]}")
    except Exception as exc:
        record("live-backend-health", False, repr(exc))

    try:
        r = get_with_retry(API + "/api/symptoms?lang=en")
        data = r.json()
        items = data.get("items", [])
        ids = {x.get("symptom_id") for x in items}
        record("live-symptom-catalog", r.status_code == 200 and len(items) >= 27 and
               {"fever", "sore_throat", "nasal_congestion"} <= ids,
               f"HTTP {r.status_code}; symptoms={len(items)}; three common IDs present={sorted({'fever','sore_throat','nasal_congestion'} & ids)}")
    except Exception as exc:
        record("live-symptom-catalog", False, repr(exc))

    for symptom in ["fever", "sore_throat", "nasal_congestion"]:
        try:
            r = requests.post(API + "/api/recommendations/query", json={
                "symptom_ids": [symptom],
                "district": "楠梓區",
                "facility_type": "clinic",
                "page": 1, "page_size": 10, "lang": "en"
            }, timeout=105)
            data = r.json() if r.ok else {}
            items = data.get("items", [])
            district_ok = (data.get("district_filter_enabled") is True and
                           data.get("selected_district_zh") == "楠梓區" and
                           all(x.get("district_zh") == "楠梓區" for x in items))
            group_count = sum(x.get("result_group") == "GENERAL_OUTPATIENT_OPTIONS" for x in items)
            record("live-POST-" + symptom, r.status_code == 200 and district_ok,
                   f"HTTP {r.status_code}; total={data.get('total')}; page_items={len(items)}; strict_Nanzi={district_ok}; Code00_groups_on_page={group_count}")
        except Exception as exc:
            record("live-POST-" + symptom, False, repr(exc))


def find_streamlit_frame(page):
    """Cloud hosting may place the actual Streamlit interface in an iframe."""
    diagnostic = []
    for attempt in range(24):
        diagnostic = []
        for frame in page.frames:
            try:
                body = frame.locator("body").inner_text(timeout=2500)
            except Exception as exc:
                body = ""
                diagnostic.append(f"{frame.url[:160]}: {type(exc).__name__}")
            else:
                diagnostic.append(f"{frame.url[:180]} => {len(body)} chars: {body[:95]!r}")
                if "Find the right care." in body and "How do you feel?" in body:
                    print(f"LIVE APP FRAME: {frame.url}", flush=True)
                    return frame
        if attempt % 5 == 0:
            print(f"LIVE FRAME PROBE [{attempt}]: " + " | ".join(diagnostic)[:1800],
                  flush=True)
        time.sleep(2)
    raise RuntimeError("No content-bearing Streamlit frame found; frames: " +
                       " | ".join(diagnostic)[:900])


def test_browser(browser, label, viewport, mobile=False):
    context = browser.new_context(viewport=viewport, is_mobile=mobile,
                                  has_touch=mobile, locale="en-US")
    page = context.new_page()
    try:
        response = page.goto(FRONTEND, wait_until="domcontentloaded", timeout=95000)
        app = find_streamlit_frame(page)
        code = response.status if response else 0
        body_text = app.locator("body").inner_text(timeout=20000)
        app_errors = app.locator('[data-testid="stException"]').count()
        record(f"live-{label}-homepage",
               "Find the right care." in body_text and
               "Symptom timeline" in body_text and app_errors == 0,
               f"HTTP {code}; app_frame={app.url[:130]}; body_chars={len(body_text)}; errors={app_errors}")
        page.screenshot(path=str(OUT / (label + "-homepage.png")),
                        full_page=True, timeout=30000)

        try:
            search = app.get_by_placeholder(re.compile(r"Try cough", re.I))
            search.first.fill("fever", timeout=25000)
            search.first.press("Enter", timeout=25000)
            fever = app.get_by_role("button", name=re.compile(r"^Fever$", re.I))
            fever.first.wait_for(state="visible", timeout=25000)
            fever.first.click(timeout=25000)
            app.wait_for_function(
                "() => document.body && /symptom\\(s\\) selected|1 symptom/.test(document.body.innerText)",
                timeout=35000,
            )
            record(f"live-{label}-select-fever", True,
                   "Fever symptom selection updated the live session")
        except Exception as exc:
            record(f"live-{label}-select-fever", False, repr(exc))
            try:
                page.screenshot(path=str(OUT / (label + "-symptom-failure.png")),
                                full_page=True, timeout=5000)
            except Exception:
                pass

        try:
            nav = app.get_by_role("button", name=re.compile(r"Find Healthcare", re.I))
            if nav.count() == 0:
                nav = app.get_by_text("Find Healthcare", exact=True)
            if nav.count() == 0:
                raise ValueError("Find Healthcare button missing in active app frame")
            nav.last.click(timeout=30000)
            app.wait_for_function(
                "() => document.body && document.body.innerText.includes('Healthcare matching how you feel')",
                timeout=65000,
            )
            page.wait_for_timeout(9000)
            active = app.locator("body").inner_text(timeout=20000)
            page.screenshot(path=str(OUT / (label + "-healthcare.png")),
                            full_page=True, timeout=30000)
            labels = [x for x in [
                "Type of healthcare facility", "Find nearby care", "My location",
                "Choose district/area", "No location", "matching facilities",
                "matching clinics", "Healthcare matching how you feel"
            ] if x in active]
            passed = "Healthcare matching how you feel" in active and (
                app.locator('[data-testid="stException"]').count() == 0)
            record(f"live-{label}-healthcare-navigation", passed,
                   f"Opened Find Healthcare; labels={labels}; body_chars={len(active)}")
            # The new official Family Medicine addition should appear after a Fever
            # selection when the LIVE deployment has picked up this GitHub main commit.
            # A failure is a deployment-sync signal, not a medical classification failure.
            # Streamlit places these supplementary cards AFTER page-one regular
            # results. Scroll the inner app frame before calling them absent.
            for _ in range(9):
                if app.get_by_text("興禾診所", exact=False).count():
                    break
                app.evaluate("""() => {
                    const main = document.querySelector('section[data-testid="stMain"]')
                        || document.querySelector('[data-testid="stAppViewContainer"]')
                        || document.scrollingElement;
                    if (main) main.scrollBy(0, 1100);
                }""")
                page.wait_for_timeout(350)
            extra = app.get_by_text("興禾診所", exact=False)
            try:
                extra.first.scroll_into_view_if_needed(timeout=12000)
            except Exception:
                pass
            found_extra = extra.count() > 0
            record(f"live-{label}-new-official-nhia-clinic-visible",
                   found_extra,
                   "Additional NHIA Family Medicine clinic present after scrolling: " +
                   str(found_extra))
        except Exception as exc:
            record(f"live-{label}-healthcare-navigation", False, repr(exc))
            try:
                page.screenshot(path=str(OUT / (label + "-navigation-failure.png")),
                                full_page=True, timeout=5000)
            except Exception:
                pass
    except Exception as exc:
        record(f"live-{label}-browser", False, repr(exc))
        try:
            page.screenshot(path=str(OUT / (label + "-failure.png")),
                            full_page=True, timeout=5000)
        except Exception:
            pass
    finally:
        context.close()



def main():
    test_api()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        try:
            test_browser(browser, "desktop", {"width": 1366, "height": 850})
            test_browser(browser, "mobile", {"width": 390, "height": 844}, mobile=True)
        finally:
            browser.close()
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    failures = [c["name"] for c in report["checks"] if not c["passed"]]
    print(f"SMOKE SUMMARY: {len(report['checks'])-len(failures)}/{len(report['checks'])} passed; failures={failures}", flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
