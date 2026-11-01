
# =====================================================
# NAVIGO STEP 15D.2.3
# Healthcare Facility Directory Data
#
# Pilot area: Kaohsiung
# No SQL connections or database writes
#
# Google Maps:
# Chang Gung place link supplied by project developer.
# Other facilities use name-and-address Maps search.
# =====================================================

FACILITIES = [
    {
        "facility_id": "KMUH",
        "name_en": (
            "Kaohsiung Medical University "
            "Chung-Ho Memorial Hospital"
        ),
        "name_zh": "高雄醫學大學附設中和紀念醫院",
        "district_en": "Sanmin",
        "district_zh": "三民區",
        "address_zh": "高雄市三民區自由一路100號",
        "phone": "07-3121101",
        "website_url": "https://www.kmuh.org.tw/",
        "registration_url": (
            "https://www.kmuh.org.tw/"
            "Web/WebRegistration/Registration/Index"
        ),
        "maps_place_url": None,
        "source_url": "https://www.kmuh.org.tw/",
        "last_checked": "2026-10-27",
    },
    {
        "facility_id": "KCGMH",
        "name_en": (
            "Kaohsiung Chang Gung Memorial Hospital"
        ),
        "name_zh": "高雄長庚紀念醫院",
        "district_en": "Niaosong",
        "district_zh": "鳥松區",
        "address_zh": "高雄市鳥松區大埤路123號",
        "phone": "07-7317123",
        "website_url": "https://www.cgmh.org.tw/",
        "registration_url": None,
        "maps_place_url": (
            "https://maps.app.goo.gl/iMoh3M3kCEy6QRSL8"
        ),
        "source_url": (
            "https://www.cgmh.org.tw/"
        ),
        "last_checked": "2026-10-27",
    },
    {
        "facility_id": "KMUH_CITY",
        "name_en": (
            "Kaohsiung Municipal United Hospital"
        ),
        "name_zh": "高雄市立聯合醫院",
        "district_en": "Gushan",
        "district_zh": "鼓山區",
        "address_zh": "高雄市鼓山區中華一路976號",
        "phone": "07-5552565",
        "website_url": "https://www.kmuh.gov.tw/",
        "registration_url": None,
        "maps_place_url": None,
        "source_url": "https://www.kmuh.gov.tw/",
        "last_checked": "2026-10-27",
    },
]


def get_facilities():
    """Return copies of all facility records."""
    return [facility.copy() for facility in FACILITIES]


def get_facility_details(facility_id):
    """Find a facility by ID."""
    for facility in FACILITIES:
        if facility["facility_id"] == facility_id:
            return facility.copy()
    return None


def search_facilities(search_text=""):
    """Search English/Chinese names, addresses and districts."""

    query = search_text.strip().casefold()

    if not query:
        return get_facilities()

    matches = []

    for facility in FACILITIES:
        searchable = " ".join([
            facility["name_en"],
            facility["name_zh"],
            facility["district_en"],
            facility["district_zh"],
            facility["address_zh"],
        ]).casefold()

        if query in searchable:
            matches.append(facility.copy())

    return matches
