"""Offline guardrails for supplementary general outpatient cards.

These tests inspect the Streamlit source without importing or launching Streamlit.
Production API integration and end-to-end browser behavior require separate checks.
"""
import ast
from pathlib import Path
import unittest

SOURCE_PATH = Path(__file__).resolve().parents[1] / "navigo_live.py"
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")


class Code00FrontendTests(unittest.TestCase):
    def test_python_syntax_and_existing_interface_remains(self):
        tree = ast.parse(SOURCE)
        names = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        self.assertTrue({
            "render_result_cards", "render_live_recommendations",
            "is_general_outpatient_option", "group_facilities_on_page",
            "validate_recommendation_response"
        }.issubset(names))
        for required in (
            "General outpatient consultation available",
            "提供一般門診診療服務",
            "Nearest-first results",
            "依距離由近到遠排列",
            "Get Directions", "Google Maps", "Show on Map",
            "Choose district/area", "No location",
            "expected_district=origin.get('district')",
            "api_call('/api/recommendations/query', payload)",
        ):
            with self.subTest(required=required):
                self.assertIn(required, SOURCE)

    def test_uniform_service_panels_replace_why_this_facility(self):
        card_source = SOURCE.split("def render_result_cards(", 1)[1].split(
            "def render_manual_area_selection(", 1
        )[0]
        self.assertNotIn("Why this facility?", card_source)
        self.assertNotIn("st.expander(", card_source)
        self.assertNotIn("Entrance: not verified", card_source)
        self.assertIn("NHIA / DIRECTORY-LISTED DEPARTMENTS", card_source)
        self.assertIn("MAIN ADVERTISED CARE FOCUS", card_source)
        self.assertIn("GENERAL OUTPATIENT SERVICE", card_source)
        self.assertIn("General outpatient consultation available", card_source)
        self.assertIn("verified_provider_care(fac, zh)", card_source)
        self.assertIn("specialties['listed']", card_source)
        self.assertIn("facility-care-focus", card_source)
        self.assertIn("st.markdown(care_panel_html, unsafe_allow_html=True)", card_source)
        self.assertIn("care_panel_html = (", card_source)
        panel_section = card_source.split("services_html = (", 1)[1].split(
            "if manual_override and not care", 1
        )[0]
        self.assertNotIn("st.markdown(f'''<div class", panel_section)
        self.assertIn("Get Directions", card_source)
        self.assertIn("Google Maps", card_source)

    def test_location_radio_starts_unselected_without_requesting_gps(self):
        """A fresh session must require the user to opt into GPS or an area."""
        import ast
        tree = ast.parse(SOURCE)
        render = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef)
                      and node.name == "render_live_recommendations")
        calls = [node for node in ast.walk(render) if isinstance(node, ast.Call)]
        defaults = [node for node in calls
                    if isinstance(node.func, ast.Name)
                    and node.func.id == "saved_widget"
                    and len(node.args) >= 3
                    and isinstance(node.args[1], ast.Constant)
                    and node.args[1].value == "live_location_mode"]
        self.assertEqual(len(defaults), 1)
        self.assertIsNone(defaults[0].args[2].value)
        location_radio = [node for node in calls
                          if isinstance(node.func, ast.Attribute)
                          and node.func.attr == "radio"
                          and any(kw.arg == "key" and isinstance(kw.value, ast.Constant)
                                  and kw.value.value == "live_location_mode"
                                  for kw in node.keywords)]
        self.assertEqual(len(location_radio), 1)
        self.assertTrue(any(kw.arg == "index" and isinstance(kw.value, ast.Constant)
                            and kw.value.value is None for kw in location_radio[0].keywords))
        # browser_gps is invoked only under explicit mode == 'gps'.
        source_section = SOURCE.split("            if mode == 'gps':", 1)[1].split(
            "            elif mode == 'area':", 1
        )[0]
        self.assertIn("gps = browser_gps(zh)", source_section)
        self.assertIn("elif mode == 'off':", SOURCE)
        self.assertIn("No location choice is selected by default.", SOURCE)

    def test_next_previous_scroll_to_results_only_after_success(self):
        """Page changes should reset the view, ordinary reruns must not."""
        live_code = SOURCE.split("def render_live_recommendations(", 1)[1]
        self.assertIn("navigo-results-page-top", live_code)
        self.assertIn("scrollIntoView(", live_code)
        self.assertIn("unsafe_allow_javascript=True", live_code)
        self.assertIn("st.session_state.pop('live_scroll_after_pagination', False)", live_code)
        self.assertIn("if st.session_state.get('live_response', {}).get('page') == requested_page:", live_code)
        self.assertEqual(live_code.count("st.session_state['live_scroll_after_pagination'] = True"), 2)
        self.assertIn("fetch_page(requested_page)", live_code)
        self.assertIn("key='live_next'", live_code)
        self.assertIn("key='live_prev'", live_code)
        # The same browser-side anchor is used for both forward and backward.
        self.assertEqual(live_code.count("navigo-results-page-top"), 2)

    def test_sticky_results_map_is_desktop_only(self):
        """Map stays beside clinic cards without obscuring narrow screens."""
        card_source = SOURCE.split("def render_result_cards(", 1)[1].split(
            "def render_manual_area_selection(", 1
        )[0]
        self.assertIn("area_map.container(key='live_sticky_map')", card_source)
        self.assertIn('div[data-testid="stColumn"]:has(.st-key-live_sticky_map)', card_source)
        self.assertIn("position: sticky !important", card_source)
        self.assertIn("align-self: flex-start !important", card_source)
        self.assertIn("top: 8.5rem !important", card_source)
        self.assertIn("@media (min-width: 900px)", card_source)
        self.assertIn("@media (max-width: 899px)", card_source)
        self.assertIn("position: static !important", card_source)
        self.assertEqual(card_source.count("height=420"), 2)
        self.assertIn("with cards:", card_source)
        self.assertIn("live_map_focus", card_source)

    def test_backend_order_preserved_even_when_code00_is_closer(self):
        tree = ast.parse(SOURCE)
        selected = [
            node for node in tree.body if isinstance(node, ast.FunctionDef)
            and node.name in ("is_general_outpatient_option", "group_facilities_on_page")
        ]
        self.assertEqual(len(selected), 2)
        namespace = {}
        exec(compile(ast.Module(body=selected, type_ignores=[]),
                     str(SOURCE_PATH), "exec"), namespace)
        general = {
            "facility_id": "3502010365",
            "result_group": "GENERAL_OUTPATIENT_OPTIONS",
            "recommendation_evidence_level":
                "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED",
            "general_outpatient_symptom_ids": ["sore_throat"],
        }
        department = {
            "facility_id": "3502010999",
            "result_group": "DEPARTMENT_MATCHES",
            "recommendation_evidence_level":
                "NHIA_DIRECTORY_DEPARTMENT_MATCH_NOT_PROVIDER_VERIFIED",
            "general_outpatient_symptom_ids": [],
        }
        self.assertTrue(namespace["is_general_outpatient_option"](general))
        self.assertFalse(namespace["is_general_outpatient_option"](department))
        self.assertFalse(namespace["is_general_outpatient_option"]({
            **general, "recommendation_evidence_level": "UNVERIFIED"
        }))
        self.assertFalse(namespace["is_general_outpatient_option"]({
            **general, "general_outpatient_symptom_ids": []
        }))
        self.assertEqual(
            [x["facility_id"] for x in
             namespace["group_facilities_on_page"]([general, department])],
            ["3502010365", "3502010999"],
        )
        # Regression: a nearer Code-00 clinic must not be pushed below
        # farther specialty providers. API is already distance sorted.
        near_specialty = {**department, "distance_km": 0.05, "facility_id": "sun"}
        near_general = {**general, "distance_km": 0.41, "facility_id": "xingmei"}
        farther_specialty = {**department, "distance_km": 1.17, "facility_id": "nantian"}
        ranked_api_page = [near_specialty, near_general, farther_specialty]
        self.assertEqual(
            [row["facility_id"] for row in
             namespace["group_facilities_on_page"](ranked_api_page)],
            ["sun", "xingmei", "nantian"],
        )
        self.assertEqual(
            [row["distance_km"] for row in
             namespace["group_facilities_on_page"](ranked_api_page)],
            [0.05, 0.41, 1.17],
        )

    def test_only_backend_can_activate_extra_option(self):
        self.assertIn("item.get('result_group') == 'GENERAL_OUTPATIENT_OPTIONS'", SOURCE)
        self.assertIn("raise APIContractError('Invalid general outpatient result evidence')", SOURCE)
        self.assertIn("GENERAL OUTPATIENT SERVICE", SOURCE)
        self.assertIn("positions = {str(f['facility_id']): facility_coordinates(f) for f in items}", SOURCE)
        self.assertIn("with area_map.container(key='live_sticky_map'):", SOURCE)


if __name__ == "__main__":
    unittest.main()
