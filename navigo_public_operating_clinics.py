"""Evidence-backed Kaohsiung clinics omitted by the 2026-10 NHIA snapshot.

These historical NHIA IDs were in a past-contract/end-date review batch, but
independent public/provider sources still list their original clinic identity
and location. An old NHI end date is NOT a verified physical closure. Equally,
a third-party current listing is NOT proof of a valid NHI reimbursement contract.

Safety: Browse only. No symptom-to-department classification, no clinical
recommendation, no map-distance sorting. Always call the clinic to confirm.
Reviewed: 2026-11-23.
"""
from urllib.parse import urlencode

EVIDENCE_REVIEWED_ON = "2026-11-23"

PUBLIC_OPERATING_CLINICS = (
    {
        "facility_id": "3507301763", "name_zh": "常安診所",
        "name_en": "Chang An Clinic", "district_zh": "左營區",
        "address_zh": "高雄市左營區立大路175號1樓",
        "phone": "07-3503551",
        "care_en": "Internal medicine and general outpatient consultations (provider-advertised)",
        "care_zh": "內科及一般門診（院所對外公告）",
        "evidence_url": "https://www.changan-clinic.com/",
        "directory_url": "https://ppi.tw/clinic/3507301763",
    },
    {
        "facility_id": "3507321881", "name_zh": "主恩復健科診所",
        "name_en": "Zhu En Rehabilitation Clinic (romanized)",
        "district_zh": "三民區",
        "address_zh": "高雄市三民區天祥一路199號1-2樓",
        "phone": "07-3101090",
        "care_en": "Rehabilitation outpatient consultations and published therapy services",
        "care_zh": "復健科門診及公開資料所列復健治療服務",
        "evidence_url": "https://psync.com.tw/clinics/3507321881",
        "directory_url": "https://dr.twincn.com/%E8%A8%BA%E6%89%80-%E4%B8%BB%E6%81%A9%E5%BE%A9%E5%81%A5%E7%A7%91%E8%A8%BA%E6%89%80-3507321881",
    },
    {
        "facility_id": "3507011353", "name_zh": "藝群鳳山診所",
        "name_en": "E-Champ Fengshan Clinic",
        "district_zh": "鳳山區",
        "address_zh": "高雄市鳳山區自強二路198號1-2樓",
        "phone": "07-7681118",
        "care_en": "Medical aesthetics and cosmetic skin-related procedures (not general dermatology)",
        "care_zh": "醫學美容及皮膚相關醫美療程（非一般皮膚科保證）",
        "evidence_url": "https://www.e-champ.com.tw/about.php?arg=ourKcZtdjn5EMfpXQgcPDYM7l3o",
        "directory_url": "https://ma.olc.tw/institution/3507011353/",
    },
    {
        "facility_id": "3507350435", "name_zh": "保順診所",
        "name_en": "Bao Shun Clinic (romanized)",
        "district_zh": "苓雅區",
        "address_zh": "高雄市苓雅區成功一路145號1-5樓",
        "phone": "07-2695856",
        "care_en": "General outpatient consultations and hemodialysis (public medical directory)",
        "care_zh": "一般門診及血液透析（公開醫療目錄資訊）",
        "evidence_url": "https://ppi.tw/clinic/3507350435",
        "directory_url": "https://kb.commonhealth.com.tw/hospitals/26041.html",
    },
)


def browse_public_operating_clinics(result):
    """Respect clinic-only and exact district filters; never filter by symptoms."""
    if result.get("facility_type") not in ("all", "clinic"):
        return []
    district = result.get("selected_district_zh")
    return [clinic for clinic in PUBLIC_OPERATING_CLINICS
            if district is None or clinic["district_zh"] == district]


def clinic_maps_url(clinic):
    return "https://www.google.com/maps/search/?" + urlencode({
        "api": "1", "query": clinic["name_zh"] + " " + clinic["address_zh"],
    })
