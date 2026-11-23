"""Regression tests for two verified public clinic listings outside NHIA join."""
import unittest

from navigo_extra_clinics import EXTRA_CLINICS, eligible_extra_clinics, clinic_maps_url


def response(symptom, facility_type="clinic", district=None):
    return {
        "selected_symptom_ids": [symptom],
        "facility_type": facility_type,
        "selected_district_zh": district,
        "total": 62,
    }


class ExtraClinicDiscoveryTests(unittest.TestCase):
    def test_real_named_clinics_have_traceable_identifiers(self):
        self.assertEqual({f["facility_id"] for f in EXTRA_CLINICS},
                         {"3507350668", "3507040069"})
        for clinic in EXTRA_CLINICS:
            self.assertEqual(len(clinic["facility_id"]), 10)
            self.assertTrue(clinic["facility_id"].isdigit())
            self.assertTrue(clinic["evidence_urls"][0].startswith("https://"))
            self.assertIn("https://www.google.com/maps/search/?", clinic_maps_url(clinic))
            self.assertNotIn("department_code", clinic)

    def test_ent_search_in_lingya(self):
        clinics = eligible_extra_clinics(response("ear_pain", district="苓雅區"))
        self.assertEqual([f["facility_id"] for f in clinics], ["3507350668"])

    def test_general_outpatient_search_in_meinong(self):
        clinics = eligible_extra_clinics(response("fever", district="美濃區"))
        self.assertEqual([f["facility_id"] for f in clinics], ["3507040069"])

    def test_strict_district_and_hospital_filters(self):
        self.assertEqual(eligible_extra_clinics(response("ear_pain", district="楠梓區")), [])
        self.assertEqual(eligible_extra_clinics(response("fever", facility_type="hospital")), [])

    def test_unrelated_symptoms_not_categorized(self):
        self.assertEqual(eligible_extra_clinics(response("toothache")), [])
        self.assertEqual(eligible_extra_clinics(response("skin_rash")), [])

    def test_no_modification_to_ranked_api_total(self):
        original = response("fever")
        before = original.copy()
        self.assertTrue(eligible_extra_clinics(original))
        self.assertEqual(before, original)


if __name__ == "__main__":
    unittest.main()
