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
from navigo_evidence import match_evidence, ranking_description, readable_distance, entrance_verified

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


def validate_recommendation_response(response, facility_type, requested_page, page_size):
    """Check the rendering contract before saving a response in session state."""
    if not isinstance(response, dict):
        raise APIContractError('Expected recommendation object')
    if response.get('facility_type') != facility_type:
        raise APIContractError('Facility type echo does not match request')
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

def facility_display_names(facility, zh):
    """Use bilingual fields so cached results remain correct after language changes."""
    official = facility.get('official_registered_name_zh') or facility.get('name_zh') or ''
    english = facility.get('name_en_display') or facility.get('name_en') or official
    return (official, english) if zh else (english, official)


def render_result_cards(st, tr, zh, result):
    """Render API records using the original dashboard's card design and paired map."""
    st.markdown('''<style>
    .st-key-live_result_cards .facility-name-main {font-size:1.05rem;font-weight:750;line-height:1.45;}
    .st-key-live_result_cards .facility-name-sub {line-height:1.65;}
    .st-key-live_result_cards a[data-testid="stLinkButton"] {width:100%;}
    </style>''', unsafe_allow_html=True)
    cards, area_map = st.columns([1.15, 1.25], gap='medium')
    items = result.get('items', [])
    positions = {str(f['facility_id']): facility_coordinates(f) for f in items}
    focus = st.session_state.get('live_map_focus')
    if focus not in positions or positions.get(focus) is None:
        focus = None
    with cards:
        with st.container(key='live_result_cards'):
            for index, raw in enumerate(items):
                fac = card_details(raw)
                fid = str(fac['facility_id'])
                number = (result['page'] - 1) * result.get('page_size', 10) + index + 1
                district = fac.get('district_zh' if zh else 'district_en')
                if not district:
                    match = re.search(r'高雄市([^\s縣市]{1,4}區)', fac['address_zh'])
                    district = match.group(1) if match else None
                department_codes = set(fac.get('matched_department_codes', []))
                tags = [d.get('name_zh' if zh else 'name_en', '') for d in result.get('matched_departments', [])
                        if d.get('department_code') in department_codes]
                if district:
                    tags.insert(0, district)
                facility_kind = fac.get('facility_type', 'other')
                kind_label = {
                    'hospital': tr('🏥 Hospital', '🏥 醫院'),
                    'clinic': tr('🩺 Clinic', '🩺 診所'),
                    'other': tr('Other facility', '其他醫療機構'),
                }.get(facility_kind, tr('Other facility', '其他醫療機構'))
                tag_html = '<span class="facility-tag">' + escape(kind_label) + '</span>'
                tag_html += ''.join('<span class="facility-tag">' + escape(t) + '</span>' for t in tags if t)
                registration = safe_link(fac.get('registration_url'))
                if registration:
                    tag_html += '<span class="facility-tag tag-online">✓ ' + tr('Online booking', '支援網路掛號') + '</span>'
                primary_name, secondary_name = facility_display_names(fac, zh)
                with st.container(border=True):
                    st.markdown(f'''<div class="facility-header-row">
                    <div class="facility-badge-num badge-green">{number}</div>
                    <div><div class="facility-name-main">{escape(primary_name)}</div>
                    <div class="facility-name-sub">{escape(secondary_name)}</div>{tag_html}</div></div>
                    <div class="facility-meta">📍 {escape(fac['address_zh'])}</div>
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
                    with st.expander(tr('Why this facility?', '為何顯示這間院所？')):
                        if evidence['departments']:
                            st.write(tr('Listed matching department(s): ', '目錄中相符的科別：') + '、'.join(evidence['departments']))
                        if evidence['evidence_available'] and evidence['selected_count']:
                            st.write(tr('Supported symptom matches: ', '有規則支援的相符症狀：')
                                     + f"{evidence['matched_count']} / {evidence['selected_count']}")
                            if evidence['matched']:
                                st.write(tr('Matched: ', '相符：') + '、'.join(evidence['matched']))
                            if evidence['not_matched']:
                                st.write(tr('No matching rule at this facility for: ', '此院所未符合下列症狀的規則：') + '、'.join(evidence['not_matched']))
                                st.caption(tr('This facility matches part of your selection; it may not cover every concern.',
                                              '此院所僅符合部分選項，可能無法處理所有不適。'))
                        else:
                            st.write(tr('Symptom-level match evidence was not supplied by the API.', 'API 未提供逐項症狀的對應依據。'))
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
                    website = safe_link(fac.get('website_url'))
                    if website:
                        a.link_button('🌐 ' + tr('Official Website', '官方網站'), website, use_container_width=True)
                    else:
                        a.button('🌐 ' + tr('Website unavailable', '未提供官網'), key='live_website_' + fid, disabled=True, use_container_width=True)
                    if registration:
                        b.link_button('📋 ' + tr('Registration', '線上掛號'), registration, use_container_width=True)
                    else:
                        b.button('📋 ' + tr('Booking unavailable', '未提供掛號連結'), key='live_booking_' + fid, disabled=True, use_container_width=True)
                    with st.expander(tr('Data source & verification', '資料來源與查核日期')):
                        st.write(tr('Facility ID: ', '院所代碼：') + fid)
                        st.write(tr('API record source: ', 'API 紀錄來源：') + str(fac.get('data_source') or tr('Not supplied by the API', 'API 未提供')))
                        st.write(tr('API record verification date: ', 'API 紀錄查核日期：') + str(fac.get('verified_at') or fac.get('last_verified') or tr('Not supplied by the API', 'API 未提供')))
                        st.write(tr('Maps verification date: ', '地圖查核日期：') + str(fac.get('maps_verified_at') or tr('Not supplied by the API', 'API 未提供')))

                        st.write(tr('English name status: ', '英文名稱狀態：') + str(fac.get('english_name_status') or tr('Not provided', '未提供')))
                        st.write(tr('Coordinate source: ', '座標來源：') + str(fac.get('coordinate_provenance') or tr('Not provided', '未提供')))
                        st.write(tr('Maps verification: ', '地圖查核狀態：') + str(fac.get('maps_verification_status') or tr('Not provided', '未提供')))
                        if fac.get('source_url'):
                            st.write(tr('Supplemental directory source: ', '補充目錄來源：') + str(fac['source_url']))
                        st.write(tr('Supplemental directory check date: ', '補充目錄查核日期：') + str(fac.get('last_checked') or tr('Not provided', '未提供')))
                        st.caption(tr('Building coordinates and Maps searches may not identify the entrance. Missing phone, website and booking data are not inferred.',
                                      '建物座標及地圖搜尋不一定代表院所入口。未提供的電話、官網與掛號資料不會自行推測。'))
    with area_map:
        st.markdown('**' + tr('📍 Matching facilities map', '📍 相符院所位置地圖') + '**')
        valid = [point for point in positions.values() if point]
        if focus:
            focused = next(f for f in items if str(f['facility_id']) == focus)
            st.caption(focused.get('name_zh' if zh else 'name_en') or focused['name_zh'])
            st.map([positions[focus]], zoom=16, use_container_width=True)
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
        st.warning(tr('This reference area has no usable coordinates; search without location instead.',
                      '此地區缺少可用參考座標，請改用不定位搜尋。'))
        return {}
    st.info(tr(
        'Distances are approximate from a reference point in the selected district/area—not from your actual position or a verified entrance.',
        '距離是從所選行政區／地標內的參考點估算，並非您的實際位置或已查核的院所入口。',
    ))
    if selected_type == 'district' and place[4] < 4:
        st.caption(tr('Few verified address points exist in this district; estimates may be particularly imprecise.',
                      '此行政區通過檢核的地址座標較少，距離估算可能有較大誤差。'))
    return origin

def render_live_recommendations(st, tr, zh, selected):
    with st.container(border=True):
        st.subheader(tr('Healthcare matching how you feel', '依您的不適尋找醫療資源'))
        st.caption(tr('Research prototype: proposed department rules await professional review. Facility names and map verification are shown as supplied by the directory.',
                      '研究原型：科別對應規則尚待專業審查。院所名稱及地圖查核資訊依目錄紀錄顯示。'))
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
        remember = saved_widget(st, 'live_search', '')
        search = st.text_input(tr('Facility name or address (optional)', '院所名稱或地址（選填）'), key='live_search', on_change=remember)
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
        signature = (tuple(chosen), search, facility_type, mode, tuple(sorted(origin.items())))
        if st.session_state.get('live_signature') != signature:
            st.session_state.pop('live_response', None)
        def fetch_page(page):
            st.session_state.pop('live_response', None)
            try:
                with st.spinner(tr('Finding facilities…', '搜尋院所中…')):
                    result = api_call('/api/recommendations/query', {
                        'symptom_ids':chosen, 'lang':'zh' if zh else 'en',
                        'search':search, 'facility_type':facility_type,
                        'page':page, 'page_size':10, **origin})
                validate_recommendation_response(result, facility_type, page, 10)
                st.session_state.live_response = result
                st.session_state.live_signature = signature
            except APIContractError:
                st.error(tr(
                    'The API returned results that do not match the requested filter or result format. Please retry or contact the Navigo team.',
                    'API 回傳結果與篩選條件或資料格式不符，請重試或聯絡 Navigo 團隊。'))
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
        st.write(tr('Matched departments: ', '對應科別：') + ', '.join(
            d.get('name_zh' if zh else 'name_en', d.get('label', '')) for d in result.get('matched_departments', [])))
        st.caption(ranking_description(result, zh))
        st.caption(tr('Your timeline and current status are included in the communication card; they do not change these department rules or facility rankings.',
                      '症狀時間與目前狀況僅用於溝通小卡，不會改變科別規則或院所排序。'))
        if len(result.get('matched_departments', [])) > 1:
            st.info(tr('Your selections map to more than one department. Results can match different parts of your concerns; open “Why this facility?” to compare.',
                       '您的選項對應多個科別。各院所可能僅符合部分不適，請展開「為何顯示這間院所？」比較。'))
        kind_name = {
            'all': tr('facilities', '院所'),
            'hospital': tr('hospitals', '醫院'),
            'clinic': tr('clinics', '診所'),
        }.get(facility_type, tr('facilities', '院所'))
        if result['total']:
            st.caption(tr(
                f"{result['total']} matching {kind_name} · Page {result['page']} of {result['total_pages']}",
                f"共 {result['total']} 間相符{kind_name} · 第 {result['page']} / {result['total_pages']} 頁"))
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
