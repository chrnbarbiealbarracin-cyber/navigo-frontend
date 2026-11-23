"""Regression guards for evidence-backed public clinic discovery."""
import unittest
from navigo_public_operating_clinics import (
    PUBLIC_OPERATING_CLINICS, browse_public_operating_clinics, clinic_maps_url
)
from navigo_nhia_new_clinics import NHIA_NEW_CLINICS
from navigo_extra_clinics import EXTRA_CLINICS
from navigo_other_current_clinics import OTHER_CLINICS


class PublicOperatingClinicsTests(unittest.TestCase):
    def test_public_source_groups_have_unique_ids(self):
        added = [c["facility_id"] for c in PUBLIC_OPERATING_CLINICS]
        current = [c["facility_id"] for c in NHIA_NEW_CLINICS]
        current += [c["facility_id"] for c in EXTRA_CLINICS]
        current += [c["id"] for c in OTHER_CLINICS]
        self.assertEqual(len(added), 3)
        self.assertEqual(len(set(added)), 3)
        self.assertFalse(set(added).intersection(current))
        self.assertNotIn("3507301763", added)  # permanently closed on Maps screenshot
        for c in PUBLIC_OPERATING_CLINICS:
            self.assertRegex(c["facility_id"], r"^\d{10}$")
            self.assertTrue(c["evidence_url"].startswith("https://"))
            self.assertTrue(clinic_maps_url(c).startswith("https://"))
            self.assertNotIn("symptoms", c)
            self.assertNotIn("department_code", c)

    def test_district_filter_is_strict_and_not_symptom_matched(self):
        q = {"facility_type": "clinic", "selected_district_zh": "三民區",
             "selected_symptom_ids": ["toothache"]}
        self.assertEqual([x["facility_id"] for x in
                          browse_public_operating_clinics(q)], ["3507321881"])
        q["facility_type"] = "hospital"
        self.assertEqual(browse_public_operating_clinics(q), [])
        q["facility_type"] = "all"
        q["selected_district_zh"] = "楠梓區"
        self.assertEqual(browse_public_operating_clinics(q), [])
        q["selected_district_zh"] = None
        self.assertEqual(len(browse_public_operating_clinics(q)), 3)

    def test_frontend_uses_one_ranked_card_renderer(self):
        from pathlib import Path
        live = (Path(__file__).resolve().parents[1] / "navigo_live.py").read_text(encoding="utf-8")
        self.assertIn("render_result_cards(st, tr, zh, result)", live)
        self.assertNotIn("\\n        render_public_operating_clinics(st, tr, zh, result)", live)
        self.assertNotIn("\\n        render_other_current_clinics(st, tr, zh, result)", live)
        self.assertIn("supplemental_listed_care_en", live)


if __name__ == "__main__":
    unittest.main()
