"""Evidence-linked, supplemental local clinic discovery.

These are real clinic listings missing from the October 2026 NHIA
facility-department join. They are NOT added to the 2,947 source facilities,
do NOT acquire an NHIA department code, and are NOT included in ranked
symptom-to-department results. They appear separately when relevant.
"""
from urllib.parse import urlencode

EXTRA_CLINICS = (
    {
        "facility_id": "3507350668",
        "name_zh": "維謙耳鼻喉科診所",
        "name_en": "Dr. Wayne's E.N.T. Clinic",
        "district_zh": "苓雅區",
        "address_zh": "高雄市苓雅區英明路199號1樓",
        "phone": "07-7276617",
        "focus_en": "ENT / ear, nose and throat consultations",
        "focus_zh": "耳鼻喉科相關門診",
        "services_en": "Ear, nose and throat complaints; published listings also mention vertigo and tinnitus care.",
        "services_zh": "耳、鼻、喉相關症狀；公開資料亦提及眩暈、耳鳴相關照護。",
        "symptoms": frozenset({"ear_pain", "sore_throat", "nasal_congestion"}),
        "listing_kind": "ADVERTISED_ENT_NOT_NHIA_CODE_CONFIRMED",
        "maps_place_id": "ChIJBZCMaMwFbjQRcp6g4jtCAC8",
        "evidence_urls": (
            "https://ppi.tw/clinic/3507350668",
            "https://www.mainpi.com/query?i=2421",
        ),
    },
    {
        "facility_id": "3507040069",
        "name_zh": "美滿診所",
        "name_en": "Meiman Clinic (romanized name)",
        "district_zh": "美濃區",
        "address_zh": "高雄市美濃區泰安路247號1樓",
        "phone": "07-6810432",
        "focus_en": "General outpatient consultations",
        "focus_zh": "一般門診診療",
        "services_en": "General outpatient services; public listings also record H. pylori stool-antigen testing.",
        "services_zh": "一般門診服務；公開資料亦列有幽門螺旋桿菌糞便抗原檢測。",
        "symptoms": frozenset({
            "fever", "cough", "headache", "dizziness", "abdominal_pain",
            "sore_throat", "nasal_congestion",
        }),
        "listing_kind": "GENERAL_OUTPATIENT_NOT_FAMILY_MEDICINE_NHIA_CONFIRMED",
        "maps_place_id": "ChIJvWsbbABBbjQRS0qjqz8uYg8",
        "evidence_urls": (
            "https://health.iyp.com.tw/facility/3507040069-%E7%BE%8E%E6%BB%BF%E8%A8%BA%E6%89%80",
            "https://www.medi-rank.com/clinics/20498-%E7%BE%8E%E6%BB%BF%E8%A8%BA%E6%89%80",
        ),
    },
)


def eligible_extra_clinics(result):
    """Pure filter: respect symptom, district and facility-type selections."""
    if result.get("facility_type") not in ("clinic", "all"):
        return []
    symptoms = set(result.get("selected_symptom_ids") or [])
    district = result.get("selected_district_zh")
    candidates = []
    for facility in EXTRA_CLINICS:
        if symptoms.isdisjoint(facility["symptoms"]):
            continue
        if district is not None and facility["district_zh"] != district:
            continue
        candidates.append(facility)
    return candidates


def clinic_maps_url(facility):
    """Use grounded provider name/address and the observed Google Maps place ID."""
    return "https://www.google.com/maps/search/?" + urlencode({
        "api": "1",
        "query": facility["name_zh"] + " " + facility["address_zh"],
        "query_place_id": facility["maps_place_id"],
    })
