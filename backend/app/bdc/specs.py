"""Versioned reviewed facts, not a claim of FCC portal acceptance.

Source bodies are not copied. Headers/rule facts are pinned independently of the
filing review. Never infer that an older Help Center article overrides a new rule.
"""

from datetime import date
from decimal import Decimal

SOURCES = {
    "locations": "https://help.bdc.fcc.gov/hc/en-us/articles/5291539645339-How-to-Format-Fixed-Broadband-Availability-Location-Lists",
    "polygons": "https://help.bdc.fcc.gov/hc/en-us/articles/5291395792283-How-to-Format-Fixed-Broadband-Availability-Polygons",
    "subscriptions": "https://help.bdc.fcc.gov/hc/en-us/articles/5296902403867-How-to-Format-Fixed-Broadband-Subscription-Data",
    "support": "https://help.bdc.fcc.gov/hc/en-us/articles/5300224195611-Fixed-Broadband-Supporting-Data",
    "wireless": "https://help.bdc.fcc.gov/hc/en-us/articles/5291309996699-Fixed-Wireless-Broadband-Supporting-Data",
    "buffer": "https://help.bdc.fcc.gov/hc/en-us/articles/5291544572059-Maximum-Buffer-Requirements-for-Wireline-Fixed-Availability-Data",
    "certification": "https://help.bdc.fcc.gov/hc/en-us/articles/7332045373595-BDC-Certification-Requirements",
    "fabric_access": "https://help.bdc.fcc.gov/hc/en-us/articles/10419121200923-How-Entities-Can-Access-the-Location-Fabric",
    "fabric_matching": "https://help.bdc.fcc.gov/hc/en-us/articles/48535890138907-How-to-Align-Your-Location-Data-to-the-Broadband-Serviceable-Location-Fabric",
    "challenge": "https://help.bdc.fcc.gov/hc/en-us/articles/11296823221403-How-Providers-Should-Respond-to-Fixed-Availability-Challenges",
    "calendar": "https://help.bdc.fcc.gov/hc/en-us/articles/7682769466395-Broadband-Data-Collection-BDC-FAQs",
    "2026_notice": "https://docs.fcc.gov/public/attachments/DA-26-630A1.pdf",
    "2026_order": "https://www.govinfo.gov/content/pkg/FR-2026-06-24/pdf/2026-12766.pdf",
    "2026_erratum_official_pdf": "https://www.govinfo.gov/content/pkg/FR-2026-09-03/pdf/2026-18033.pdf",
    "2026_erratum": "https://www.federalregister.gov/documents/2026/09/03/2026-18033/establishing-the-digital-opportunity-data-collection-modernizing-the-fcc-form-477-data-program",
    "geometry": "https://www.geopackage.org/spec131/index.html",
    "shapefile": "https://www.esri.com/content/dam/esrisites/sitecore-archive/Files/Pdfs/library/whitepapers/pdfs/shapefile.pdf",
}
LOCATION_HEADERS = [
    "provider_id",
    "brand_name",
    "location_id",
    "technology",
    "max_advertised_download_speed",
    "max_advertised_upload_speed",
    "low_latency",
    "business_residential_code",
]
POLYGON_HEADERS = [
    "providerid",
    "brandname",
    "technology",
    "maxdown",
    "maxup",
    "lowlatency",
    "bizrescode",
]
SUB_HEADERS = [
    "tract",
    "technology_code",
    "advertised_download_speed",
    "advertised_upload_speed",
    "total_connections",
    "consumer_connections",
]
TECHNOLOGIES = {
    0: "Other",
    10: "Copper",
    40: "Coax/HFC",
    50: "FTTP",
    60: "GSO satellite",
    61: "NGSO satellite",
    70: "Unlicensed fixed wireless",
    71: "Licensed fixed wireless",
    72: "Licensed-by-rule fixed wireless",
}
WIRELESS = {70, 71, 72}
RADIO_TECHNOLOGIES = {
    0,
    101,
    102,
    103,
    104,
    105,
    106,
    120,
    121,
    130,
    140,
    201,
    401,
    402,
    403,
    404,
    405,
    406,
    407,
    501,
    502,
    503,
}
SUPPORT_HEADERS = {
    "models": [
        "model_id",
        "tool_name",
        "tool_version",
        "tool_developer",
        "model_resolution",
        "receiver_height",
        "terrain_source",
        "terrain_vintage",
        "terrain_resolution",
        "clutter_source",
        "clutter_vintage",
        "clutter_resolution",
        "calibration_flag",
        "calibration_date",
        "calibration_process",
    ],
    "sites": [
        "site_id",
        "latitude",
        "longitude",
        "site_height",
        "model_id",
        "morphology",
    ],
    "carriers": [
        "site_id",
        "antenna_model",
        "technology",
        "downlink_link_budget_id",
        "uplink_link_budget_id",
        "downlink_carrier_aggregation_frequencies",
        "uplink_carrier_aggregation_frequencies",
    ],
    "budgets": [
        "link_budget_id",
        "link_direction",
        "technology",
        "duplex_scheme",
        "allocation_ratio",
        "morphology",
        "target_speed",
        "modulation_scheme",
        "antenna_configuration",
        "operational_frequency",
        "channel_bandwidth",
        "total_subcarriers",
        "subcarrier_spacing",
        "cell_load",
        "required_subcarriers",
        "required_sinr",
        "spectral_efficiency",
        "total_tx_power",
        "total_tx_losses",
        "tx_antenna_gain",
        "total_eirp",
        "eirp_per_subcarrier",
        "rx_antenna_gain",
        "total_rx_losses",
        "rx_noise_figure",
        "rx_sensitivity",
        "thermal_noise_power",
        "thermal_noise_power_per_subcarrier",
        "total_noise_power_per_subcarrier",
        "fading_std_deviation",
        "cell_edge_probability",
        "fade_margin",
        "penetration_margin",
        "other_losses",
        "other_gains",
        "total_margins",
        "mapl",
        "minimum_signal_strength",
    ],
    "clutter": [
        "category_number",
        "category_description",
        "constant_signal_loss",
        "variable_signal_loss",
        "model_id",
    ],
}
SPEC = {
    "version": "fcc-bdc-reviewed-2026-11-29-r2",
    "reviewed_on": "2026-11-29",
    "location_headers": LOCATION_HEADERS,
    "polygon_headers": POLYGON_HEADERS,
    "subscription_headers": SUB_HEADERS,
    "technologies": TECHNOLOGIES,
    "sources": SOURCES,
    "wireless_support_headers": SUPPORT_HEADERS,
    "wireless_radio_standard_codes": sorted(RADIO_TECHNOLOGIES),
    "wireless_duplex_codes": {"F": "FDD", "D": "TDD"},
    "service_provider_file_provider_id_nullable": True,
    "optional_calibration_fields": ["calibration_date", "calibration_process"],
    "low_latency": "95th percentile round trip <=100ms; operator evidence required",
    "standard_installation": "Within10 business days, no network-extension charge or delay; review actual feasibility",
    "fiber_max_route_feet": 196000,
    "maximum_drop_feet": 500,
    "wireless_parameters": {
        "receiver_height_m": [4, 7],
        "model_resolution_m_max": 100,
        "terrain_resolution_m_max": 100,
        "clutter_resolution_m_max": 100,
        "minimum_cell_load": 0.5,
        "minimum_cell_edge_probability": 0.75,
    },
    "certification": "Corporate officer and qualified engineer; qualification basis must be reviewed, not PE-only. No automatic certification.",
    "current_rule_change": "FCC26-33 effective2026-07-24 aligns subscriptions with mass-market broadband internet access; old >200kbps-only definition must not govern new periods.",
    "external_acceptance": "Target filing window, current schema/erratum, Fabric version/license, Census2020 tract registry and qualified signatories require operator verification. Internal validation is not FCC acceptance.",
    "unsupported_automation": [
        "FCC account access",
        "automatic certification/submission",
        "arbitrary radius coverage",
        "inferred carrier resale coverage",
    ],
}


def deadline(as_of):
    if (as_of.month, as_of.day) == (6, 30):
        return date(as_of.year, 9, 1)
    if (as_of.month, as_of.day) == (12, 31):
        return date(as_of.year + 1, 3, 1)
    raise ValueError("Use June30 or December31 snapshot")


def speed(value, subscription=False):
    d = Decimal(str(value))
    if not d.is_finite() or d < 0 or d > 1000000:
        raise ValueError("Invalid speed")
    if subscription:
        if d.as_tuple().exponent < -3 or (d > 10 and d != int(d)):
            raise ValueError("Review subscription speed precision; no silent rounding")
    elif d != int(d):
        raise ValueError(
            "Availability speeds must be integer FCC tiers; no silent rounding"
        )
    return d


def availability_tier(down, up):
    d, u = speed(down), speed(up)
    if not ((d == 0 and u == 0) or (d == 10 and u == 1) or (d >= 25 and u >= 3)):
        raise ValueError("Invalid paired FCC availability tier")
    return int(d), int(u)


def distinct_br(category_a, down_a, up_a, category_b, down_b, up_b):
    return {category_a, category_b} == {"B", "R"} and (
        Decimal(str(down_a)),
        Decimal(str(up_a)),
    ) != (Decimal(str(down_b)), Decimal(str(up_b)))
