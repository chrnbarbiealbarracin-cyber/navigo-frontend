"""V19 integration boundary. No sample fallback and no local clinical rules."""
from navigo_live import (
    api_call, validate_symptom_catalog, validate_recommendation_response,
    build_recommendation_payload, area_request_parameters, card_details,
    verified_provider_care, group_facilities_on_page,
)

def catalog():
    return validate_symptom_catalog(api_call('/api/symptoms?lang=en'))

def recommendations(symptom_ids, *, zh=False, facility_type='all', page=1,
                    district=None, origin=None):
    allowed = {row['symptom_id'] for row in catalog()}
    ids = list(dict.fromkeys(symptom_ids))
    if not ids or not set(ids) <= allowed:
        raise ValueError('Select supported catalog symptoms')
    if facility_type not in ('all', 'clinic', 'hospital'):
        raise ValueError('Invalid facility type')
    params = dict(origin or {})
    if set(params) - {'origin_latitude', 'origin_longitude'}:
        raise ValueError('Invalid location fields')
    if bool('origin_latitude' in params) != bool('origin_longitude' in params):
        raise ValueError('Both coordinates are required')
    params = area_request_parameters('district', district, params)
    payload = build_recommendation_payload(ids, zh, facility_type, page, params)
    response = api_call('/api/recommendations/query', payload)
    validate_recommendation_response(response, facility_type, page, payload['page_size'],
                                     expected_district=district)
    return response
