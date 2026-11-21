"""Exercise the real Streamlit API-response validator with backend-shaped payloads.

These are *offline* schema/guardrail tests, not a claim of a live Render request
or browser-level Streamlit verification.
"""
import ast
from pathlib import Path
import unittest

SOURCE_PATH = Path(__file__).resolve().parents[1] / "navigo_live.py"
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)

SELECTED = {
    "APIContractError", "validate_recommendation_response",
    "is_general_outpatient_option", "group_facilities_on_page",
}
NODES = [n for n in TREE.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))
         and n.name in SELECTED]
RUNTIME = {}
exec(compile(ast.Module(body=NODES, type_ignores=[]), str(SOURCE_PATH), "exec"), RUNTIME)


def response(zh=False):
    symptom = "sore_throat"
    return {
        "selected_symptom_ids": [symptom],
        "facility_type": "clinic",
        "district_filter_enabled": True,
        "selected_district_zh": "鹽埕區",
        "page": 1,
        "page_size": 10,
        "total": 1,
        "total_pages": 1,
        "matched_departments": [
            {"department_code": "09", "name_en": "ENT", "name_zh": "耳鼻喉科"}
        ],
        "items": [{
            "facility_id": "3502010365",
            "facility_type": "clinic",
            "district_zh": "鹽埕區",
            "name_zh": "永明診所",
            "result_group": "GENERAL_OUTPATIENT_OPTIONS",
            "recommendation_evidence_level":
                "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED",
            "matched_symptom_ids": [symptom],
            "general_outpatient_symptom_ids": [symptom],
            "provider_matched_symptom_ids": [],
            "matched_department_codes": [],
            "general_outpatient_display_label": (
                "提供一般門診診療服務" if zh else
                "General outpatient consultation available"
            ),
            "all_listed_specialties": [
                {"department_code": "00", "name_en": "General/Unspecified",
                 "name_zh": "不分科"}
            ],
            "nhia_registered_specialties": [
                {"department_code": "00", "name_en": "General/Unspecified",
                 "name_zh": "不分科"}
            ],
            "maps_url": "https://www.google.com/maps/search/?api=1&query=test"
        }],
    }


class APIPresentationContractTests(unittest.TestCase):
    def validate(self, obj):
        return RUNTIME["validate_recommendation_response"](
            obj, "clinic", 1, 10, expected_district="鹽埕區")

    def test_bilingual_result_passes_real_frontend_validator(self):
        for zh in (False, True):
            with self.subTest(zh=zh):
                item = self.validate(response(zh))["items"][0]
                self.assertTrue(RUNTIME["is_general_outpatient_option"](item))
                self.assertEqual(item["nhia_registered_specialties"][0]["department_code"], "00")
                self.assertIn("http", item["maps_url"])

    def test_mixed_symptom_candidate_does_not_claim_skin(self):
        data = response()
        data["selected_symptom_ids"] = ["sore_throat", "skin_rash"]
        data["items"][0]["matched_symptom_ids"] = ["sore_throat"]
        data["items"][0]["general_outpatient_symptom_ids"] = ["sore_throat"]
        item = self.validate(data)["items"][0]
        self.assertEqual(item["matched_symptom_ids"], ["sore_throat"])
        self.assertTrue(RUNTIME["is_general_outpatient_option"](item))

    def test_reject_missing_general_outpatient_evidence(self):
        data = response()
        data["items"][0]["general_outpatient_symptom_ids"] = []
        with self.assertRaises(RUNTIME["APIContractError"]):
            self.validate(data)

    def test_district_and_facility_type_remain_strict(self):
        data = response()
        data["items"][0]["district_zh"] = "楠梓區"
        with self.assertRaises(RUNTIME["APIContractError"]):
            self.validate(data)
        data = response()
        data["items"][0]["facility_type"] = "hospital"
        with self.assertRaises(RUNTIME["APIContractError"]):
            self.validate(data)

    def test_preserve_api_nearest_first_ranking_without_regrouping(self):
        data = response()
        special = {
            **data["items"][0],
            "facility_id": "3502010111",
            "result_group": "DEPARTMENT_MATCHES",
            "recommendation_evidence_level":
                "NHIA_DIRECTORY_DEPARTMENT_MATCH_NOT_PROVIDER_VERIFIED",
            "general_outpatient_symptom_ids": [],
            "matched_department_codes": ["09"],
        }
        cards = RUNTIME["group_facilities_on_page"]([data["items"][0], special])
        self.assertEqual([x["facility_id"] for x in cards],
                         ["3502010365", "3502010111"])


if __name__ == "__main__":
    unittest.main()
