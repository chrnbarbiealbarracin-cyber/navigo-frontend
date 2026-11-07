"""Server-side API integration for the existing Navigo Streamlit dashboard."""
import json
import os
import math
import re
from html import escape
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from navigo_location import KAOHSIUNG_AREAS, KAOHSIUNG_DISTRICTS, browser_gps, gps_origin, valid_origin
import streamlit as streamlit_module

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
    return api_call('/api/symptoms?lang=en')['items']

def safe_link(value):
    if not isinstance(value, str):
        return None
    parsed = urlsplit(value)
    return value if parsed.scheme == 'https' and parsed.netloc and not parsed.username else None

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
    if not facility.get('distance_ranking_eligible'):
        return None
    try:
        lat, lon = float(facility['latitude']), float(facility['longitude'])
        if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            return {'lat': lat, 'lon': lon}
    except (TypeError, ValueError, KeyError):
        pass
    return None

def card_details(facility):
    """Use the API record, with exact-name supplemental data from the local directory."""
    details = dict(facility)
    details['address_zh'] = facility.get('official_address_zh') or facility.get('address_zh') or ''
    try:
        from facility_data import get_facilities
        matches = [f for f in get_facilities() if f.get('name_zh') == facility.get('name_zh')]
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
                # The registered name stays unchanged. A verified Maps name is
                # a separate listing label, never silently a replacement name.
                primary_name = fac.get('display_name') or fac.get('name_zh' if zh else 'name_en') or fac.get('name_zh', '')
                secondary_name = (fac.get('name_en_display') or fac.get('name_en') or '') if zh else fac.get('official_registered_name_zh') or fac.get('name_zh') or ''
                with st.container(border=True):
                    st.markdown(f'''<div class="facility-header-row">
                    <div class="facility-badge-num badge-green">{number}</div>
                    <div><div class="facility-name-main">{escape(primary_name)}</div>
                    <div class="facility-name-sub">{escape(secondary_name)}</div>{tag_html}</div></div>
                    <div class="facility-meta">📍 {escape(fac['address_zh'])}</div>
                    <div class="facility-meta">☎️ {escape(fac.get('phone') or tr('Phone not provided', '未提供電話'))}</div>''', unsafe_allow_html=True)
                    # Google Maps business listing name differs from registered name.
                    maps_alias = (fac.get('google_maps_listing_name_zh') or '').strip()
                    if maps_alias and maps_alias != (fac.get('official_registered_name_zh') or fac.get('name_zh')):
                        st.caption(tr('Google Maps listing name: ', 'Google 地圖顯示名稱：') + maps_alias)
                        st.caption(tr(
                            'The registered name and Maps listing name may differ; the Maps listing does not verify current doctor hours.',
                            '政府登記名稱與地圖顯示名稱可能不同；地圖名稱不代表已確認當日醫師門診時間。'))
                    # Explain why a clinic whose name emphasizes one department
                    # (e.g. ENT) can legitimately appear for a different match.
                    specialty_key = 'name_zh' if zh else 'name_en'
                    matched_specialties = [
                        item.get(specialty_key) or item.get('name_zh') or ''
                        for item in fac.get('matched_specialties', [])
                    ]
                    other_specialties = [
                        item.get(specialty_key) or item.get('name_zh') or ''
                        for item in fac.get('other_listed_specialties', [])
                    ]
                    # Old backend compatibility: matched departments are still
                    # shown rather than silently dropping specialty information.
                    if not matched_specialties:
                        matched_specialties = [name for name in tags if name and name != district]
                    if matched_specialties:
                        st.caption(tr('Matched listed specialty: ', '相符的收錄科別：') + ', '.join(matched_specialties))
                    if other_specialties:
                        visible = other_specialties[:4]
                        remaining = len(other_specialties) - len(visible)
                        addition = (f' (+{remaining} more)' if not zh else f'（另有 {remaining} 科）') if remaining else ''
                        st.caption(tr('Other directory specialties: ', '其他收錄科別：') + ', '.join(visible) + addition)
                        st.caption(tr(
                            'A clinic name may emphasize ENT or another specialty; verify the matched specialist’s consultation hours before visiting.',
                            '院所名稱可能強調耳鼻喉科或其他專科；就診前請先確認相符科別的醫師門診時間。'))
                    total_selected_concerns = len(result.get('selected_symptom_ids', []))
                    matched_concerns = len(fac.get('matched_symptom_ids', []))
                    if total_selected_concerns > 1 and matched_concerns < total_selected_concerns:
                        st.caption(tr(
                            f'Matches {matched_concerns} of {total_selected_concerns} selected concerns; the other concerns may need another department.',
                            f'符合所選 {total_selected_concerns} 項不適中的 {matched_concerns} 項；其他不適可能需要不同科別。'))
                    if fac.get('public_patient_access_needs_review'):
                        st.warning(tr(
                            'Public patient access is not verified for this institution. Confirm it accepts visitors before traveling.',
                            '此機構是否對一般民眾開放看診尚未查證，前往前請先確認。'))
                    if fac.get('english_name_status') in ('DRAFT_TRANSLITERATION_NEEDS_REVIEW', 'MANUAL_TRANSLATION_PROVISIONAL'):
                        st.caption(tr(
                            'English name is provisional; use the Chinese name when confirming the clinic.',
                            '英文名稱為暫譯；確認院所資訊時請以中文名稱為準。'))
                    distance = fac.get('distance_km')
                    if distance is not None:
                        st.caption(tr(f'Approx. {distance:.2f} km · straight-line distance', f'約 {distance:.2f} 公里 · 直線距離'))
                    elif result.get('distance_ranking_enabled'):
                        st.caption(tr('Distance unavailable', '無可用距離'))
                    a, b = st.columns(2)
                    destination = (fac.get('name_zh') or '') + ' ' + fac['address_zh']
                    directions = 'https://www.google.com/maps/dir/?' + urlencode({'api':'1', 'destination':destination})
                    a.link_button('➤ ' + tr('Get Directions', '取得導航路線'), directions, type='primary', use_container_width=True)
                    maps = safe_link(fac.get('maps_url'))
                    is_map_search = fac.get('maps_url_type') == 'NAME_BUILDING_SEARCH_UNVERIFIED'
                    maps_label = (tr('Search Google Maps', 'Google 地圖搜尋') if is_map_search
                                  else tr('Google Maps listing', 'Google 地圖地點'))
                    b.link_button('🗺️ ' + maps_label, maps or directions, use_container_width=True)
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
                        st.write(tr('English name status: ', '英文名稱狀態：') + str(fac.get('english_name_status') or tr('Not provided', '未提供')))
                        st.write(tr('Coordinate source: ', '座標來源：') + str(fac.get('coordinate_provenance') or tr('Not provided', '未提供')))
                        st.write(tr('Official registered name: ', '政府登記名稱：') + str(fac.get('official_registered_name_zh') or fac.get('name_zh') or ''))
                        st.write(tr('Maps listing name: ', '地圖顯示名稱：') + str(fac.get('google_maps_listing_name_zh') or tr('Not verified', '尚未查核')))
                        st.write(tr('Maps verification: ', '地圖查核狀態：') + str(fac.get('maps_verification_status') or tr('Not provided', '未提供')))
                        if fac.get('google_maps_listing_evidence_url'):
                            st.write(tr('Maps-name supporting evidence: ', '地圖名稱輔助來源：') + str(fac['google_maps_listing_evidence_url']))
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
    selected_type = st.radio(
        tr('Choose a district or an area', '選擇行政區或附近地標'),
        options=('district', 'landmark'),
        format_func=lambda v: {
            'district': tr('District (38 options)', '行政區（38 區）'),
            'landmark': tr('Nearby landmark (6 options)', '附近地標（6 處）'),
        }[v],
        key='live_manual_area_type', on_change=remember, horizontal=True,
    )
    options = KAOHSIUNG_DISTRICTS if selected_type == 'district' else KAOHSIUNG_AREAS
    widget_key = 'live_selected_district' if selected_type == 'district' else 'live_selected_landmark'
    remember = saved_widget(st, widget_key, None)
    selected = st.selectbox(
        tr('Select a Kaohsiung district', '選擇高雄市行政區') if selected_type == 'district' else
        tr('Select a nearby landmark', '選擇附近地標'),
        options=(None, *options.keys()),
        format_func=lambda key: tr('Select…', '請選擇…') if key is None else options[key][1 if zh else 0],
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
        st.caption(tr('Research prototype: proposed symptom rules, not a diagnosis. English names may be provisional. The three-hospital directory below is separate.',
                      '研究原型：症狀對應規則尚待專業審查，不代表診斷。英文院所名稱可能為暫譯。下方三間醫院為獨立目錄。'))
        ids, unmapped = selected_api_ids(st, selected)
        if unmapped:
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
        facility_type = st.radio(
            tr('Type of healthcare facility', '醫療院所類型'),
            options=('all', 'hospital', 'clinic'),
            format_func=lambda value: {
                'all': tr('All facilities', '全部院所'),
                'hospital': tr('Hospitals', '醫院'),
                'clinic': tr('Clinics', '診所'),
            }[value],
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
            mode = st.radio(
                tr('Distance search location', '距離搜尋位置'),
                options=('gps', 'area', 'off'),
                format_func=lambda value: {
                    'gps': tr('My location', '我的位置'),
                    'area': tr('Choose district / area', '選擇行政區／地標'),
                    'off': tr('No location', '不使用位置'),
                }[value],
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
                if result.get('facility_type') != facility_type:
                    raise RuntimeError('Facility type filtering is not yet supported by the deployed backend.')
                st.session_state.live_response = result
                st.session_state.live_signature = signature
            except RuntimeError:
                st.error(tr(
                    'The cloud backend needs the hospital/clinic filter update first. Please contact the Navigo team.',
                    '雲端後端尚未更新醫院／診所篩選功能，請聯絡 Navigo 團隊。'))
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
        kind_name = {
            'all': tr('facilities', '院所'),
            'hospital': tr('hospitals', '醫院'),
            'clinic': tr('clinics', '診所'),
        }.get(facility_type, tr('facilities', '院所'))
        st.caption(tr(
            f"{result['total']} matching {kind_name} · Page {result['page']} of {result['total_pages']}",
            f"共 {result['total']} 間相符{kind_name} · 第 {result['page']} / {result['total_pages']} 頁"))
        if not result.get('items'):
            st.info(tr('No matching facilities. Try different symptoms or search text.', '沒有相符院所，請調整症狀或搜尋文字。'))
        render_result_cards(st, tr, zh, result)
        before, after = st.columns(2)
        if before.button(tr('Previous', '上一頁'), disabled=result['page'] <= 1, key='live_prev'):
            fetch_page(result['page'] - 1)
            st.rerun()
        if after.button(tr('Next', '下一頁'), disabled=result['page'] >= result['total_pages'], key='live_next'):
            fetch_page(result['page'] + 1)
            st.rerun()
