"""Four additional Kaohsiung medical clinics reconciled to Nov 23 2026 official NHIA daily files.

No modification of 2,947 baseline. Registered departments are official 2026
NHIA snapshot, but staffing, live opening hours and consultations are NOT guaranteed.
"""
from urllib.parse import urlencode

MASTER_URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D2100G-001"
DEPARTMENT_URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D2100C-001"
AS_OF = "2026-11-23"

NHIA_NEW_CLINICS = (
    {
        "facility_id": "3507050145", "name_zh": "興禾診所",
        "district_zh": "林園區", "address_zh": "高雄市林園區田厝路83號1樓",
        "phone": "07-6413399", "department_code": "01",
        "department_en": "Family Medicine", "department_zh": "家醫科",
        "symptoms": frozenset({"abdominal_pain", "cough", "dizziness", "fever", "headache"}),
        "evidence_url": "https://clinic-tw.tw/07-6413399/",
    },
    {
        "facility_id": "3707310257", "name_zh": "欣楠牙醫診所",
        "district_zh": "楠梓區", "address_zh": "高雄市楠梓區楠梓路24號1～2樓",
        "phone": "07-3522333", "department_code": "40",
        "department_en": "Dentistry", "department_zh": "牙科",
        "symptoms": frozenset({"toothache", "bleeding_gums"}),
        "evidence_url": "https://clinic.iwiki.tw/68206/",
    },
    {
        "facility_id": "3507100042", "name_zh": "杏明眼科診所",
        "district_zh": "鳥松區", "address_zh": "高雄市鳥松區本館路32之8號1樓及2樓",
        "phone": "07-3708698", "department_code": "10",
        "department_en": "Ophthalmology", "department_zh": "眼科",
        "symptoms": frozenset({"blurry_vision", "eye_redness"}),
        "evidence_url": "https://info.nhi.gov.tw/INAE1000/INAE1000HospDetail?id=3507100042",
    },
    {
        "facility_id": "3707300564", "name_zh": "１０１牙醫診所唐松廉",
        "district_zh": "左營區", "address_zh": "高雄市左營區埤子頭路19號1、2、3樓",
        "phone": "07-5850067", "department_code": "40",
        "department_en": "Dentistry", "department_zh": "牙科",
        "symptoms": frozenset({"toothache", "bleeding_gums"}),
        "evidence_url": "https://info.nhi.gov.tw/INAE1000/INAE1000HospDetail?id=3707300564",
    },
)


def filter_nhia_new_clinics(result):
    """Filter by the same public symptom, district, type conditions as the main API."""
    if result.get("facility_type") not in ("clinic", "all"):
        return []
    selected = set(result.get("selected_symptom_ids") or [])
    district = result.get("selected_district_zh")
    out = []
    for clinic in NHIA_NEW_CLINICS:
        if selected.isdisjoint(clinic["symptoms"]):
            continue
        if district and clinic["district_zh"] != district:
            continue
        out.append(clinic)
    return out


def maps_link(clinic):
    return "https://www.google.com/maps/search/?" + urlencode({
        "api": "1",
        "query": clinic["name_zh"] + " " + clinic["address_zh"],
    })
