"""Deterministic soil-test interpretation.

Thresholds follow the Soil Health Card critical limits published by ICAR-Indian
Institute of Soil Science (Harit Dhara 4(1), Jan-Jun 2021, "Soil Health Card: A
step towards sustainable agriculture", Table 1). The LLM never classifies soil;
it may only explain these results.
"""
from __future__ import annotations

SOURCE = {
    "title": "Soil Health Card: A step towards sustainable agriculture (Table 1: Parameters in Soil Health Cards and their critical limits)",
    "publisher": "ICAR-Indian Institute of Soil Science, Harit Dhara 4(1), 2021",
    "url": "https://iiss.icar.gov.in/eMagazine/v4i1/12.pdf",
}

# (low_upper_exclusive, high_lower_exclusive)
NUTRIENT_LIMITS = {
    "nitrogen_kg_ha": (280.0, 560.0),
    "phosphorus_kg_ha": (10.0, 25.0),
    "potassium_kg_ha": (120.0, 280.0),
    "organic_carbon_pct": (0.50, 0.75),
}

VALID_RANGES = {
    "ph": (0.0, 14.0),
    "nitrogen_kg_ha": (0.0, 5000.0),
    "phosphorus_kg_ha": (0.0, 1000.0),
    "potassium_kg_ha": (0.0, 5000.0),
    "organic_carbon_pct": (0.0, 20.0),
    "ec_ds_m": (0.0, 100.0),
}

LABELS = {
    "ph": "Soil pH",
    "nitrogen_kg_ha": "Available nitrogen (kg/ha)",
    "phosphorus_kg_ha": "Available phosphorus (kg/ha)",
    "potassium_kg_ha": "Available potassium (kg/ha)",
    "organic_carbon_pct": "Organic carbon (%)",
    "ec_ds_m": "Electrical conductivity (dS/m)",
}


class SoilValidationError(ValueError):
    pass


def validate_measurements(values: dict) -> None:
    for key, (lo, hi) in VALID_RANGES.items():
        v = values.get(key)
        if v is None:
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError) as exc:
            raise SoilValidationError(f"{LABELS[key]} must be a number") from exc
        if not lo <= fv <= hi:
            raise SoilValidationError(f"{LABELS[key]} must be between {lo} and {hi}")


def classify_ph(ph: float) -> str:
    if ph < 6.5:
        return "acidic"
    if ph <= 7.0:
        return "neutral"
    return "alkaline"


def classify_nutrient(key: str, value: float) -> str:
    low, high = NUTRIENT_LIMITS[key]
    if value < low:
        return "low"
    if value <= high:
        return "medium"
    return "high"


def classify_ec(ec: float) -> str:
    return "normal" if ec < 4.0 else "saline"


def interpret(values: dict, crop_ph_range: tuple[float | None, float | None] | None = None) -> dict:
    """Return a structured interpretation. Missing values are reported as "Not provided"."""
    validate_measurements(values)
    results: list[dict] = []
    missing: list[str] = []
    flags: list[dict] = []

    for key in ["ph", "nitrogen_kg_ha", "phosphorus_kg_ha", "potassium_kg_ha", "organic_carbon_pct", "ec_ds_m"]:
        v = values.get(key)
        if v is None:
            missing.append(LABELS[key])
            results.append({"parameter": key, "label": LABELS[key], "value": None, "status": "Not provided"})
            continue
        v = float(v)
        if key == "ph":
            status = classify_ph(v)
        elif key == "ec_ds_m":
            status = classify_ec(v)
        else:
            status = classify_nutrient(key, v)
        results.append({"parameter": key, "label": LABELS[key], "value": v, "status": status})
        if status in {"low", "saline"}:
            flags.append({"parameter": key, "status": status, "label": LABELS[key]})

    crop_ph = None
    if crop_ph_range and values.get("ph") is not None and None not in crop_ph_range:
        lo, hi = crop_ph_range
        ph = float(values["ph"])
        crop_ph = {
            "crop_range": [lo, hi],
            "within_range": lo <= ph <= hi,
            "difference": round(ph - hi, 2) if ph > hi else round(ph - lo, 2) if ph < lo else 0.0,
        }
        if not crop_ph["within_range"]:
            flags.append({"parameter": "ph", "status": "outside_crop_range", "label": "pH outside the crop's recorded range"})

    return {
        "results": results,
        "flags": flags,
        "missing": missing,
        "crop_ph_check": crop_ph,
        "method": "Rule-based classification using published Soil Health Card critical limits.",
        "source": SOURCE,
    }
