"""
Rwanda administrative reference data used for location fields.

DISTRICT_CENTERS holds approximate centre points of each district.
They are used ONLY as a fallback when a customer gives a district
instead of a GPS position. Values are approximate and not survey data.
"""
from django.db import models

PROVINCE_KIGALI = "Kigali City"
PROVINCE_NORTH = "Northern"
PROVINCE_SOUTH = "Southern"
PROVINCE_EAST = "Eastern"
PROVINCE_WEST = "Western"

PROVINCE_CHOICES = (
    (PROVINCE_KIGALI, "Kigali City"),
    (PROVINCE_NORTH, "Northern Province"),
    (PROVINCE_SOUTH, "Southern Province"),
    (PROVINCE_EAST, "Eastern Province"),
    (PROVINCE_WEST, "Western Province"),
)

# district name -> province name
DISTRICT_PROVINCE = {
    # Kigali City
    "Gasabo": PROVINCE_KIGALI,
    "Kicukiro": PROVINCE_KIGALI,
    "Nyarugenge": PROVINCE_KIGALI,
    # Northern
    "Burera": PROVINCE_NORTH,
    "Gakenke": PROVINCE_NORTH,
    "Gicumbi": PROVINCE_NORTH,
    "Musanze": PROVINCE_NORTH,
    "Rulindo": PROVINCE_NORTH,
    # Southern
    "Gisagara": PROVINCE_SOUTH,
    "Huye": PROVINCE_SOUTH,
    "Kamonyi": PROVINCE_SOUTH,
    "Muhanga": PROVINCE_SOUTH,
    "Nyamagabe": PROVINCE_SOUTH,
    "Nyanza": PROVINCE_SOUTH,
    "Nyaruguru": PROVINCE_SOUTH,
    "Ruhango": PROVINCE_SOUTH,
    # Eastern
    "Bugesera": PROVINCE_EAST,
    "Gatsibo": PROVINCE_EAST,
    "Kayonza": PROVINCE_EAST,
    "Kirehe": PROVINCE_EAST,
    "Ngoma": PROVINCE_EAST,
    "Nyagatare": PROVINCE_EAST,
    "Rwamagana": PROVINCE_EAST,
    # Western
    "Karongi": PROVINCE_WEST,
    "Ngororero": PROVINCE_WEST,
    "Nyabihu": PROVINCE_WEST,
    "Nyamasheke": PROVINCE_WEST,
    "Rubavu": PROVINCE_WEST,
    "Rusizi": PROVINCE_WEST,
    "Rutsiro": PROVINCE_WEST,
}

PROVINCE_NAMES = [p[0] for p in PROVINCE_CHOICES]
DISTRICT_NAMES = sorted(DISTRICT_PROVINCE.keys())
DISTRICT_CHOICES = [(d, d) for d in DISTRICT_NAMES]

# Approximate centre coordinates: (latitude, longitude)
DISTRICT_CENTERS = {
    "Gasabo": (-1.9441, 30.0619),
    "Kicukiro": (-1.9706, 30.1044),
    "Nyarugenge": (-1.9536, 30.0606),
    "Burera": (-1.4667, 29.8833),
    "Gakenke": (-1.7000, 29.7833),
    "Gicumbi": (-1.5833, 30.1000),
    "Musanze": (-1.4998, 29.6349),
    "Rulindo": (-1.7500, 30.0500),
    "Gisagara": (-2.5500, 29.8333),
    "Huye": (-2.5967, 29.7394),
    "Kamonyi": (-2.0000, 29.9000),
    "Muhanga": (-2.0667, 29.7500),
    "Nyamagabe": (-2.4667, 29.4667),
    "Nyanza": (-2.3417, 29.7506),
    "Nyaruguru": (-2.6167, 29.5333),
    "Ruhango": (-2.1500, 29.7833),
    "Bugesera": (-2.2167, 30.2000),
    "Gatsibo": (-1.5833, 30.4000),
    "Kayonza": (-1.8833, 30.6167),
    "Kirehe": (-2.2833, 30.7167),
    "Ngoma": (-2.1833, 30.5000),
    "Nyagatare": (-1.3000, 30.3250),
    "Rwamagana": (-1.9486, 30.4347),
    "Karongi": (-2.0000, 29.3500),
    "Ngororero": (-1.9167, 29.6167),
    "Nyabihu": (-1.6500, 29.5000),
    "Nyamasheke": (-2.3500, 29.1500),
    "Rubavu": (-1.6789, 29.2597),
    "Rusizi": (-2.4833, 29.0000),
    "Rutsiro": (-1.9333, 29.3167),
}


def district_center(district_name):
    """Return (lat, lng) for a district, or None when unknown."""
    return DISTRICT_CENTERS.get(district_name)
