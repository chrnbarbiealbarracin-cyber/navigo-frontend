"""Regression guards for all 14 current NHIA IDs absent from Oct snapshot."""
import unittest
from navigo_nhia_new_clinics import NHIA_NEW_CLINICS
from navigo_extra_clinics import EXTRA_CLINICS
from navigo_other_current_clinics import OTHER_CLINICS, browse_other_active_clinics, maps_link

class NewFacilityCoverageTests(unittest.TestCase):
    def test_exact_fourteen_ids_and_no_duplicates(self):
        ids=[x["facility_id"] for x in NHIA_NEW_CLINICS]
        ids += [x["facility_id"] for x in EXTRA_CLINICS]
        ids += [x["id"] for x in OTHER_CLINICS]
        self.assertEqual(len(ids),14)
        self.assertEqual(len(set(ids)),14)
        for fid in ids:
            self.assertEqual(len(fid),10)
            self.assertTrue(fid.isdigit())
        self.assertIn("3807010816",ids)
        self.assertNotIn("3807330251",ids)  # ended historical ID
    def test_browse_only_filters_are_not_symptom_matching(self):
        q={"facility_type":"all","selected_district_zh":"三民區",
           "selected_symptom_ids":["toothache"],"total":99}
        self.assertEqual({r["id"] for r in browse_other_active_clinics(q)},
                         set())  # Chinese medicine intentionally excluded
        q["facility_type"]="hospital"
        self.assertEqual(browse_other_active_clinics(q),[])
        for r in OTHER_CLINICS:
            self.assertNotIn("symptom_ids",r)
            self.assertTrue(maps_link(r).startswith("https://www.google.com/maps/search/?"))
    def test_pagination_buttons_align_under_clinic_cards(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / "navigo_live.py").read_text(encoding="utf-8")
        self.assertIn("pagination_cards, _pagination_map_space = st.columns([1.15, 1.25], gap='medium')", source)
        self.assertIn("with pagination_cards:", source)
        self.assertIn("key='live_prev', use_container_width=True", source)
        self.assertIn("key='live_next', use_container_width=True", source)
        self.assertNotIn("        before, after = st.columns(2)\\n", source)
        self.assertIn("st.session_state['live_scroll_after_pagination'] = True", source)

    def test_legacy_rules_and_original_counts_unchanged(self):
        from pathlib import Path
        source=(Path(__file__).resolve().parents[1]/"navigo_live.py").read_text(encoding="utf-8")
        self.assertIn("render_result_cards(st, tr, zh, result)",source)
        self.assertNotIn("\n        render_nhia_new_clinic_options(st, tr, zh, result)",source)
        self.assertNotIn("\n        render_extra_clinic_options(st, tr, zh, result)",source)
        self.assertNotIn("\n        render_other_current_clinics(st, tr, zh, result)",source)
        self.assertNotIn("Directory based on 2,947 original NHIA department-linked",source)

if __name__=="__main__": unittest.main()
