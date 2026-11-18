"""Server-side API integration for the existing Navigo Streamlit dashboard."""
import json
import os
import math
import re
import unicodedata
from html import escape
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from navigo_location import KAOHSIUNG_AREAS, KAOHSIUNG_DISTRICTS, browser_gps, gps_origin, valid_origin
import streamlit as streamlit_module
from navigo_evidence import match_evidence, readable_distance, entrance_verified, listed_specialties

BASE_URL = os.environ.get('NAVIGO_API_BASE_URL', 'https://navigo-backend-hd2l.onrender.com').rstrip('/')
# Exact equivalent labels only; broad/combined dashboard concerns require confirmation.
DIRECT_IDS = {'FEVER':'fever', 'SORE_THROAT':'sore_throat', 'COUGH':'cough',
              'HEADACHE':'headache', 'TOOTHACHE':'toothache', 'SKIN_RASH':'skin_rash',
              'EYE_REDNESS':'eye_redness', 'BLURRED_VISION':'blurry_vision',
              'BLEEDING_GUMS':'bleeding_gums'}

def api_call(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    request = Request(BASE_URL + path, data=data, headers={'Content-Type':'application/json', 'Accept':'application/json'})
    with urlopen(request, timeout=75) as response:
        return json.load(response)

@streamlit_module.cache_data(ttl=3600, show_spinner=False)
def cached_symptom_catalog():
    """Share the public symptom list across Streamlit sessions for an hour.

    Errors are not cached, so the existing Retry connection button still works.
    """
    response = api_call('/api/symptoms?lang=en')
    return validate_symptom_catalog(response)

class APIContractError(ValueError):
    """The response is readable JSON but cannot safely render this query."""


def validate_symptom_catalog(response):
    items = response.get('items') if isinstance(response, dict) else None
    if not isinstance(items, list) or not items:
        raise APIContractError('Missing symptom catalog')
    ids = set()
    for item in items:
        if not isinstance(item, dict) or any(not isinstance(item.get(key), str) or not item[key].strip()
                                             for key in ('symptom_id', 'symptom_en', 'symptom_zh')):
            raise APIContractError('Incomplete symptom label')
        if item['symptom_id'] in ids:
            raise APIContractError('Duplicate symptom identifier')
        ids.add(item['symptom_id'])
    return items


def validate_recommendation_response(response, facility_type, requested_page, page_size, expected_district=None):
    """Check the rendering contract before saving a response in session state."""
    if not isinstance(response, dict):
        raise APIContractError('Expected recommendation object')
    if response.get('facility_type') != facility_type:
        raise APIContractError('Facility type echo does not match request')
    if expected_district is not None:
        # Older backends silently ignore unknown POST fields. Fail closed rather
        # than display Zuoying/Qiaotou as if it were strictly Nanzi-only.
        if response.get('district_filter_enabled') is not True or response.get('selected_district_zh') != expected_district:
            raise APIContractError('Backend did not enforce the requested district filter')
    for key in ('total', 'page', 'total_pages'):
        if type(response.get(key)) is not int or response[key] < (1 if key == 'page' else 0):
            raise APIContractError('Invalid pagination metadata')
    if response['page'] != requested_page:
        raise APIContractError('Returned page does not match request')
    items = response.get('items')
    departments = response.get('matched_departments')
    if not isinstance(items, list) or not isinstance(departments, list):
        raise APIContractError('Missing results or department list')
    if len(items) > page_size or len(items) > response['total']:
        raise APIContractError('Inconsistent result size')
    if response['total'] == 0 and (items or response['total_pages'] != 0):
        raise APIContractError('Inconsistent empty result metadata')
    if response['total'] > 0 and response['total_pages'] < 1:
        raise APIContractError('Missing result pages')
    ids = set()
    for item in items:
        if not isinstance(item, dict) or not str(item.get('facility_id') or '').strip():
            raise APIContractError('Missing facility identifier')
        fid = str(item['facility_id'])
        if fid in ids:
            raise APIContractError('Duplicate facility identifier on page')
        ids.add(fid)
        if facility_type != 'all' and item.get('facility_type') != facility_type:
            raise APIContractError('Result is outside requested facility type')
        if expected_district is not None and item.get('district_zh') != expected_district:
            raise APIContractError('Result is outside the requested district')
        if not isinstance(item.get('all_listed_specialties'), list):
            raise APIContractError('Missing registered department list')
        if item.get('result_group') == 'GENERAL_OUTPATIENT_OPTIONS':
            if (item.get('recommendation_evidence_level') !=
                    'GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED'
                    or not isinstance(item.get('general_outpatient_symptom_ids'), list)
                    or not item['general_outpatient_symptom_ids']):
                raise APIContractError('Invalid general outpatient result evidence')
    for department in departments:
        if not isinstance(department, dict):
            raise APIContractError('Invalid department record')
    return response


def safe_link(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == 'https' and parsed.netloc and not parsed.username else None
    except ValueError:
        return None

API_ALIASES = {'abdominal_pain': 'STOMACH_ACHE', 'blurry_vision': 'BLURRED_VISION'}

def prepare_symptom_catalog(st, tr, existing):
    """Automatically fetch public symptom labels, retaining a usable card on failure."""
    if 'live_catalog' not in st.session_state and not st.session_state.get('catalog_attempted'):
        st.session_state.catalog_attempted = True
        try:
            with st.spinner(tr('Loading Navigo…', '載入 Navigo 中…')):
                st.session_state.live_catalog = cached_symptom_catalog()
        except Exception:
            st.session_state.catalog_error = True
    if 'live_catalog' not in st.session_state:
        st.warning(tr('The live service could not connect. You can still fill in your communication card.',
                      '無法連接即時服務，您仍可填寫溝通小卡。'))
        if st.button(tr('Retry connection', '重試連線'), key='catalog_retry'):
            st.session_state.catalog_attempted = False
            st.rerun()
        st.session_state.dashboard_api_ids = {}
        return existing
    catalog = {}
    mappings = {}
    for item in st.session_state.live_catalog:
        sid = item['symptom_id']
        code = API_ALIASES.get(sid, sid.upper())
        icon = existing.get(code, ('', '', '🩺'))[2]
        catalog[code] = (item['symptom_en'], item['symptom_zh'], icon)
        mappings[code] = sid
    catalog['OTHER'] = existing['OTHER']
    # Retain communication-only legacy selections during a session upgrade.
    for code in st.session_state.get('dash_selected', []):
        if code not in catalog and code in existing:
            catalog[code] = existing[code]
    st.session_state.dashboard_api_ids = mappings
    return catalog

def selected_api_ids(st, selected):
    mappings = st.session_state.get('dashboard_api_ids', {})
    return ([mappings[c] for c in selected if c in mappings], [c for c in selected if c not in mappings])

def saved_widget(st, name, initial):
    """Keep values when translated labels or navigation recreate a widget."""
    storage = 'remember_' + name
    st.session_state[name] = st.session_state.get(storage, initial)
    def remember():
        st.session_state[storage] = st.session_state[name]
    return remember

def facility_coordinates(facility):
    if facility.get('distance_ranking_eligible') is not True:
        return None
    try:
        lat, lon = float(facility['latitude']), float(facility['longitude'])
        if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            return {'lat': lat, 'lon': lon}
    except (TypeError, ValueError, KeyError):
        pass
    return None

def _same_address(left, right):
    def normalized(value):
        return ''.join(unicodedata.normalize('NFKC', str(value or '')).split())
    return bool(normalized(left)) and normalized(left) == normalized(right)


def card_details(facility):
    """Supplement only an exact-name AND normalized-address directory match."""
    details = dict(facility)
    details['address_zh'] = facility.get('official_address_zh') or facility.get('address_zh') or ''
    try:
        from facility_data import get_facilities
        matches = [f for f in get_facilities() if f.get('name_zh') == facility.get('name_zh')
                   and _same_address(details['address_zh'], f.get('official_address_zh') or f.get('address_zh'))]
    except ImportError:
        matches = []
    if len(matches) == 1:
        for key in ('phone', 'website_url', 'registration_url', 'source_url', 'last_checked', 'district_en', 'district_zh'):
            if not details.get(key):
                details[key] = matches[0].get(key)
        portals = {'高雄長庚紀念醫院':'https://register.cgmh.org.tw/',
                   '高雄市立聯合醫院':'https://webreg.kmuh.gov.tw/RSMKMUH/'}
        if details.get('name_zh') in portals:
            details['registration_url'] = portals[details['name_zh']]
    return details

def build_recommendation_payload(symptom_ids, zh, facility_type, page, location_parameters):
    """One contract for GPS, nearby landmarks and strict district searches."""
    params = dict(location_parameters or {})
    if 'district' in params and params['district'] not in KAOHSIUNG_DISTRICTS:
        raise ValueError('District selection is not a known Kaohsiung district')
    return {
        'symptom_ids': list(symptom_ids),
        'lang': 'zh' if zh else 'en',
        'facility_type': facility_type,
        'page': page,
        'page_size': 10,
        **params,
    }


def area_request_parameters(area_type, selected, reference_point):
    """District membership filter and optional distance origin are distinct.

    A district selection applies a strict filter even when its reference point
    is missing. Landmarks add only distance origin, not district membership.
    """
    params = dict(reference_point or {})
    if area_type == 'district' and selected is not None:
        if selected not in KAOHSIUNG_DISTRICTS:
            raise ValueError('Unknown district')
        params['district'] = selected
    return params


def verified_provider_care(facility, zh=False):
    # Provider-advertised care is separate from NHIA registration and matching rules.
    # Don't show provider focus without the exact provider's HTTPS evidence URL.
    focus = facility.get('provider_clinical_focus')
    source_url = safe_link(facility.get('provider_services_source_url'))
    if (not isinstance(focus, dict) or not source_url or
            focus.get('evidence_type') != 'PROVIDER_WEBSITE_ADVERTISED_NOT_NHIA_REGISTERED'):
        return None
    focus_name = focus.get('name_zh' if zh else 'name_en')
    if not isinstance(focus_name, str) or not focus_name.strip():
        return None
    services = []
    for entry in facility.get('provider_advertised_services') or []:
        if isinstance(entry, dict):
            label = entry.get('name_zh' if zh else 'name_en')
            if isinstance(label, str) and label.strip() and label.strip() not in services:
                services.append(label.strip())
    return {'name': focus_name.strip(), 'services': services[:8],
            'source_url': source_url,
            'review_date': str(facility.get('provider_services_review_date') or '')}


def facility_display_names(facility, zh):
    """Use bilingual fields so cached results remain correct after language changes."""
    official = facility.get('official_registered_name_zh') or facility.get('name_zh') or ''
    english = facility.get('name_en_display') or facility.get('name_en') or official
    return (official, english) if zh else (english, official)


def is_general_outpatient_option(facility):
    """Display only backend-identified, NHIA-sourced supplemental outpatient options."""
    return (
        facility.get('result_group') == 'GENERAL_OUTPATIENT_OPTIONS'
        and facility.get('recommendation_evidence_level') ==
        'GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED'
        and bool(facility.get('general_outpatient_symptom_ids'))
    )


def group_facilities_on_page(items):
    """Keep the API's ranked order across department and Code-00 candidates.

    Keep this helper name for compatibility. The backend already sorts by
    distance when an origin is supplied, otherwise by symptom coverage.
    Regrouping here silently corrupts the displayed order and ranking numbers.
    """
    return list(items)


def render_result_cards(st, tr, zh, result):
    """Render API records using the original dashboard's card design and paired map."""
    st.markdown('''<style>
    .st-key-live_result_cards [class*="st-key-facility_card_"] {
        background:#fff;border:1px solid #dbe7ed;border-radius:18px;
        padding:clamp(1rem,2vw,1.4rem);box-shadow:0 8px 22px rgba(18,49,79,.06);
    }
    .st-key-live_result_cards .facility-tag {background:#eef7f7;color:#175660;}
    .st-key-live_result_cards .facility-tag-match {background:#d9f4ef;color:#10594f;font-weight:700;}
    .st-key-live_result_cards .facility-tag-extra {background:#f3f6f8;color:#425768;}
    .st-key-live_result_cards .facility-meta {overflow-wrap:anywhere;}
    .st-key-live_result_cards .facility-name-main {font-size:1.05rem;font-weight:750;line-height:1.45;}
    .st-key-live_result_cards .facility-name-sub {line-height:1.65;}
    .st-key-live_result_cards .facility-care-focus {margin:.7rem 0 .85rem;padding:.75rem .85rem;
        border:1px solid #d9ecec;border-radius:12px;background:#f8fcfc;overflow-wrap:anywhere;}
    .st-key-live_result_cards .facility-care-label {font-size:.68rem;font-weight:750;
        letter-spacing:.07em;color:#496e72;margin-bottom:.35rem;}
    .st-key-live_result_cards .facility-care-title {font-weight:750;color:#12314f;}
    .st-key-live_result_cards .facility-care-services {font-size:.85rem;color:#40576b;
        margin-top:.25rem;line-height:1.55;}
    .st-key-live_result_cards a[data-testid="stLinkButton"] {width:100%;}
    </style>''', unsafe_allow_html=True)
    cards, area_map = st.columns([1.15, 1.25], gap='medium')
    items = result.get('items', [])
    displayed_items = group_facilities_on_page(items)
    has_general_options = any(is_general_outpatient_option(row) for row in items)
    positions = {str(f['facility_id']): facility_coordinates(f) for f in items}
    focus = st.session_state.get('live_map_focus')
    if focus not in positions or positions.get(focus) is None:
        focus = None
    with cards:
        with st.container(key='live_result_cards'):
            if has_general_options:
                if result.get('distance_ranking_enabled'):
                    st.caption(tr(
                        'Nearest-first results · General outpatient options are labeled on their cards.',
                        '依距離由近到遠排列；一般門診選項會在各院所卡片中標示。'
                    ))
                else:
                    st.caption(tr(
                        'Results follow symptom-coverage ranking · General outpatient options are labeled on their cards.',
                        '依症狀符合數排序；一般門診選項會在各院所卡片中標示。'
                    ))
            for index, raw in enumerate(displayed_items):
                general_option = is_general_outpatient_option(raw)
                fac = card_details(raw)
                fid = str(fac['facility_id'])
                number = (result['page'] - 1) * result.get('page_size', 10) + index + 1
                district_zh = fac.get('district_zh')
                if not district_zh:
                    match = re.search(r'高雄市([^\s縣市]{1,4}區)', fac['address_zh'])
                    district_zh = match.group(1) if match else None
                if zh:
                    district = district_zh
                else:
                    district = fac.get('district_en') or (
                        KAOHSIUNG_DISTRICTS[district_zh][0]
                        if district_zh in KAOHSIUNG_DISTRICTS else district_zh
                    )
                # API all_listed_specialties includes all registered departments;
                # matched_department_codes contains only symptom-matched ones.
                specialties = listed_specialties(fac, zh)
                facility_kind = fac.get('facility_type', 'other')
                kind_label = {
                    'hospital': tr('🏥 Hospital', '🏥 醫院'),
                    'clinic': tr('🩺 Clinic', '🩺 診所'),
                    'other': tr('Other facility', '其他醫療機構'),
                }.get(facility_kind, tr('Other facility', '其他醫療機構'))
                tag_html = '<span class="facility-tag">' + escape(kind_label) + '</span>'
                # A small set of facilities has *reviewed, source-backed* service matches.
                # For these, avoid showing the NHIA fallback specialty in the card header
                # as though it explains why the clinic matched. NHIA stays in details.
                provider_match = (
                    fac.get('recommendation_evidence_level') == 'PROVIDER_ADVERTISED_SERVICE_MATCH'
                    and bool(fac.get('provider_matched_symptom_ids'))
                    and safe_link(fac.get('provider_services_source_url')) is not None
                )
                if district:
                    tag_html += '<span class="facility-tag">' + escape(district) + '</span>'
                # Show matching departments and preview extra registered departments.
                # The full source-listed set is shown in the expander below.
                if general_option:
                    # The API returns a concise bilingual label; no false Family Medicine/ENT tag.
                    tag = fac.get('general_outpatient_display_label')
                    if not isinstance(tag, str) or not tag.strip():
                        tag = tr('General outpatient consultation available', '提供一般門診診療服務')
                    tag_html += ('<span class="facility-tag facility-tag-extra">'
                                 + escape(tag) + '</span>')
                elif provider_match:
                    tag_html += ('<span class="facility-tag facility-tag-match">'
                                 + escape(tr('✓ Advertised service match', '✓ 官網服務相符')) + '</span>')
                else:
                    shown = specialties['matched'][:2]
                    tag_html += ''.join(
                        '<span class="facility-tag facility-tag-match">' + escape(name) + '</span>'
                        for name in shown
                    )
                    remaining = specialties['other'][:2]
                    tag_html += ''.join(
                        '<span class="facility-tag facility-tag-extra">' + escape(name) + '</span>'
                        for name in remaining
                    )
                    hidden_count = specialties['count'] - len(shown) - len(remaining)
                    if hidden_count > 0:
                        tag_html += '<span class="facility-tag facility-tag-extra">' + escape(
                            tr(f'+{hidden_count} departments', f'另有 {hidden_count} 科')
                        ) + '</span>'
                registration = safe_link(fac.get('registration_url'))
                if registration:
                    tag_html += '<span class="facility-tag tag-online">✓ ' + tr('Online booking', '支援網路掛號') + '</span>'
                primary_name, secondary_name = facility_display_names(fac, zh)
                with st.container(border=True, key='facility_card_' + fid):
                    st.markdown(f'''<div class="facility-header-row">
                    <div class="facility-badge-num badge-green">{number}</div>
                    <div><div class="facility-name-main">{escape(primary_name)}</div>
                    <div class="facility-name-sub">{escape(secondary_name)}</div>{tag_html}</div></div>''', unsafe_allow_html=True)
                    care = verified_provider_care(fac, zh)
                    if care:
                        care_services = ' · '.join(care['services'])
                        services_html = ('<div class="facility-care-services">' + escape(care_services) + '</div>'
                                         if care_services else '')
                        st.markdown(f'''<div class="facility-care-focus">
                            <div class="facility-care-label">{escape(tr('MAIN ADVERTISED CARE FOCUS', '院所官網介紹的主要服務方向'))}</div>
                            <div class="facility-care-title">{escape(care['name'])}</div>
                            {services_html}
                        </div>''', unsafe_allow_html=True)
                        st.caption(tr('Advertised by the provider; not an additional NHIA registration. Confirm current services before visiting.',
                                      '以上為院所自行介紹的服務，不代表新增健保登錄科別；請於就醫前確認實際服務。'))
                    elif specialties['listed'] and not general_option:
                        # Label manual overrides honestly; don't call them official NHIA codes.
                        label = tr('NHIA / DIRECTORY-LISTED DEPARTMENTS', '健保／目錄登錄科別')
                        if fac.get('specialty_evidence_level') == 'NAVIGO_MANUAL_CATEGORY_OVERRIDE_NOT_NHIA_REGISTERED_SPECIALTY':
                            label = tr('NAVIGO DIRECTORY CATEGORY (MANUAL OVERRIDE)', 'NAVIGO 目錄分類（人工調整）')
                        department_names = ' · '.join(specialties['listed'])
                        st.markdown(f'''<div class="facility-care-focus">
                            <div class="facility-care-label">{escape(label)}</div>
                            <div class="facility-care-title">{escape(department_names)}</div>
                        </div>''', unsafe_allow_html=True)
                    st.markdown(f'''<div class="facility-meta">📍 {escape(fac['address_zh'])}</div>
                        <div class="facility-meta">☎️ {escape(fac.get('phone') or tr('Phone not provided', '未提供電話'))}</div>''', unsafe_allow_html=True)
                    maps_alias = (fac.get('google_maps_listing_name_zh') or '').strip()
                    if maps_alias and maps_alias != (fac.get('official_registered_name_zh') or fac.get('name_zh')):
                        st.caption(tr('Google Maps listing name: ', 'Google 地圖顯示名稱：') + maps_alias)
                    if fac.get('name_en_display_status') == 'PROVISIONAL_ENGLISH_TRANSLATION':
                        st.caption(tr('English name is a provisional translation.', '英文名稱為暫譯。'))
                    distance = readable_distance(fac.get('distance_km'))
                    if distance is not None:
                        st.caption(tr(f'Approx. {distance:.2f} km · straight-line distance', f'約 {distance:.2f} 公里 · 直線距離'))
                    elif result.get('distance_ranking_enabled'):
                        st.caption(tr('Distance unavailable', '無可用距離'))
                    evidence = match_evidence(fac, result, st.session_state.get('live_catalog', []), zh)
                    if evidence['evidence_available'] and evidence['selected_count'] > 1:
                        if general_option:
                            st.caption(tr(
                                f"General outpatient option for {evidence['matched_count']} / {evidence['selected_count']} selected concerns",
                                f"一般門診選項對應 {evidence['matched_count']} / {evidence['selected_count']} 項所選不適",
                            ))
                        else:
                            st.caption(tr(
                                f"Rule-matched symptoms: {evidence['matched_count']} / {evidence['selected_count']} (not confirmation this clinic handles every concern)",
                                f"規則相符的症狀：{evidence['matched_count']} / {evidence['selected_count']}（不代表本院所能處理所有不適）",
                            ))
                    with st.expander(
                        tr('Why this facility? · General outpatient listing',
                           '為何顯示這間院所？· 一般門診資料')
                        if general_option else
                        tr('Why this facility? · Listed departments',
                           '為何顯示這間院所？· 登錄科別')
                    ):
                        if general_option:
                            st.caption(tr(
                                'Additional general outpatient listing based on NHIA service records (code 00).',
                                '依健保一般門診服務資料（代碼 00）提供的額外選項。',
                            ))
                        elif provider_match:
                            st.caption(tr('Matched using a source-reviewed, provider-advertised service. This does not guarantee a diagnosis, appointment or doctor availability.',
                                          '依據已查核的院所官網服務項目相符；不代表診斷、可預約或醫師當日看診。'))
                        else:
                            st.caption(tr('Directory-based department match; the specific advertised service for this symptom has not been independently verified.',
                                          '依照登錄科別目錄對應；尚未獨立確認院所目前是否提供對應症狀的服務。'))
                        if care:
                            st.caption(tr('Source for clinic-advertised care: ', '院所自行公布的服務資訊來源：') + care['source_url'])
                        if (fac.get('specialty_evidence_level') ==
                                'NAVIGO_MANUAL_CATEGORY_OVERRIDE_NOT_NHIA_REGISTERED_SPECIALTY'):
                            official_specialties = fac.get('nhia_registered_specialties') or []
                            official_names = [d.get('name_zh' if zh else 'name_en') for d in official_specialties
                                              if isinstance(d, dict) and isinstance(d.get('name_zh' if zh else 'name_en'), str)]
                            if official_names:
                                st.write(tr('NHIA-registered department(s): ', '健保登錄科別：')
                                         + '、'.join(official_names))
                        if specialties['listed']:
                            department_label = tr('All directory-listed departments: ', '目錄登錄的全部科別：')
                            if fac.get('specialty_evidence_level') == 'NAVIGO_MANUAL_CATEGORY_OVERRIDE_NOT_NHIA_REGISTERED_SPECIALTY':
                                department_label = tr('All Navigo directory categories (manual override): ', 'NAVIGO 目錄分類（人工調整）：')
                            st.write(department_label
                                     + '、'.join(specialties['listed']))
                        else:
                            st.caption(tr('Registered department details are unavailable.', '目前未提供登錄科別明細。'))
                        st.caption(tr('Listed departments may not reflect current consultations or advertised services. Please confirm before visiting.',
                                      '登錄科別不一定代表目前門診或廣告服務，前往前請先確認。'))
                        if fac.get('specialty_evidence_level') == 'NAVIGO_MANUAL_CATEGORY_OVERRIDE_NOT_NHIA_REGISTERED_SPECIALTY':
                            st.warning(tr(
                                'This facility has a Navigo-specific category override that differs from its registered department. Verify its available services before visiting.',
                                '此院所的 Navigo 分類與官方登錄科別不同，請先確認實際提供的服務。'
                            ))
                        if evidence['departments']:
                            st.write(tr('Listed matching department(s): ', '目錄中相符的科別：') + '、'.join(evidence['departments']))
                        if evidence['evidence_available'] and evidence['selected_count']:
                            st.write(tr(
                                'General outpatient option for: ' if general_option else 'Supported symptom matches: ',
                                '一般門診選項對應：' if general_option else '有規則支援的相符症狀：',
                            ) + f"{evidence['matched_count']} / {evidence['selected_count']}")
                            if evidence['matched']:
                                st.write(tr('Matched: ', '相符：') + '、'.join(evidence['matched']))
                            if evidence['not_matched']:
                                st.write(tr('No matching rule at this facility for: ', '此院所未符合下列症狀的規則：') + '、'.join(evidence['not_matched']))
                                st.caption(tr('This facility matches part of your selection; it may not cover every concern.',
                                              '此院所僅符合部分選項，可能無法處理所有不適。'))
                        else:
                            st.write(tr('Symptom-level match evidence was not supplied by the API.', 'API 未提供逐項症狀的對應依據。'))
                        if not general_option:
                            st.caption(tr('A rule match describes directory coverage, not a probability, diagnosis, quality rating or appointment availability.',
                                          '規則相符僅表示目錄中的科別對應，不代表機率、診斷、品質評分或可掛號名額。'))
                    st.caption(tr('Entrance: verified in the supplied record' if entrance_verified(fac) else 'Entrance: not verified in the supplied record',
                                  '入口：所提供紀錄標示已查核' if entrance_verified(fac) else '入口：所提供紀錄未標示已查核'))
                    a, b = st.columns(2)
                    destination = (fac.get('name_zh') or '') + ' ' + fac['address_zh']
                    directions = 'https://www.google.com/maps/dir/?' + urlencode({'api':'1', 'destination':destination})
                    a.link_button('➤ ' + tr('Get Directions', '取得導航路線'), directions, type='primary', use_container_width=True)
                    maps = safe_link(fac.get('maps_url'))
                    b.link_button('🗺️ ' + tr('Google Maps', 'Google 地圖'), maps or directions, use_container_width=True)
                    if st.button('📍 ' + tr('Show on Map', '在地圖上顯示'), key='live_focus_' + fid,
                                 disabled=positions[fid] is None, use_container_width=True):
                        st.session_state.live_map_focus = fid
                        focus = fid
                    a, b = st.columns(2)
                    website = safe_link(fac.get('website_url') or fac.get('provider_website_url'))
                    if website:
                        a.link_button('🌐 ' + tr('Official Website', '官方網站'), website, use_container_width=True)
                    else:
                        a.button('🌐 ' + tr('Website unavailable', '未提供官網'), key='live_website_' + fid, disabled=True, use_container_width=True)
                    if registration:
                        b.link_button('📋 ' + tr('Registration', '線上掛號'), registration, use_container_width=True)
                    else:
                        b.button('📋 ' + tr('Booking unavailable', '未提供掛號連結'), key='live_booking_' + fid, disabled=True, use_container_width=True)
    with area_map:
        st.markdown('**' + tr('📍 Healthcare facilities map', '📍 醫療院所位置地圖') + '**')
        valid = [point for point in positions.values() if point]
        if focus:
            focused = next(f for f in items if str(f['facility_id']) == focus)
            st.caption(facility_display_names(focused, zh)[0])
            st.map([positions[focus]], zoom=16, size=6, use_container_width=True)
            if st.button(tr('Show all results on this page', '顯示本頁所有院所'), key='live_map_reset'):
                st.session_state.live_map_focus = None
                st.rerun()
        elif valid:
            st.map(valid, use_container_width=True)
        else:
            st.info(tr('No approved building coordinates on this page.', '本頁院所沒有通過檢核的建物座標。'))
        st.caption(tr('Map shows this result page only. Markers represent building-address candidates, not verified entrances.',
                      '地圖僅顯示本頁結果。標記為建物地址候選座標，並非已查核入口。'))

def render_manual_area_selection(st, tr, zh):
    """Optional GPS-denial fallback; no real user location or consent required.

    The chosen reference is an accepted TGOS building-address candidate within
    the district, not the user's actual coordinates or the district's true center.
    """
    remember = saved_widget(st, 'live_manual_area_type', 'district')
    type_labels = {'district': tr('District (38 options)', '行政區（38 區）'),
                   'landmark': tr('Nearby landmark (6 options)', '附近地標（6 處）')}
    selected_type = st.radio(
        tr('Choose a district or an area', '選擇行政區或附近地標'),
        options=('district', 'landmark'),
        format_func=lambda v: type_labels[v],
        key='live_manual_area_type', on_change=remember, horizontal=True,
    )
    options = KAOHSIUNG_DISTRICTS if selected_type == 'district' else KAOHSIUNG_AREAS
    widget_key = 'live_selected_district' if selected_type == 'district' else 'live_selected_landmark'
    remember = saved_widget(st, widget_key, None)
    place_labels = {None: tr('Select…', '請選擇…'),
                    **{key: value[1 if zh else 0] for key, value in options.items()}}
    selected = st.selectbox(
        tr('Select a Kaohsiung district', '選擇高雄市行政區') if selected_type == 'district' else
        tr('Select a nearby landmark', '選擇附近地標'),
        options=(None, *options.keys()),
        format_func=lambda key: place_labels[key],
        key=widget_key, on_change=remember,
    )
    if selected is None:
        st.caption(tr('No GPS required. Select a district or landmark to estimate distance.',
                      '不需 GPS，選擇行政區或附近地標後即可估算距離。'))
        return {}
    place = options[selected]
    origin = valid_origin(place[2], place[3])
    if not origin:
        st.warning(tr('This area has no usable distance reference. Strict district filtering can still work.',
                      '此地區沒有可用的距離參考點，但仍可依所選行政區嚴格篩選。'))
    else:
        st.info(tr(
            'Distances are approximate from a reference point in the selected district/area—not from your actual position or a verified entrance.',
            '距離是從所選行政區／地標內的參考點估算，並非您的實際位置或已查核的院所入口。',
        ))
    if selected_type == 'district':
        st.success(tr('Only facilities registered in the selected district will be shown.',
                      '只顯示登記地址位於所選行政區的醫療院所。'))
    if selected_type == 'district' and place[4] < 4:
        st.caption(tr('Few verified address points exist in this district; estimates may be particularly imprecise.',
                      '此行政區通過檢核的地址座標較少，距離估算可能有較大誤差。'))
    return area_request_parameters(selected_type, selected, origin)

def render_live_recommendations(st, tr, zh, selected):
    with st.container(border=True):
        st.subheader(tr('Healthcare matching how you feel', '依您的不適尋找醫療資源'))
        ids, unmapped = selected_api_ids(st, selected)
        if unmapped:
            st.write(tr('Communication-only selections: ', '僅用於溝通小卡的選項：') + '、'.join(str(c).replace('_', ' ').title() for c in unmapped))
            st.info(tr('Some selected concerns have no exact API rule. They stay on your communication card; facility results use only supported symptoms.',
                       '部分不適沒有完全相符的 API 規則，仍保留於溝通小卡；院所結果僅使用有對應規則的症狀。'))
        if not selected:
            st.session_state.pop('live_response', None)
            st.session_state.pop('live_attempted_signature', None)
            st.caption(tr('Choose how you feel above. Your communication card and healthcare results will update together.',
                          '請先在上方選擇您的不適，溝通小卡與院所結果會同步更新。'))
            return
        if not ids:
            st.session_state.pop('live_response', None)
            st.session_state.pop('live_attempted_signature', None)
            st.info(tr('No supported department rule for these selections. Your communication card is still available.',
                       '這些選項沒有可用的科別規則，您仍可使用溝通小卡。'))
            return
        chosen = ids
        remember = saved_widget(st, 'live_facility_type', 'all')
        facility_kind_labels = {
            'all': tr('All facilities', '全部院所'),
            'hospital': tr('Hospitals', '醫院'),
            'clinic': tr('Clinics', '診所'),
        }
        facility_type = st.radio(
            tr('Type of healthcare facility', '醫療院所類型'),
            options=('all', 'hospital', 'clinic'),
            format_func=lambda value: facility_kind_labels[value],
            key='live_facility_type', on_change=remember, horizontal=True,
        )
        if facility_type == 'all':
            st.caption(tr(
                'All includes hospitals, clinics, public health centers and other listed facilities.',
                '全部院所包含醫院、診所、衛生所及其他收錄的醫療機構。'))
        origin = {}
        with st.expander(tr('📍 Find nearby care (optional)', '📍 搜尋附近醫療院所（選用）'), expanded=True):
            st.caption(tr(
                'You do not need to know your coordinates. Your browser asks permission only when you press Use my current location. '
                'You can still search normally without sharing a location.',
                '您不需要知道自己的經緯度。只有按下「使用目前位置」才會要求定位權限；不分享位置也可以正常搜尋。'))
            remember = saved_widget(st, 'live_location_mode', 'gps')
            location_mode_labels = {
                'gps': tr('My location', '我的位置'),
                'area': tr('Choose district/area', '行政區／地標'),
                'off': tr('No location', '不使用位置'),
            }
            mode = st.radio(
                tr('Distance search location', '距離搜尋位置'),
                options=('gps', 'area', 'off'),
                format_func=lambda value: location_mode_labels[value],
                key='live_location_mode', on_change=remember, horizontal=True,
            )
            if mode == 'gps':
                gps = browser_gps(zh)
                if isinstance(gps, dict) and gps.get('error'):
                    error = gps['error']
                    if error == 'denied':
                        st.warning(tr(
                            'Location access was denied. You can still find nearby facilities: select a district or landmark below. No GPS permission is needed.',
                            '您已拒絕定位權限。仍可使用下方選項選擇行政區或地標搜尋附近院所，不需開啟 GPS。'))
                    else:
                        st.warning(tr(
                            'Your location was unavailable. Select a district or landmark below instead.',
                            '無法取得您的位置，請改用下方的行政區或地標選項。'))
                    origin = render_manual_area_selection(st, tr, zh)
                elif isinstance(gps, dict):
                    origin = gps_origin(gps)
                    if origin:
                        st.success(tr('Approximate location enabled for distance ranking.', '已使用大約位置進行距離排序。'))
                        try:
                            accuracy = float(gps.get('accuracy_m', 0))
                            if accuracy > 300:
                                st.caption(tr(
                                    f'Browser accuracy is about {accuracy:,.0f} m; nearby ordering may be imprecise.',
                                    f'瀏覽器定位精度約 {accuracy:,.0f} 公尺，附近排序可能有誤差。'))
                        except (ValueError, TypeError):
                            pass
                    else:
                        st.warning(tr('GPS location accuracy is too low. Select a district or landmark instead.',
                                      'GPS 定位精度不足，請改用行政區或地標。'))
                        origin = render_manual_area_selection(st, tr, zh)
                else:
                    st.caption(tr('Tap the button above to request location permission, or select Choose district/area instead.',
                                  '按上方按鈕要求定位權限，或選擇「行政區／地標」。'))
            elif mode == 'area':
                origin = render_manual_area_selection(st, tr, zh)
            else:
                st.caption(tr('Normal symptom-based facility results without distance ranking.',
                              '依症狀顯示相符院所，不進行距離排序。'))
        signature = (tuple(chosen), facility_type, mode, tuple(sorted(origin.items())))
        if st.session_state.get('live_signature') != signature:
            st.session_state.pop('live_response', None)
        def fetch_page(page):
            st.session_state.pop('live_response', None)
            try:
                with st.spinner(tr('Finding facilities…', '搜尋院所中…')):
                    payload = build_recommendation_payload(chosen, zh, facility_type, page, origin)
                    result = api_call('/api/recommendations/query', payload)
                validate_recommendation_response(result, facility_type, page, 10,
                                                 expected_district=origin.get('district'))
                st.session_state.live_response = result
                st.session_state.live_signature = signature
            except APIContractError:
                st.error(tr(
                    'The backend did not confirm the selected district, facility type, or result format. Do not treat these as district-only results. Contact the Navigo team to update the backend.',
                    '後端尚未確認行政區、院所類型或資料格式，請勿將結果視為僅限所選行政區。請聯絡 Navigo 團隊更新後端。'))
            except Exception:
                st.error(tr('The API request failed. Please retry. No local directory results are substituted.',
                            'API 請求失敗，請重試。系統不會以本地目錄代替推薦結果。'))
        # Timeline and language changes do not repeat requests for unchanged symptoms.
        if st.session_state.get('live_attempted_signature') != signature:
            st.session_state.live_attempted_signature = signature
            fetch_page(1)
        elif 'live_response' not in st.session_state:
            if st.button(tr('Retry recommendations', '重試院所搜尋'), key='live_retry'):
                fetch_page(1)
        result = st.session_state.get('live_response')
        if result is None:
            return
        if len(result.get('matched_departments', [])) > 1:
            st.info(tr('Multiple symptoms can map to different departments. Navigo does not diagnose or choose one clinically best department. Each facility lists the symptoms it matches; a partial match does not mean it can address all concerns.',
                       '多項症狀可能對應不同科別。Navigo 不提供診斷，也不判定單一最佳科別。每間院所會顯示相符症狀；部分相符不代表能處理所有不適。'))
        kind_name = {
            'all': tr('facilities', '院所'),
            'hospital': tr('hospitals', '醫院'),
            'clinic': tr('clinics', '診所'),
        }.get(facility_type, tr('facilities', '院所'))
        if result['total']:
            st.caption(tr(
                f"{result['total']} {kind_name} found · Page {result['page']} of {result['total_pages']}",
                f"共 {result['total']} 間{kind_name}選項 · 第 {result['page']} / {result['total_pages']} 頁"))
        else:
            st.caption(tr(f"0 matching {kind_name}", f"共 0 間相符{kind_name}"))
        if not result.get('items'):
            st.info(tr('No facilities match the current filters. Clear the name/address filter or try All facilities. Keep your reported symptoms accurate; the communication card remains available.', '目前篩選條件沒有相符院所。可清除名稱／地址篩選或選擇全部院所。請保留真實症狀，溝通小卡仍可使用。'))
        render_result_cards(st, tr, zh, result)
        before, after = st.columns(2)
        if before.button(tr('Previous', '上一頁'), disabled=result['page'] <= 1, key='live_prev'):
            fetch_page(result['page'] - 1)
            st.rerun()
        if after.button(tr('Next', '下一頁'), disabled=result['page'] >= result['total_pages'], key='live_next'):
            fetch_page(result['page'] + 1)
            st.rerun()
