"""Additional current NHIA medical institutions outside Navigo's physician-reviewed 27-rule departments.

These 8 are separate from:
- 2 extra public-listing clinics (3507040069, 3507350668)
- 4 newly linked facilities with official matching department code
- 2,947 October-source baseline
Clinics are browse-only; never claim they match selected symptoms.
"""
from urllib.parse import urlencode

AS_OF = "2026-11-23"
NHIA_MASTER_URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D2100G-001"

OTHER_CLINICS = (
    {"id":"3507291413","name":"湜昀診所","district":"鼓山區",
     "address":"高雄市鼓山區龍德路473號1樓",
     "care":"Internal Medicine (public directory; not department-joined)",
     "care_zh":"內科（公開目錄資訊，非本研究科別對應）",
     "source":"https://clinic-tw.tw/07-5867538/"},
    {"id":"3507291459","name":"秝禾診所","district":"鼓山區",
     "address":"高雄市鼓山區美明路9號1－2樓",
     "care":"Internal Medicine (public directory; not department-joined)",
     "care_zh":"內科（公開目錄資訊，非本研究科別對應）",
     "source":"https://clinic-tw.tw/07-5522070/"},
    {"id":"3507302528","name":"悅然健康美診所","district":"左營區",
     "address":"高雄市左營區博愛三路37號1、2樓",
     "care":"General outpatient / unspecified specialty (public directory)",
     "care_zh":"不分科／一般門診（公開目錄資訊）",
     "source":"https://clinic.iwiki.tw/68184/"},
    {"id":"3807010816","name":"天鴻中醫診所","district":"鳳山區",
     "address":"高雄市鳳山區華興街139號1樓",
     "care":"Traditional Chinese Medicine (not part of 27 rules)",
     "care_zh":"中醫一般科（不屬於 27 項既有症狀科別規則）",
     "source":"https://clinic.iwiki.tw/67762/"},
    {"id":"3807310231","name":"云初中醫診所","district":"楠梓區",
     "address":"高雄市楠梓區大學南路1183號1樓",
     "care":"Traditional Chinese Medicine (not part of 27 rules)",
     "care_zh":"中醫一般科（不屬於 27 項既有症狀科別規則）",
     "source":"https://clinic.iwiki.tw/67790/"},
    {"id":"3807320899","name":"大昌安成中醫診所","district":"三民區",
     "address":"高雄市三民區大昌二路101號1、2、3樓",
     "care":"Traditional Chinese Medicine (not part of 27 rules)",
     "care_zh":"中醫一般科（不屬於 27 項既有症狀科別規則）",
     "source":"https://clinic.iwiki.tw/67806/"},
    {"id":"3807320906","name":"春田中醫診所","district":"三民區",
     "address":"高雄市三民區天民路81號1樓",
     "care":"Traditional Chinese Medicine (not part of 27 rules)",
     "care_zh":"中醫一般科（不屬於 27 項既有症狀科別規則）",
     "source":"https://info.nhi.gov.tw/INAE1000/INAE1000HospDetail?id=3807320906"},
    {"id":"3807350600","name":"川禾中醫診所","district":"苓雅區",
     "address":"高雄市苓雅區五福一路24號1、2樓",
     "care":"Traditional Chinese Medicine (not part of 27 rules)",
     "care_zh":"中醫一般科（不屬於 27 項既有症狀科別規則）",
     "source":"https://clinic.iwiki.tw/67822/"},
)


def browse_other_active_clinics(result):
    if result.get("facility_type") not in ("all","clinic"):
        return []
    district=result.get("selected_district_zh")
    # Only the three non-TCM listings remain eligible for any future browsing.
    # Traditional Chinese Medicine is outside the 27 reviewed symptom rules.
    return [c for c in OTHER_CLINICS
            if not c["care"].startswith("Traditional Chinese Medicine")
            and (district is None or district == c["district"])]


def maps_link(clinic):
    return "https://www.google.com/maps/search/?" + urlencode({
        "api":"1", "query":clinic["name"]+" "+clinic["address"],
    })
