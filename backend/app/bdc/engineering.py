"""FCC wireless supporting-table rules, source pinned in specs.SOURCES['wireless'].

Engineering radio standards are not fixed-availability technology codes. This
checks documented file semantics, not measurement truth or FCC acceptance.
"""

import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from .errors import ReviewError
from . import specs


def number(
    value,
    low=None,
    high=None,
    places=None,
    integer=False,
    optional=False,
    positive=False,
    negative=False,
):
    if value == "" and optional:
        return None
    pattern = r"-?\d+" if integer else r"-?(?:\d+(?:\.\d+)?|\.\d+)"
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ReviewError("Engineering numeric field has an invalid type")
    try:
        n = Decimal(value)
    except InvalidOperation:
        raise ReviewError("Invalid engineering decimal") from None
    if (
        not n.is_finite()
        or not math.isfinite(float(n))
        or (low is not None and n < Decimal(str(low)))
        or (high is not None and n > Decimal(str(high)))
        or (positive and n <= 0)
        or (negative and n >= 0)
    ):
        raise ReviewError(
            "Engineering numeric field is outside the documented FCC range"
        )
    if places is not None and n.as_tuple().exponent < -places:
        raise ReviewError(
            "Engineering precision exceeds the FCC specification; no silent rounding"
        )
    return n


def text(value, identifier=False):
    if (
        not isinstance(value, str)
        or not value.strip()
        or (identifier and len(value) >= 256)
    ):
        raise ReviewError("Required engineering text or identifier missing/too long")


def vintage(value, calibration=False):
    if calibration and not value:
        return
    pattern = r"\d{4}-\d{2}(?:-\d{2})?" if calibration else r"\d{4}(?:-\d{2}-\d{2})?"
    if not re.fullmatch(pattern, value):
        raise ReviewError("Invalid FCC engineering date precision")
    try:
        date.fromisoformat(
            value + ("-01-01" if len(value) == 4 else "-01" if len(value) == 7 else "")
        )
    except ValueError:
        raise ReviewError("Invalid engineering calendar date") from None


def radio(value):
    number(value, integer=True)
    if int(value) not in specs.RADIO_TECHNOLOGIES:
        raise ReviewError(
            "Use FCC engineering radio-standard codes, not availability technology codes"
        )


def validate_tables(rows):
    if any(not value for value in rows.values()):
        raise ReviewError("Supporting table empty")
    indexes = {
        k: {r[id]: r for r in rows[k]}
        for k, id in [
            ("models", "model_id"),
            ("sites", "site_id"),
            ("budgets", "link_budget_id"),
        ]
    }
    if any(len(indexes[k]) != len(rows[k]) for k in indexes):
        raise ReviewError("Duplicate engineering identities")
    for r in rows["models"]:
        text(r["model_id"], True)
        for k in [
            "tool_name",
            "tool_version",
            "tool_developer",
            "terrain_source",
            "clutter_source",
        ]:
            text(r[k])
        for k in ["model_resolution", "terrain_resolution", "clutter_resolution"]:
            number(r[k], high=100, positive=True, integer=True)
        number(r["receiver_height"], 4, 7, places=1)
        for k in ["terrain_vintage", "clutter_vintage"]:
            vintage(r[k])
        if r["calibration_flag"] != "1":
            raise ReviewError("FCC model real-world validation affirmation required")
        # FCC explicitly permits null calibration date and process. Affirmation
        # and independently approved evidence remain mandatory.
        vintage(r["calibration_date"], True)
    for r in rows["sites"]:
        text(r["site_id"], True)
        for k, limit in [("latitude", 90), ("longitude", 180)]:
            if not re.fullmatch(r"-?\d+\.\d{6,7}", r[k]):
                raise ReviewError(
                    "FCC base-station WGS84 coordinates require six or seven decimal places"
                )
            number(r[k], -limit, limit)
        number(r["site_height"], -100, 6500)
        number(r["morphology"], 0, 3, integer=True)
        if r["model_id"] not in indexes["models"]:
            raise ReviewError("Unknown propagation model")
    for r in rows["budgets"]:
        text(r["link_budget_id"], True)
        radio(r["technology"])
        if r["link_direction"] not in {"D", "U"} or r["duplex_scheme"] not in {
            "F",
            "D",
        }:
            raise ReviewError("Use documented direction and FDD/TDD codes")
        if r["allocation_ratio"] and not re.fullmatch(
            r"[1-9]\d*:[1-9]\d*", r["allocation_ratio"]
        ):
            raise ReviewError("Invalid downlink/uplink allocation ratio")
        if not re.fullmatch(r".+ [1-9]\d*/[1-9]\d*", r["modulation_scheme"]):
            raise ReviewError(
                "Modulation must include the documented positive coding fraction"
            )
        if not re.fullmatch(r"[1-9]\d*x[1-9]\d*", r["antenna_configuration"]):
            raise ReviewError("Invalid antenna configuration")
        number(r["morphology"], 0, 3, integer=True)
        number(r["target_speed"], 0, 10000, places=2)
        number(r["operational_frequency"], places=3, positive=True)
        number(r["channel_bandwidth"], high=1000, places=2, positive=True)
        total = number(
            r["total_subcarriers"], integer=True, optional=True, positive=True
        )
        number(r["subcarrier_spacing"], 15, 10000, places=2, optional=True)
        required = number(r["required_subcarriers"], integer=True, positive=True)
        ranges = {
            "cell_load": (0.5, 1),
            "required_sinr": (-20, 50),
            "total_tx_losses": (0, 10),
            "tx_antenna_gain": (-20, 40),
            "total_eirp": (0, 80),
            "rx_antenna_gain": (-20, 40),
            "total_rx_losses": (0, 10),
            "rx_noise_figure": (0, None),
            "cell_edge_probability": (0.75, 1),
            "total_margins": (0, None),
        }
        for key, (low, high) in ranges.items():
            number(r[key], low, high, places=2)
        for key in [
            "spectral_efficiency",
            "total_tx_power",
            "fading_std_deviation",
            "fade_margin",
            "mapl",
        ]:
            number(r[key], places=2, positive=True)
        for key in [
            "rx_sensitivity",
            "thermal_noise_power",
            "thermal_noise_power_per_subcarrier",
            "total_noise_power_per_subcarrier",
            "minimum_signal_strength",
        ]:
            number(r[key], places=2, negative=True)
        for key in ["penetration_margin", "other_losses", "other_gains"]:
            number(r[key], 0, places=2, optional=True)
        eirp = number(r["total_eirp"])
        per = number(r["eirp_per_subcarrier"], places=2)
        n = total if r["link_direction"] == "D" else required
        bound = (
            float(eirp)
            if n is None
            else min(float(eirp), float(eirp) - 10 * math.log10(float(n)) + 3)
        )
        if float(per) > bound + 1e-9:
            raise ReviewError("EIRP per subcarrier exceeds the FCC directional limit")
    for r in rows["carriers"]:
        text(r["antenna_model"])
        radio(r["technology"])
        if r["site_id"] not in indexes["sites"]:
            raise ReviewError("Unknown base station")
        for key, direction in [
            ("downlink_link_budget_id", "D"),
            ("uplink_link_budget_id", "U"),
        ]:
            b = indexes["budgets"].get(r[key])
            if (
                not b
                or b["link_direction"] != direction
                or int(b["technology"]) != int(r["technology"])
            ):
                raise ReviewError(
                    "Carrier/link-budget direction or radio-standard mismatch"
                )
        for key in [
            "downlink_carrier_aggregation_frequencies",
            "uplink_carrier_aggregation_frequencies",
        ]:
            if r[key]:
                if any(c.isspace() for c in r[key]):
                    raise ReviewError(
                        "Carrier aggregation frequency list cannot contain spaces"
                    )
                for f in r[key].split(","):
                    number(f, positive=True)
    seen = set()
    for r in rows["clutter"]:
        category = number(r["category_number"], 0, integer=True)
        text(r["category_description"], True)
        if r["model_id"] not in indexes["models"]:
            raise ReviewError("Unknown clutter propagation model")
        pair = (r["model_id"], category)
        if pair in seen:
            raise ReviewError("Duplicate clutter category in one model")
        seen.add(pair)
        a = number(r["constant_signal_loss"], 0, places=1, optional=True)
        b = number(r["variable_signal_loss"], 0, places=1, optional=True)
        if a is None and b is None:
            raise ReviewError("At least one documented clutter loss is required")
    return rows
