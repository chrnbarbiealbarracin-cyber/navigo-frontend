"""Four NHIA-certified current facility additions, kept separate from original ranking."""
import unittest
from navigo_nhia_new_clinics import NHIA_NEW_CLINICS, filter_nhia_new_clinics, maps_link

def query(symptom, district=None, facility_type="clinic"):
    return {"selected_symptom_ids":[symptom],"selected_district_zh":district,
            "facility_type":facility_type,"total":71,"page":1}

class NHIANewClinicTests(unittest.TestCase):
    def test_exact_four_verified_nhia_codes(self):
        self.assertEqual({r["facility_id"] for r in NHIA_NEW_CLINICS},
                         {"3507050145","3707310257","3507100042","3707300564"})
        for r in NHIA_NEW_CLINICS:
            self.assertTrue(r["facility_id"].isdigit())
            self.assertEqual(len(r["facility_id"]),10)
            self.assertIn(r["department_code"],{"01","10","40"})
            self.assertTrue(maps_link(r).startswith("https://www.google.com/maps/search/"))
            self.assertNotIn("current_open",r)

    def test_correct_symptom_department_and_district_matches(self):
        cases=[("fever","林園區","3507050145"),
               ("toothache","楠梓區","3707310257"),
               ("eye_redness","鳥松區","3507100042"),
               ("toothache","左營區","3707300564")]
        for symptom, district, fid in cases:
            with self.subTest(fid=fid):
                self.assertEqual([r["facility_id"] for r in
                    filter_nhia_new_clinics(query(symptom,district))],[fid])

    def test_strict_district_and_type_and_no_match(self):
        self.assertEqual(filter_nhia_new_clinics(query("fever","楠梓區")),[])
        self.assertEqual(filter_nhia_new_clinics(query("fever","林園區","hospital")),[])
        self.assertEqual(filter_nhia_new_clinics(query("skin_rash")),[])

    def test_no_api_ranked_count_changed(self):
        request=query("fever")
        before=request.copy()
        self.assertTrue(filter_nhia_new_clinics(request))
        self.assertEqual(before,request)

if __name__=="__main__":
    unittest.main()
