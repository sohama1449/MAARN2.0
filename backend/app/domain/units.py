"""Unit conversions used across the platform (pure Python, no framework imports)."""
from __future__ import annotations

AREA_TO_HECTARE: dict[str, float] = {
    "hectare": 1.0,
    "acre": 0.40468564224,
    # Guntha as used in Maharashtra/Karnataka land records: 40 guntha = 1 acre.
    "guntha": 0.40468564224 / 40,
}

MASS_TO_KG: dict[str, float] = {
    "kg": 1.0,
    "quintal": 100.0,
    "tonne": 1000.0,
}

AREA_UNITS = tuple(AREA_TO_HECTARE)
MASS_UNITS = tuple(MASS_TO_KG)


class UnitError(ValueError):
    pass


def to_hectares(value: float, unit: str) -> float:
    try:
        return float(value) * AREA_TO_HECTARE[unit]
    except KeyError as exc:
        raise UnitError(f"Unsupported area unit: {unit}") from exc


def to_acres(value: float, unit: str) -> float:
    return to_hectares(value, unit) / AREA_TO_HECTARE["acre"]


def convert_mass(value: float, from_unit: str, to_unit: str) -> float:
    if from_unit not in MASS_TO_KG or to_unit not in MASS_TO_KG:
        raise UnitError(f"Unsupported mass unit conversion: {from_unit} -> {to_unit}")
    return float(value) * MASS_TO_KG[from_unit] / MASS_TO_KG[to_unit]


def price_in_unit(price: float, price_unit: str, target_unit: str) -> float:
    """Convert a price quoted per ``price_unit`` into a price per ``target_unit``."""
    if price_unit not in MASS_TO_KG or target_unit not in MASS_TO_KG:
        raise UnitError(f"Unsupported price unit conversion: {price_unit} -> {target_unit}")
    return float(price) * MASS_TO_KG[target_unit] / MASS_TO_KG[price_unit]
