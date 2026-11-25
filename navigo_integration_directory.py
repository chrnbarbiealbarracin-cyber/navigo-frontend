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
    return data
