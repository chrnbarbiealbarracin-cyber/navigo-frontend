"""Read-only smoke tests against the Render PR #3 staging API."""
import json
import os
import time
import urllib.error
import urllib.request

BASE = os.environ.get("NAVIGO_SMOKE_BASE", "https://navigo-backend-pr-3.onrender.com").rstrip("/")


def call(path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE+path, data=body, headers={
        "Accept": "application/json", "Content-Type": "application/json",
        "User-Agent": "Navigo-ReadOnly-Staging-QA/1.0"
    }, method="POST" if body is not None else "GET")
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                return resp.status, json.load(resp)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            last = exc
            time.sleep(3)
    raise AssertionError(f"{path}: staging request failed: {last}")


def search(symptoms, district="鹽埕區", lang="en"):
    return call("/api/recommendations/query", {
        "symptom_ids": symptoms, "search": "3502010365",
        "district": district, "facility_type": "clinic",
        "page": 1, "page_size": 10, "lang": lang,
    })


def main():
    status, health = call("/api/health")
    assert status == 200 and health["status"] == "ok", health
    print(f"PASS preview health: facilities={health.get('facility_count')}, "
          f"rules={health.get('symptom_rule_count')}", flush=True)
    assert health["facility_count"] == 2947
    assert health["symptom_rule_count"] == 27

    expected = ["fever", "cough", "headache", "dizziness", "abdominal_pain",
                "nasal_congestion", "sore_throat"]
    for lang, label in [("en", "General outpatient consultation available"),
                        ("zh", "提供一般門診診療服務")]:
        for symptom in expected:
            status, obj = search([symptom], lang=lang)
            assert status == 200, (symptom, status)
            assert obj["district_filter_enabled"] is True
            assert obj["selected_district_zh"] == "鹽埕區"
            assert obj["total"] == 1, (symptom, obj["total"])
            item = obj["items"][0]
            assert item["result_group"] == "GENERAL_OUTPATIENT_OPTIONS", item
            assert item["general_outpatient_display_label"] == label, item
            assert item["general_outpatient_symptom_ids"] == [symptom]
            assert item["matched_symptom_ids"] == [symptom]
            assert [x["department_code"] for x in
                    item["nhia_registered_specialties"]] == ["00"]
            assert item["maps_url"].startswith("https://")
            print(f"PASS preview {lang}/{symptom}: Code00 separate, correct label", flush=True)

    for symptom in ["skin_rash", "acne", "toothache",
                    "pregnancy_consultation", "blurry_vision"]:
        _, obj = search([symptom])
        assert obj["total"] == 0, (symptom, obj.get("total"))
        print(f"PASS preview excluded {symptom}", flush=True)
    _, mixed = search(["sore_throat", "skin_rash"])
    item = mixed["items"][0]
    assert item["general_outpatient_symptom_ids"] == ["sore_throat"], item
    print("PASS preview mixed symptoms: no skin-rash claim", flush=True)
    _, wrong_district = search(["fever"], district="楠梓區")
    assert wrong_district["total"] == 0
    print("PASS preview district filter: no cross-district clinic", flush=True)
    print("STAGING PREVIEW API SMOKE: ALL CHECKS PASSED", flush=True)


if __name__ == "__main__":
    main()
