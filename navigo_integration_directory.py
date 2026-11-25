"""Server-side adapter for the existing Navigo API. No sample fallback."""
from urllib.parse import urlencode
from navigo_live import api_call, validate_symptom_catalog, validate_recommendation_response, card_details
from navigo_location import KAOHSIUNG_DISTRICTS, valid_origin


def query_directory(request, mapping):
    lang = request.get('lang')
    kind = request.get('facility_type')
    district = request.get('district')
    page = request.get('page')
    if lang not in ('en', 'zh') or kind not in ('all', 'clinic', 'hospital'):
        raise ValueError('Invalid filters')
    if type(page) is not int or not 1 <= page <= 10000:
        raise ValueError('Invalid page')
    if district is not None and district not in KAOHSIUNG_DISTRICTS:
        raise ValueError('Unknown district')
    params = dict(lang=lang, facility_type=kind, page=page)
    if district:
        params['district'] = district
    origin = request.get('origin')
    if origin is not None:
        if not isinstance(origin, dict):
            raise ValueError('Invalid location')
        coords = valid_origin(origin.get('origin_latitude'), origin.get('origin_longitude'))
        if not coords:
            raise ValueError('Invalid location')
        params.update(coords)
    if request.get('mode') == 'family':
        data = api_call('/api/directory/family-medicine?' + urlencode(params))
        if not isinstance(data, dict):
            raise ValueError('Invalid directory')
        # The browse endpoint does not echo filters; verify returned rows directly.
        items = data.get('items')
        total = data.get('total')
        pages = data.get('total_pages')
        if not isinstance(items, list) or type(total) is not int or type(pages) is not int or total < 0 or pages != (total+24)//25 or len(items) > 25 or len(items) > total:
            raise ValueError('Invalid browse response')
        if any(not isinstance(x, dict) or not x.get('facility_id') or (district and x.get('district_zh') != district) or (kind != 'all' and x.get('facility_type') != kind) or not isinstance(x.get('all_listed_specialties'), list) for x in items):
            raise ValueError('Browse filter mismatch')
        if len({str(x['facility_id']) for x in items}) != len(items):
            raise ValueError('Duplicate facilities')
        data = dict(data, page=page, page_size=25, matched_departments=[])
    elif request.get('mode') == 'symptoms':
        raw = request.get('ids')
        if not isinstance(raw, list) or not raw or len(raw)>27 or any(not isinstance(x,str) or x not in mapping for x in raw):
            raise ValueError('Invalid symptoms')
        ids = list(dict.fromkeys(mapping[x] for x in raw))
        catalog = validate_symptom_catalog(api_call('/api/symptoms?lang=en'))
        if not set(ids) <= {x['symptom_id'] for x in catalog}:
            raise ValueError('Unsupported symptoms')
        params.update(symptom_ids=ids, page_size=10)
        data = api_call('/api/recommendations/query', params)
        validate_recommendation_response(data, kind, page, 10, expected_district=district)
        if set(data.get('selected_symptom_ids', [])) != set(ids):
            raise ValueError('Symptom echo mismatch')
    else:
        raise ValueError('Invalid directory mode')
    # Same exact-name/address enrichment used by the official frontend.
    data = dict(data)
    data['items'] = [card_details(row) for row in data['items']]
    # Do not send exact user location back to the browser in the response.
    data.pop('distance_origin', None)
    data['supplementary_items'] = supplementary_items(request, data, params)
    return data


# Supplementary records are not official ranked API matches. Their evidence and
# registration status must remain distinct. No synthetic NHIA identifiers.
def supplementary_items(request, result, params):
    if request['page'] != 1 or request['facility_type'] not in ('all', 'clinic'):
        return []
    from navigo_nhia_new_clinics import filter_nhia_new_clinics, maps_link as nhia_map
    from navigo_extra_clinics import eligible_extra_clinics, clinic_maps_url as extra_map
    from navigo_other_current_clinics import browse_other_active_clinics, maps_link as other_map
    from navigo_public_operating_clinics import browse_public_operating_clinics, clinic_maps_url as operating_map
    district = request.get('district')
    ids = set(result.get('selected_symptom_ids') or [])
    family = request.get('mode') == 'family'
    context = dict(result, facility_type=request['facility_type'], selected_district_zh=district)
    rows = []
    def add(fid, en, zh, area, address, phone, maps, care_en, care_zh, source, status_en, status_zh):
        if district is not None and district != area:
            return
        rows.append(dict(facility_id=fid, name_en=en, name_zh=zh, district_zh=area,
                         address_zh=address, phone=phone, maps_url=maps,
                         care_en=care_en, care_zh=care_zh, source_url=source,
                         status_en=status_en, status_zh=status_zh))
    if family or ids.intersection({'fever','cough','headache','dizziness','abdominal_pain'}):
        add(None, 'Good Shepherd Clinic', 'Good Shepherd Clinic', '楠梓區',
            '高雄市楠梓區德賢路530巷11號', None,
            'https://maps.app.goo.gl/xwnpGFJk2xUuaaX78', 'Family Medicine (reported storefront signage)',
            '家醫科（據回報之店面招牌）', 'https://maps.app.goo.gl/xwnpGFJk2xUuaaX78',
            'NHIA registration unconfirmed; signage reported by project user, not independently verified. Confirm services before visiting.',
            '健保登記未確認；招牌資訊由專案使用者回報，尚未獨立查證。就醫前請確認服務。')
        add('3507310217', 'Xingmei Clinic (Shinmay)', '杏美診所', '楠梓區',
            '高雄市楠梓區德祥路149號1樓', '07-3645599',
            'https://maps.app.goo.gl/s2fqs2947cUevKqs7', 'Published Family Medicine / general outpatient care',
            '公開資料列有家醫科／一般門診', 'https://ppi.tw/clinic/3507310217',
            'NHIA-listed: General/Unspecified (00). Published care does not guarantee current service.',
            '健保登記：不分科（00）。公開服務資訊不保證目前可提供服務。')
    if not family:
        for c in filter_nhia_new_clinics(context):
            add(c['facility_id'], c['name_zh'], c['name_zh'], c['district_zh'], c['address_zh'], c.get('phone'), nhia_map(c),
                c['department_en'], c['department_zh'], c['evidence_url'], 'Additional NHIA directory record; confirm current services.', '補充健保名錄資料；請確認目前服務。')
        for c in eligible_extra_clinics(context):
            add(c['facility_id'], c['name_en'], c['name_zh'], c['district_zh'], c['address_zh'], c.get('phone'), extra_map(c),
                c['focus_en'], c['focus_zh'], c['evidence_urls'][0], 'Additional published listing; registered specialty not confirmed.', '補充公開名錄；登記科別未確認。')
        # Browse-only records must never be presented as symptom matches.
        for c in browse_other_active_clinics(context):
            add(c['id'], c['name'], c['name'], c['district'], c['address'], None, other_map(c), c['care'], c['care_zh'], c['source'],
                'Browse only — not matched to your symptoms.', '僅供瀏覽，非症狀推薦。')
        for c in browse_public_operating_clinics(context):
            add(c['facility_id'], c['name_en'], c['name_zh'], c['district_zh'], c['address_zh'], c.get('phone'), operating_map(c), c['care_en'], c['care_zh'], c['evidence_url'],
                'Browse only — not matched to your symptoms; current NHI contract unconfirmed.', '僅供瀏覽，非症狀推薦；目前健保特約未確認。')
    seen = {str(c['facility_id']) for c in result['items']}
    output = []
    for row in rows:
        fid = row['facility_id']
        if fid and fid in seen:
            continue
        if fid and not family:
            # Check the full ranked set by exact identifier, not just page 1.
            probe = dict(params, page=1, page_size=10, search=fid,
                         symptom_ids=list(ids))
            try:
                check = api_call('/api/recommendations/query', probe)
                validate_recommendation_response(check, params['facility_type'], 1, 10, expected_district=district)
                if any(str(c.get('facility_id')) == fid for c in check['items']):
                    continue
            except Exception:
                # Fail closed on uncertain duplicate status; keep ranked data usable.
                continue
        if fid:
            seen.add(fid)
        output.append(row)
    return output
