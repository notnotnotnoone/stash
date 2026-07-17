"""Seed the DB with a large mock inventory dataset (250-500 items) for testing projection at scale.

This script exercises the UMAP projection path (100+ items) that the small demo_seed.py
never reaches. Deletes stash.db first and generates realistic inventory across 18 boxes
with diverse categories and intentional near-duplicate clusters.

Confidence values are deliberately varied: roughly half of attributes are >= 0.8
(embedded/searchable) and half < 0.8 (recorded but low-confidence, excluded from vectors).
This exercises the CONFIDENCE_GATE feature that is core to the app's design.
"""

from pathlib import Path

import stash.db as db

DB_FILE = Path(__file__).parent / "stash.db"

BOXES = [
    # Tools & Hardware (SHED)
    {
        "box_id": "SHED-01",
        "location": "shed, west wall shelf",
        "items": [
            {
                "name": "socket wrench set",
                "tags": [{"tag": "tools", "confidence": 0.95}, {"tag": "mechanics", "confidence": 0.85}],
                "attributes": [
                    {"key": "size", "value": "1/4 inch drive", "confidence": 0.88},
                    {"key": "count", "value": "28 pieces", "confidence": 0.75},
                    {"key": "brand", "value": "Craftsman", "confidence": 0.65},
                ],
                "quantity": 1,
            },
            {
                "name": "socket wrench set",
                "tags": [{"tag": "tools", "confidence": 0.95}, {"tag": "mechanics", "confidence": 0.85}],
                "attributes": [
                    {"key": "size", "value": "3/8 inch drive", "confidence": 0.90},
                    {"key": "count", "value": "35 pieces", "confidence": 0.80},
                    {"key": "brand", "value": "DeWalt", "confidence": 0.72},
                ],
                "quantity": 1,
            },
            {
                "name": "hammer",
                "tags": [{"tag": "tools", "confidence": 0.98}],
                "attributes": [
                    {"key": "type", "value": "claw hammer", "confidence": 0.95},
                    {"key": "weight", "value": "16 oz", "confidence": 0.70},
                    {"key": "color", "value": "blue", "confidence": 0.92},
                ],
                "quantity": 2,
            },
            {
                "name": "extension cord",
                "tags": [{"tag": "electronics", "confidence": 0.9}, {"tag": "tools", "confidence": 0.75}],
                "attributes": [
                    {"key": "length", "value": "50 feet", "confidence": 0.82},
                    {"key": "gauge", "value": "12 AWG", "confidence": 0.60},
                    {"key": "color", "value": "yellow", "confidence": 0.94},
                ],
                "quantity": 1,
            },
            {
                "name": "extension cord",
                "tags": [{"tag": "electronics", "confidence": 0.9}, {"tag": "tools", "confidence": 0.75}],
                "attributes": [
                    {"key": "length", "value": "100 feet", "confidence": 0.85},
                    {"key": "gauge", "value": "10 AWG", "confidence": 0.68},
                    {"key": "color", "value": "orange", "confidence": 0.91},
                ],
                "quantity": 1,
            },
            {
                "name": "cordless drill",
                "tags": [{"tag": "tools", "confidence": 0.96}, {"tag": "electronics", "confidence": 0.88}],
                "attributes": [
                    {"key": "brand", "value": "Makita", "confidence": 0.78},
                    {"key": "color", "value": "white", "confidence": 0.93},
                    {"key": "battery_voltage", "value": "18V", "confidence": 0.71},
                ],
                "quantity": 1,
                "confidence": "confirmed",
                "notes": "2 batteries included, one may need charging",
            },
            {
                "name": "drill bits set",
                "tags": [{"tag": "tools", "confidence": 0.92}],
                "attributes": [
                    {"key": "material", "value": "cobalt steel", "confidence": 0.73},
                    {"key": "count", "value": "50 pieces", "confidence": 0.81},
                ],
                "quantity": 2,
            },
            {
                "name": "screwdriver set",
                "tags": [{"tag": "tools", "confidence": 0.97}],
                "attributes": [
                    {"key": "types", "value": "Phillips and flathead", "confidence": 0.94},
                    {"key": "count", "value": "25 pieces", "confidence": 0.77},
                    {"key": "color", "value": "black handles", "confidence": 0.88},
                ],
                "quantity": 1,
            },
            {
                "name": "adjustable wrench",
                "tags": [{"tag": "tools", "confidence": 0.95}],
                "attributes": [
                    {"key": "size", "value": "12 inch", "confidence": 0.87},
                    {"key": "material", "value": "chrome", "confidence": 0.62},
                ],
                "quantity": 3,
            },
            {
                "name": "measuring tape",
                "tags": [{"tag": "tools", "confidence": 0.94}],
                "attributes": [
                    {"key": "length", "value": "50 feet", "confidence": 0.86},
                    {"key": "color", "value": "yellow", "confidence": 0.90},
                ],
                "quantity": 2,
            },
            {
                "name": "level",
                "tags": [{"tag": "tools", "confidence": 0.93}],
                "attributes": [
                    {"key": "length", "value": "36 inches", "confidence": 0.79},
                    {"key": "type", "value": "spirit level", "confidence": 0.69},
                    {"key": "color", "value": "yellow", "confidence": 0.91},
                ],
                "quantity": 1,
            },
            {
                "name": "pliers set",
                "tags": [{"tag": "tools", "confidence": 0.94}],
                "attributes": [
                    {"key": "types", "value": "various grips", "confidence": 0.76},
                    {"key": "count", "value": "6 pieces", "confidence": 0.83},
                ],
                "quantity": 1,
            },
            {
                "name": "box of screws",
                "tags": [{"tag": "tools", "confidence": 0.88}, {"tag": "hardware", "confidence": 0.92}],
                "attributes": [
                    {"key": "size", "value": "assorted", "confidence": 0.65},
                    {"key": "material", "value": "stainless steel", "confidence": 0.72},
                ],
                "quantity": 3,
            },
            {
                "name": "pipe wrench",
                "tags": [{"tag": "tools", "confidence": 0.93}],
                "attributes": [
                    {"key": "size", "value": "10 inch", "confidence": 0.80},
                    {"key": "material", "value": "steel", "confidence": 0.81},
                ],
                "quantity": 1,
            },
            {
                "name": "clamp",
                "tags": [{"tag": "tools", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "C-clamp", "confidence": 0.77},
                    {"key": "size", "value": "various", "confidence": 0.73},
                    {"key": "quantity", "value": "4 pieces", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "saw",
                "tags": [{"tag": "tools", "confidence": 0.92}],
                "attributes": [
                    {"key": "type", "value": "hand saw", "confidence": 0.79},
                    {"key": "blade_length", "value": "20 inches", "confidence": 0.72},
                    {"key": "color", "value": "blue", "confidence": 0.84},
                ],
                "quantity": 1,
            },
            {
                "name": "sandpaper",
                "tags": [{"tag": "tools", "confidence": 0.89}],
                "attributes": [
                    {"key": "grit", "value": "assorted grits", "confidence": 0.71},
                    {"key": "quantity", "value": "20 sheets", "confidence": 0.78},
                ],
                "quantity": 1,
            },
            {
                "name": "caulking compound",
                "tags": [{"tag": "tools", "confidence": 0.87}],
                "attributes": [
                    {"key": "type", "value": "silicone", "confidence": 0.74},
                    {"key": "quantity", "value": "3 tubes", "confidence": 0.80},
                    {"key": "color", "value": "white", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "work gloves",
                "tags": [{"tag": "tools", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "leather", "confidence": 0.77},
                    {"key": "quantity", "value": "3 pairs", "confidence": 0.82},
                    {"key": "color", "value": "brown", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "safety glasses",
                "tags": [{"tag": "tools", "confidence": 0.88}],
                "attributes": [
                    {"key": "material", "value": "polycarbonate", "confidence": 0.69},
                    {"key": "quantity", "value": "2 pairs", "confidence": 0.81},
                    {"key": "color", "value": "clear", "confidence": 0.84},
                ],
                "quantity": 1,
            },
            {
                "name": "dust mask",
                "tags": [{"tag": "tools", "confidence": 0.87}],
                "attributes": [
                    {"key": "type", "value": "N95", "confidence": 0.75},
                    {"key": "quantity", "value": "10 masks", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "box of nails",
                "tags": [{"tag": "hardware", "confidence": 0.93}],
                "attributes": [
                    {"key": "size", "value": "assorted", "confidence": 0.68},
                    {"key": "material", "value": "steel", "confidence": 0.78},
                ],
                "quantity": 2,
            },
            {
                "name": "duct tape",
                "tags": [{"tag": "tools", "confidence": 0.93}],
                "attributes": [
                    {"key": "color", "value": "silver", "confidence": 0.96},
                    {"key": "quantity", "value": "4 rolls", "confidence": 0.81},
                ],
                "quantity": 1,
            },
            {
                "name": "painters tape",
                "tags": [{"tag": "tools", "confidence": 0.91}],
                "attributes": [
                    {"key": "color", "value": "blue", "confidence": 0.94},
                    {"key": "width", "value": "2 inches", "confidence": 0.70},
                ],
                "quantity": 3,
            },
        ],
    },
    # Electronics & Cables (SHED-02)
    {
        "box_id": "SHED-02",
        "location": "shed, east wall, upper shelf",
        "items": [
            {
                "name": "HDMI cable",
                "tags": [{"tag": "electronics", "confidence": 0.96}],
                "attributes": [
                    {"key": "length", "value": "6 feet", "confidence": 0.87},
                    {"key": "color", "value": "black", "confidence": 0.95},
                ],
                "quantity": 3,
            },
            {
                "name": "USB-C cable",
                "tags": [{"tag": "electronics", "confidence": 0.95}],
                "attributes": [
                    {"key": "length", "value": "10 feet", "confidence": 0.82},
                    {"key": "color", "value": "white", "confidence": 0.93},
                ],
                "quantity": 2,
            },
            {
                "name": "micro USB cable",
                "tags": [{"tag": "electronics", "confidence": 0.94}],
                "attributes": [
                    {"key": "length", "value": "3 feet", "confidence": 0.85},
                    {"key": "color", "value": "black", "confidence": 0.96},
                    {"key": "condition", "value": "one end frayed", "confidence": 0.58},
                ],
                "quantity": 4,
            },
            {
                "name": "power bank",
                "tags": [{"tag": "electronics", "confidence": 0.96}],
                "attributes": [
                    {"key": "capacity", "value": "20000 mAh", "confidence": 0.71},
                    {"key": "color", "value": "black", "confidence": 0.92},
                ],
                "quantity": 2,
            },
            {
                "name": "power bank",
                "tags": [{"tag": "electronics", "confidence": 0.96}],
                "attributes": [
                    {"key": "capacity", "value": "10000 mAh", "confidence": 0.74},
                    {"key": "color", "value": "white", "confidence": 0.91},
                    {"key": "condition", "value": "may not hold charge", "confidence": 0.55},
                ],
                "quantity": 1,
                "confidence": "uncertain",
            },
            {
                "name": "USB hub",
                "tags": [{"tag": "electronics", "confidence": 0.95}],
                "attributes": [
                    {"key": "ports", "value": "7 ports", "confidence": 0.83},
                    {"key": "color", "value": "black", "confidence": 0.94},
                    {"key": "brand", "value": "Anker", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "adapter",
                "tags": [{"tag": "electronics", "confidence": 0.93}],
                "attributes": [
                    {"key": "type", "value": "USB-A to USB-C", "confidence": 0.77},
                    {"key": "color", "value": "white", "confidence": 0.89},
                ],
                "quantity": 5,
            },
            {
                "name": "charger",
                "tags": [{"tag": "electronics", "confidence": 0.94}],
                "attributes": [
                    {"key": "type", "value": "laptop charger", "confidence": 0.65},
                    {"key": "output", "value": "65W", "confidence": 0.72},
                    {"key": "color", "value": "black", "confidence": 0.93},
                ],
                "quantity": 1,
            },
            {
                "name": "Ethernet cable",
                "tags": [{"tag": "electronics", "confidence": 0.95}],
                "attributes": [
                    {"key": "length", "value": "25 feet", "confidence": 0.80},
                    {"key": "color", "value": "blue", "confidence": 0.91},
                    {"key": "type", "value": "Cat6", "confidence": 0.63},
                ],
                "quantity": 2,
            },
            {
                "name": "headphones",
                "tags": [{"tag": "electronics", "confidence": 0.96}],
                "attributes": [
                    {"key": "type", "value": "over-ear", "confidence": 0.79},
                    {"key": "color", "value": "black", "confidence": 0.92},
                    {"key": "brand", "value": "Sony", "confidence": 0.61},
                ],
                "quantity": 1,
            },
            {
                "name": "phone charging stand",
                "tags": [{"tag": "electronics", "confidence": 0.90}],
                "attributes": [
                    {"key": "color", "value": "silver", "confidence": 0.87},
                    {"key": "material", "value": "aluminum", "confidence": 0.59},
                ],
                "quantity": 2,
            },
            {
                "name": "flashlight",
                "tags": [{"tag": "electronics", "confidence": 0.94}, {"tag": "lighting", "confidence": 0.96}],
                "attributes": [
                    {"key": "type", "value": "LED", "confidence": 0.94},
                    {"key": "color", "value": "black", "confidence": 0.90},
                    {"key": "battery_type", "value": "AAA", "confidence": 0.62},
                ],
                "quantity": 3,
            },
            {
                "name": "battery",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "size", "value": "AA", "confidence": 0.86},
                    {"key": "type", "value": "alkaline", "confidence": 0.80},
                    {"key": "quantity", "value": "16 pack", "confidence": 0.81},
                ],
                "quantity": 2,
            },
            {
                "name": "battery",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "size", "value": "AAA", "confidence": 0.87},
                    {"key": "type", "value": "alkaline", "confidence": 0.79},
                    {"key": "quantity", "value": "12 pack", "confidence": 0.82},
                ],
                "quantity": 2,
            },
            {
                "name": "battery",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "size", "value": "9V", "confidence": 0.84},
                    {"key": "type", "value": "alkaline", "confidence": 0.78},
                    {"key": "quantity", "value": "4 pack", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "battery charger",
                "tags": [{"tag": "electronics", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "NiMH", "confidence": 0.72},
                    {"key": "color", "value": "white", "confidence": 0.87},
                    {"key": "capacity", "value": "4 batteries", "confidence": 0.77},
                ],
                "quantity": 1,
            },
            {
                "name": "rechargeable battery",
                "tags": [{"tag": "electronics", "confidence": 0.91}],
                "attributes": [
                    {"key": "size", "value": "AA", "confidence": 0.85},
                    {"key": "type", "value": "NiMH", "confidence": 0.75},
                    {"key": "quantity", "value": "8 batteries", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "wireless router",
                "tags": [{"tag": "electronics", "confidence": 0.93}],
                "attributes": [
                    {"key": "brand", "value": "TP-Link", "confidence": 0.67},
                    {"key": "color", "value": "black", "confidence": 0.88},
                    {"key": "condition", "value": "works well", "confidence": 0.74},
                ],
                "quantity": 1,
            },
            {
                "name": "modem",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "type", "value": "cable modem", "confidence": 0.71},
                    {"key": "color", "value": "black", "confidence": 0.86},
                    {"key": "condition", "value": "functional", "confidence": 0.72},
                ],
                "quantity": 1,
            },
            {
                "name": "hard drive",
                "tags": [{"tag": "electronics", "confidence": 0.93}],
                "attributes": [
                    {"key": "type", "value": "external", "confidence": 0.79},
                    {"key": "capacity", "value": "2 TB", "confidence": 0.75},
                    {"key": "color", "value": "black", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "USB flash drive",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "capacity", "value": "16 GB", "confidence": 0.76},
                    {"key": "color", "value": "blue", "confidence": 0.84},
                    {"key": "quantity", "value": "3 drives", "confidence": 0.79},
                ],
                "quantity": 1,
            },
        ],
    },
    # Camping Gear (GARAGE-01)
    {
        "box_id": "GARAGE-01",
        "location": "garage, hanging shelf",
        "items": [
            {
                "name": "tent",
                "tags": [{"tag": "camping", "confidence": 0.97}],
                "attributes": [
                    {"key": "capacity", "value": "4-person", "confidence": 0.74},
                    {"key": "color", "value": "green", "confidence": 0.91},
                    {"key": "condition", "value": "good condition", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "sleeping bag",
                "tags": [{"tag": "camping", "confidence": 0.96}],
                "attributes": [
                    {"key": "color", "value": "blue", "confidence": 0.93},
                    {"key": "material", "value": "synthetic", "confidence": 0.66},
                    {"key": "temperature_rating", "value": "30F", "confidence": 0.72},
                ],
                "quantity": 2,
            },
            {
                "name": "sleeping pad",
                "tags": [{"tag": "camping", "confidence": 0.95}],
                "attributes": [
                    {"key": "type", "value": "closed cell foam", "confidence": 0.69},
                    {"key": "color", "value": "blue", "confidence": 0.88},
                ],
                "quantity": 2,
            },
            {
                "name": "backpack",
                "tags": [{"tag": "camping", "confidence": 0.93}, {"tag": "sports", "confidence": 0.82}],
                "attributes": [
                    {"key": "capacity", "value": "60L", "confidence": 0.76},
                    {"key": "color", "value": "brown", "confidence": 0.90},
                    {"key": "brand", "value": "Osprey", "confidence": 0.64},
                ],
                "quantity": 1,
            },
            {
                "name": "camping stove",
                "tags": [{"tag": "camping", "confidence": 0.96}],
                "attributes": [
                    {"key": "fuel_type", "value": "propane", "confidence": 0.74},
                    {"key": "color", "value": "black", "confidence": 0.88},
                    {"key": "burners", "value": "2", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "camping cookware set",
                "tags": [{"tag": "camping", "confidence": 0.93}, {"tag": "kitchen", "confidence": 0.71}],
                "attributes": [
                    {"key": "material", "value": "aluminum", "confidence": 0.68},
                    {"key": "pieces", "value": "3 pots and 2 pans", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "lantern",
                "tags": [{"tag": "camping", "confidence": 0.94}, {"tag": "lighting", "confidence": 0.93}],
                "attributes": [
                    {"key": "type", "value": "LED", "confidence": 0.91},
                    {"key": "fuel", "value": "battery powered", "confidence": 0.78},
                    {"key": "color", "value": "green", "confidence": 0.85},
                ],
                "quantity": 2,
            },
            {
                "name": "tent pegs",
                "tags": [{"tag": "camping", "confidence": 0.92}],
                "attributes": [
                    {"key": "material", "value": "aluminum", "confidence": 0.73},
                    {"key": "quantity", "value": "20 pieces", "confidence": 0.77},
                ],
                "quantity": 1,
            },
            {
                "name": "camping rope",
                "tags": [{"tag": "camping", "confidence": 0.90}, {"tag": "tools", "confidence": 0.68}],
                "attributes": [
                    {"key": "length", "value": "100 feet", "confidence": 0.72},
                    {"key": "material", "value": "nylon", "confidence": 0.65},
                    {"key": "color", "value": "yellow", "confidence": 0.86},
                ],
                "quantity": 2,
            },
            {
                "name": "tarp",
                "tags": [{"tag": "camping", "confidence": 0.88}],
                "attributes": [
                    {"key": "size", "value": "8x10 feet", "confidence": 0.61},
                    {"key": "color", "value": "blue", "confidence": 0.92},
                    {"key": "material", "value": "polyethylene", "confidence": 0.62},
                ],
                "quantity": 1,
            },
            {
                "name": "cooler",
                "tags": [{"tag": "camping", "confidence": 0.93}, {"tag": "kitchen", "confidence": 0.75}],
                "attributes": [
                    {"key": "capacity", "value": "35 quarts", "confidence": 0.70},
                    {"key": "color", "value": "white", "confidence": 0.91},
                    {"key": "brand", "value": "Igloo", "confidence": 0.66},
                ],
                "quantity": 1,
            },
            {
                "name": "headlamp",
                "tags": [{"tag": "camping", "confidence": 0.93}, {"tag": "lighting", "confidence": 0.94}],
                "attributes": [
                    {"key": "color", "value": "red", "confidence": 0.88},
                    {"key": "battery_type", "value": "AA", "confidence": 0.71},
                    {"key": "brightness", "value": "variable", "confidence": 0.74},
                ],
                "quantity": 2,
            },
            {
                "name": "camping pillow",
                "tags": [{"tag": "camping", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "inflatable", "confidence": 0.76},
                    {"key": "color", "value": "blue", "confidence": 0.85},
                    {"key": "quantity", "value": "2 pillows", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "camping towel",
                "tags": [{"tag": "camping", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "microfiber", "confidence": 0.72},
                    {"key": "size", "value": "large", "confidence": 0.74},
                    {"key": "color", "value": "gray", "confidence": 0.84},
                ],
                "quantity": 2,
            },
            {
                "name": "water bottle",
                "tags": [{"tag": "camping", "confidence": 0.89}],
                "attributes": [
                    {"key": "capacity", "value": "1 liter", "confidence": 0.79},
                    {"key": "material", "value": "plastic", "confidence": 0.81},
                    {"key": "color", "value": "green", "confidence": 0.85},
                ],
                "quantity": 2,
            },
            {
                "name": "insulated cup",
                "tags": [{"tag": "camping", "confidence": 0.88}],
                "attributes": [
                    {"key": "capacity", "value": "12 oz", "confidence": 0.77},
                    {"key": "material", "value": "stainless steel", "confidence": 0.75},
                    {"key": "color", "value": "silver", "confidence": 0.83},
                ],
                "quantity": 2,
            },
            {
                "name": "camping fork and spoon set",
                "tags": [{"tag": "camping", "confidence": 0.89}],
                "attributes": [
                    {"key": "material", "value": "titanium", "confidence": 0.68},
                    {"key": "quantity", "value": "4 sets", "confidence": 0.76},
                    {"key": "color", "value": "silver", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "camping knife",
                "tags": [{"tag": "camping", "confidence": 0.90}, {"tag": "tools", "confidence": 0.77}],
                "attributes": [
                    {"key": "type", "value": "multi-tool", "confidence": 0.73},
                    {"key": "color", "value": "silver", "confidence": 0.81},
                    {"key": "brand", "value": "Victorinox", "confidence": 0.62},
                ],
                "quantity": 1,
            },
            {
                "name": "insect repellent",
                "tags": [{"tag": "camping", "confidence": 0.87}],
                "attributes": [
                    {"key": "type", "value": "DEET spray", "confidence": 0.71},
                    {"key": "quantity", "value": "2 bottles", "confidence": 0.78},
                ],
                "quantity": 1,
            },
            {
                "name": "sunscreen",
                "tags": [{"tag": "camping", "confidence": 0.86}],
                "attributes": [
                    {"key": "SPF", "value": "50", "confidence": 0.77},
                    {"key": "quantity", "value": "2 bottles", "confidence": 0.79},
                ],
                "quantity": 1,
            },
        ],
    },
    # Clothing (ATTIC-01)
    {
        "box_id": "ATTIC-01",
        "location": "attic, north corner",
        "items": [
            {
                "name": "shirt",
                "tags": [{"tag": "clothing", "confidence": 0.97}],
                "attributes": [
                    {"key": "color", "value": "red", "confidence": 0.96},
                    {"key": "material", "value": "cotton", "confidence": 0.64},
                    {"key": "size", "value": "L", "confidence": 0.71},
                ],
                "quantity": 1,
            },
            {
                "name": "shirt",
                "tags": [{"tag": "clothing", "confidence": 0.97}],
                "attributes": [
                    {"key": "color", "value": "blue", "confidence": 0.95},
                    {"key": "pattern", "value": "striped", "confidence": 0.82},
                    {"key": "size", "value": "M", "confidence": 0.73},
                ],
                "quantity": 2,
            },
            {
                "name": "sweater",
                "tags": [{"tag": "clothing", "confidence": 0.96}],
                "attributes": [
                    {"key": "color", "value": "gray", "confidence": 0.94},
                    {"key": "material", "value": "wool blend", "confidence": 0.59},
                    {"key": "size", "value": "L", "confidence": 0.76},
                ],
                "quantity": 1,
            },
            {
                "name": "pants",
                "tags": [{"tag": "clothing", "confidence": 0.96}],
                "attributes": [
                    {"key": "color", "value": "black", "confidence": 0.97},
                    {"key": "type", "value": "jeans", "confidence": 0.79},
                    {"key": "size", "value": "32", "confidence": 0.72},
                ],
                "quantity": 3,
            },
            {
                "name": "jacket",
                "tags": [{"tag": "clothing", "confidence": 0.96}],
                "attributes": [
                    {"key": "type", "value": "rain jacket", "confidence": 0.70},
                    {"key": "color", "value": "green", "confidence": 0.91},
                    {"key": "material", "value": "nylon", "confidence": 0.63},
                ],
                "quantity": 1,
            },
            {
                "name": "socks",
                "tags": [{"tag": "clothing", "confidence": 0.95}],
                "attributes": [
                    {"key": "type", "value": "wool blend", "confidence": 0.65},
                    {"key": "color", "value": "black", "confidence": 0.94},
                    {"key": "quantity", "value": "12 pairs", "confidence": 0.81},
                ],
                "quantity": 1,
            },
            {
                "name": "hat",
                "tags": [{"tag": "clothing", "confidence": 0.94}],
                "attributes": [
                    {"key": "type", "value": "baseball cap", "confidence": 0.77},
                    {"key": "color", "value": "blue", "confidence": 0.89},
                    {"key": "brand", "value": "Patagonia", "confidence": 0.61},
                ],
                "quantity": 2,
            },
            {
                "name": "gloves",
                "tags": [{"tag": "clothing", "confidence": 0.94}],
                "attributes": [
                    {"key": "type", "value": "winter gloves", "confidence": 0.72},
                    {"key": "color", "value": "black", "confidence": 0.93},
                    {"key": "material", "value": "wool", "confidence": 0.58},
                ],
                "quantity": 2,
            },
            {
                "name": "scarf",
                "tags": [{"tag": "clothing", "confidence": 0.93}],
                "attributes": [
                    {"key": "color", "value": "brown", "confidence": 0.91},
                    {"key": "material", "value": "cashmere blend", "confidence": 0.60},
                ],
                "quantity": 1,
            },
        ],
    },
    # Seasonal Decorations (ATTIC-02)
    {
        "box_id": "ATTIC-02",
        "location": "attic, south corner",
        "items": [
            {
                "name": "Christmas lights",
                "tags": [{"tag": "seasonal", "confidence": 0.96}, {"tag": "lighting", "confidence": 0.91}, {"tag": "electronics", "confidence": 0.83}],
                "attributes": [
                    {"key": "color", "value": "warm white", "confidence": 0.85},
                    {"key": "length", "value": "50 feet", "confidence": 0.68},
                    {"key": "type", "value": "LED", "confidence": 0.77},
                ],
                "quantity": 3,
            },
            {
                "name": "Christmas lights",
                "tags": [{"tag": "seasonal", "confidence": 0.96}, {"tag": "lighting", "confidence": 0.91}, {"tag": "electronics", "confidence": 0.83}],
                "attributes": [
                    {"key": "color", "value": "multicolor", "confidence": 0.80},
                    {"key": "length", "value": "100 feet", "confidence": 0.71},
                    {"key": "type", "value": "incandescent", "confidence": 0.56},
                ],
                "quantity": 2,
            },
            {
                "name": "artificial Christmas tree",
                "tags": [{"tag": "seasonal", "confidence": 0.97}],
                "attributes": [
                    {"key": "height", "value": "6 feet", "confidence": 0.73},
                    {"key": "color", "value": "green", "confidence": 0.93},
                    {"key": "pieces", "value": "hinged sections", "confidence": 0.69},
                ],
                "quantity": 1,
            },
            {
                "name": "ornaments",
                "tags": [{"tag": "seasonal", "confidence": 0.94}],
                "attributes": [
                    {"key": "material", "value": "glass", "confidence": 0.67},
                    {"key": "quantity", "value": "40+ pieces", "confidence": 0.74},
                    {"key": "colors", "value": "assorted", "confidence": 0.81},
                ],
                "quantity": 2,
            },
            {
                "name": "wrapping paper",
                "tags": [{"tag": "seasonal", "confidence": 0.92}],
                "attributes": [
                    {"key": "color", "value": "assorted patterns", "confidence": 0.75},
                    {"key": "rolls", "value": "20+ rolls", "confidence": 0.77},
                ],
                "quantity": 1,
            },
            {
                "name": "garland",
                "tags": [{"tag": "seasonal", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.64},
                    {"key": "color", "value": "green with red berries", "confidence": 0.79},
                    {"key": "length", "value": "25 feet", "confidence": 0.65},
                ],
                "quantity": 2,
            },
            {
                "name": "Halloween decorations",
                "tags": [{"tag": "seasonal", "confidence": 0.91}],
                "attributes": [
                    {"key": "items", "value": "artificial spider webs, skulls", "confidence": 0.72},
                    {"key": "color", "value": "black and orange", "confidence": 0.80},
                ],
                "quantity": 1,
                "confidence": "uncertain",
                "notes": "mixed assortment, some items may be missing",
            },
            {
                "name": "Easter decorations",
                "tags": [{"tag": "seasonal", "confidence": 0.88}],
                "attributes": [
                    {"key": "items", "value": "plastic eggs, bunny figurines", "confidence": 0.68},
                    {"key": "color", "value": "pastel colors", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "wreath",
                "tags": [{"tag": "seasonal", "confidence": 0.91}],
                "attributes": [
                    {"key": "material", "value": "artificial evergreen", "confidence": 0.66},
                    {"key": "diameter", "value": "24 inches", "confidence": 0.65},
                    {"key": "has_lights", "value": "yes", "confidence": 0.57},
                ],
                "quantity": 1,
            },
            {
                "name": "Christmas tree stand",
                "tags": [{"tag": "seasonal", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.71},
                    {"key": "capacity", "value": "holds water", "confidence": 0.76},
                    {"key": "color", "value": "green", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "Christmas stocking",
                "tags": [{"tag": "seasonal", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "4 stockings", "confidence": 0.78},
                    {"key": "color", "value": "red and green", "confidence": 0.80},
                    {"key": "material", "value": "felt", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "tinsel",
                "tags": [{"tag": "seasonal", "confidence": 0.87}],
                "attributes": [
                    {"key": "color", "value": "silver", "confidence": 0.86},
                    {"key": "quantity", "value": "15 strands", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "gift wrap",
                "tags": [{"tag": "seasonal", "confidence": 0.88}],
                "attributes": [
                    {"key": "color", "value": "assorted patterns", "confidence": 0.76},
                    {"key": "quantity", "value": "5 rolls", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "gift bags",
                "tags": [{"tag": "seasonal", "confidence": 0.87}],
                "attributes": [
                    {"key": "quantity", "value": "20 bags", "confidence": 0.77},
                    {"key": "sizes", "value": "assorted", "confidence": 0.75},
                    {"key": "color", "value": "assorted", "confidence": 0.78},
                ],
                "quantity": 1,
            },
            {
                "name": "tissue paper",
                "tags": [{"tag": "seasonal", "confidence": 0.85}],
                "attributes": [
                    {"key": "color", "value": "assorted", "confidence": 0.77},
                    {"key": "quantity", "value": "30 sheets", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "ribbon",
                "tags": [{"tag": "seasonal", "confidence": 0.86}],
                "attributes": [
                    {"key": "color", "value": "assorted colors", "confidence": 0.79},
                    {"key": "quantity", "value": "10 rolls", "confidence": 0.76},
                    {"key": "width", "value": "1 inch", "confidence": 0.71},
                ],
                "quantity": 1,
            },
        ],
    },
    # Kitchen & Food (BASEMENT-01)
    {
        "box_id": "BASEMENT-01",
        "location": "basement, pantry shelf",
        "items": [
            {
                "name": "blender",
                "tags": [{"tag": "kitchen", "confidence": 0.95}],
                "attributes": [
                    {"key": "brand", "value": "Ninja", "confidence": 0.72},
                    {"key": "color", "value": "black", "confidence": 0.91},
                    {"key": "condition", "value": "works well", "confidence": 0.69},
                ],
                "quantity": 1,
            },
            {
                "name": "food processor",
                "tags": [{"tag": "kitchen", "confidence": 0.95}],
                "attributes": [
                    {"key": "capacity", "value": "11 cup", "confidence": 0.75},
                    {"key": "brand", "value": "Cuisinart", "confidence": 0.68},
                    {"key": "color", "value": "white", "confidence": 0.89},
                ],
                "quantity": 1,
            },
            {
                "name": "pots and pans set",
                "tags": [{"tag": "kitchen", "confidence": 0.95}],
                "attributes": [
                    {"key": "pieces", "value": "12 piece", "confidence": 0.78},
                    {"key": "material", "value": "stainless steel", "confidence": 0.66},
                    {"key": "color", "value": "silver", "confidence": 0.90},
                ],
                "quantity": 1,
            },
            {
                "name": "cutting board set",
                "tags": [{"tag": "kitchen", "confidence": 0.93}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.81},
                    {"key": "quantity", "value": "3 boards", "confidence": 0.83},
                    {"key": "color", "value": "multicolor", "confidence": 0.86},
                ],
                "quantity": 1,
            },
            {
                "name": "measuring cups",
                "tags": [{"tag": "kitchen", "confidence": 0.93}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.84},
                    {"key": "quantity", "value": "4 cups", "confidence": 0.88},
                    {"key": "color", "value": "pink", "confidence": 0.79},
                ],
                "quantity": 2,
            },
            {
                "name": "mixing bowls set",
                "tags": [{"tag": "kitchen", "confidence": 0.93}],
                "attributes": [
                    {"key": "material", "value": "stainless steel", "confidence": 0.73},
                    {"key": "quantity", "value": "5 bowls", "confidence": 0.86},
                    {"key": "color", "value": "silver", "confidence": 0.88},
                ],
                "quantity": 1,
            },
            {
                "name": "spatula",
                "tags": [{"tag": "kitchen", "confidence": 0.92}],
                "attributes": [
                    {"key": "material", "value": "silicone", "confidence": 0.77},
                    {"key": "color", "value": "red", "confidence": 0.89},
                    {"key": "quantity", "value": "3 pieces", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "knife set",
                "tags": [{"tag": "kitchen", "confidence": 0.94}],
                "attributes": [
                    {"key": "material", "value": "stainless steel", "confidence": 0.72},
                    {"key": "pieces", "value": "7 knives", "confidence": 0.75},
                    {"key": "color", "value": "black handles", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "storage containers",
                "tags": [{"tag": "kitchen", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "plastic with lids", "confidence": 0.79},
                    {"key": "quantity", "value": "12 pieces", "confidence": 0.82},
                    {"key": "color", "value": "clear", "confidence": 0.91},
                ],
                "quantity": 2,
            },
            {
                "name": "baking sheet",
                "tags": [{"tag": "kitchen", "confidence": 0.92}],
                "attributes": [
                    {"key": "material", "value": "metal", "confidence": 0.80},
                    {"key": "quantity", "value": "4 sheets", "confidence": 0.84},
                    {"key": "color", "value": "silver", "confidence": 0.88},
                ],
                "quantity": 1,
            },
            {
                "name": "pizza stone",
                "tags": [{"tag": "kitchen", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "ceramic", "confidence": 0.76},
                    {"key": "size", "value": "16 inch", "confidence": 0.72},
                    {"key": "color", "value": "tan", "confidence": 0.81},
                ],
                "quantity": 1,
            },
            {
                "name": "rolling pin",
                "tags": [{"tag": "kitchen", "confidence": 0.91}],
                "attributes": [
                    {"key": "material", "value": "wood", "confidence": 0.78},
                    {"key": "length", "value": "10 inches", "confidence": 0.75},
                    {"key": "color", "value": "natural", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "whisk",
                "tags": [{"tag": "kitchen", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "stainless steel", "confidence": 0.82},
                    {"key": "quantity", "value": "3 whisks", "confidence": 0.80},
                    {"key": "color", "value": "silver", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "colander",
                "tags": [{"tag": "kitchen", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "aluminum", "confidence": 0.74},
                    {"key": "size", "value": "large", "confidence": 0.76},
                    {"key": "color", "value": "silver", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "vegetable peeler",
                "tags": [{"tag": "kitchen", "confidence": 0.89}],
                "attributes": [
                    {"key": "material", "value": "stainless steel", "confidence": 0.80},
                    {"key": "quantity", "value": "2 peelers", "confidence": 0.78},
                    {"key": "color", "value": "black", "confidence": 0.84},
                ],
                "quantity": 1,
            },
            {
                "name": "grater",
                "tags": [{"tag": "kitchen", "confidence": 0.89}],
                "attributes": [
                    {"key": "material", "value": "stainless steel", "confidence": 0.79},
                    {"key": "type", "value": "box grater", "confidence": 0.76},
                    {"key": "color", "value": "silver", "confidence": 0.86},
                ],
                "quantity": 1,
            },
            {
                "name": "can opener",
                "tags": [{"tag": "kitchen", "confidence": 0.90}],
                "attributes": [
                    {"key": "type", "value": "manual", "confidence": 0.81},
                    {"key": "quantity", "value": "2 openers", "confidence": 0.77},
                    {"key": "color", "value": "red", "confidence": 0.83},
                ],
                "quantity": 1,
            },
            {
                "name": "bottle opener",
                "tags": [{"tag": "kitchen", "confidence": 0.88}],
                "attributes": [
                    {"key": "material", "value": "stainless steel", "confidence": 0.80},
                    {"key": "quantity", "value": "4 openers", "confidence": 0.75},
                    {"key": "color", "value": "silver", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "cookie sheet",
                "tags": [{"tag": "kitchen", "confidence": 0.89}],
                "attributes": [
                    {"key": "material", "value": "metal", "confidence": 0.81},
                    {"key": "quantity", "value": "2 sheets", "confidence": 0.79},
                    {"key": "color", "value": "silver", "confidence": 0.87},
                ],
                "quantity": 1,
            },
        ],
    },
    # Sports Equipment (GARAGE-02)
    {
        "box_id": "GARAGE-02",
        "location": "garage, corner rack",
        "items": [
            {
                "name": "bicycle",
                "tags": [{"tag": "sports", "confidence": 0.96}],
                "attributes": [
                    {"key": "type", "value": "mountain bike", "confidence": 0.80},
                    {"key": "color", "value": "red", "confidence": 0.88},
                    {"key": "size", "value": "medium frame", "confidence": 0.64},
                ],
                "quantity": 1,
            },
            {
                "name": "bicycle",
                "tags": [{"tag": "sports", "confidence": 0.96}],
                "attributes": [
                    {"key": "type", "value": "road bike", "confidence": 0.76},
                    {"key": "color", "value": "black", "confidence": 0.90},
                    {"key": "condition", "value": "needs tune-up", "confidence": 0.62},
                ],
                "quantity": 1,
                "confidence": "uncertain",
            },
            {
                "name": "basketball",
                "tags": [{"tag": "sports", "confidence": 0.95}],
                "attributes": [
                    {"key": "color", "value": "orange", "confidence": 0.92},
                    {"key": "size", "value": "official size", "confidence": 0.68},
                ],
                "quantity": 2,
            },
            {
                "name": "baseball glove",
                "tags": [{"tag": "sports", "confidence": 0.94}],
                "attributes": [
                    {"key": "size", "value": "left hand", "confidence": 0.81},
                    {"key": "material", "value": "leather", "confidence": 0.66},
                    {"key": "color", "value": "brown", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "tennis racket",
                "tags": [{"tag": "sports", "confidence": 0.94}],
                "attributes": [
                    {"key": "brand", "value": "Wilson", "confidence": 0.63},
                    {"key": "color", "value": "blue and white", "confidence": 0.82},
                    {"key": "condition", "value": "re-stringing needed", "confidence": 0.59},
                ],
                "quantity": 1,
                "confidence": "uncertain",
            },
            {
                "name": "roller skates",
                "tags": [{"tag": "sports", "confidence": 0.92}],
                "attributes": [
                    {"key": "color", "value": "pink", "confidence": 0.89},
                    {"key": "size", "value": "women's 8", "confidence": 0.71},
                    {"key": "condition", "value": "wheels need maintenance", "confidence": 0.65},
                ],
                "quantity": 1,
            },
            {
                "name": "skateboard",
                "tags": [{"tag": "sports", "confidence": 0.93}],
                "attributes": [
                    {"key": "color", "value": "green", "confidence": 0.84},
                    {"key": "style", "value": "street deck", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "exercise mat",
                "tags": [{"tag": "sports", "confidence": 0.91}],
                "attributes": [
                    {"key": "material", "value": "yoga mat", "confidence": 0.77},
                    {"key": "color", "value": "purple", "confidence": 0.86},
                    {"key": "thickness", "value": "6mm", "confidence": 0.64},
                ],
                "quantity": 2,
            },
            {
                "name": "weights",
                "tags": [{"tag": "sports", "confidence": 0.94}],
                "attributes": [
                    {"key": "type", "value": "dumbbells", "confidence": 0.88},
                    {"key": "amount", "value": "20-60 lbs", "confidence": 0.72},
                    {"key": "color", "value": "black", "confidence": 0.85},
                ],
                "quantity": 1,
            },
            {
                "name": "jump rope",
                "tags": [{"tag": "sports", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "speed rope", "confidence": 0.69},
                    {"key": "color", "value": "red", "confidence": 0.88},
                    {"key": "material", "value": "steel cable", "confidence": 0.60},
                ],
                "quantity": 2,
            },
        ],
    },
    # Books & Office (BASEMENT-02)
    {
        "box_id": "BASEMENT-02",
        "location": "basement, bookshelf",
        "items": [
            {
                "name": "books",
                "tags": [{"tag": "books", "confidence": 0.94}],
                "attributes": [
                    {"key": "genre", "value": "fiction", "confidence": 0.79},
                    {"key": "quantity", "value": "15 books", "confidence": 0.80},
                    {"key": "condition", "value": "used but good", "confidence": 0.72},
                ],
                "quantity": 1,
            },
            {
                "name": "books",
                "tags": [{"tag": "books", "confidence": 0.94}],
                "attributes": [
                    {"key": "genre", "value": "technical", "confidence": 0.73},
                    {"key": "quantity", "value": "8 books", "confidence": 0.83},
                    {"key": "topics", "value": "programming, databases", "confidence": 0.65},
                ],
                "quantity": 1,
            },
            {
                "name": "books",
                "tags": [{"tag": "books", "confidence": 0.94}],
                "attributes": [
                    {"key": "genre", "value": "reference", "confidence": 0.75},
                    {"key": "quantity", "value": "12 books", "confidence": 0.78},
                    {"key": "topics", "value": "cooking, gardening, DIY", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "desk lamp",
                "tags": [{"tag": "office", "confidence": 0.92}, {"tag": "lighting", "confidence": 0.90}],
                "attributes": [
                    {"key": "type", "value": "LED", "confidence": 0.89},
                    {"key": "color", "value": "black", "confidence": 0.91},
                    {"key": "brightness", "value": "adjustable", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "office chair",
                "tags": [{"tag": "office", "confidence": 0.94}],
                "attributes": [
                    {"key": "type", "value": "ergonomic", "confidence": 0.68},
                    {"key": "color", "value": "black mesh", "confidence": 0.80},
                    {"key": "condition", "value": "arm needs repair", "confidence": 0.61},
                ],
                "quantity": 1,
                "confidence": "uncertain",
            },
            {
                "name": "desk organizer",
                "tags": [{"tag": "office", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.82},
                    {"key": "compartments", "value": "5 sections", "confidence": 0.81},
                    {"key": "color", "value": "clear", "confidence": 0.88},
                ],
                "quantity": 2,
            },
            {
                "name": "file cabinet",
                "tags": [{"tag": "office", "confidence": 0.93}],
                "attributes": [
                    {"key": "type", "value": "4-drawer", "confidence": 0.80},
                    {"key": "color", "value": "gray", "confidence": 0.89},
                    {"key": "material", "value": "metal", "confidence": 0.78},
                ],
                "quantity": 1,
            },
            {
                "name": "office supplies",
                "tags": [{"tag": "office", "confidence": 0.91}],
                "attributes": [
                    {"key": "items", "value": "pens, pencils, markers", "confidence": 0.77},
                    {"key": "quantity", "value": "large assortment", "confidence": 0.75},
                    {"key": "container", "value": "plastic bin", "confidence": 0.76},
                ],
                "quantity": 2,
            },
            {
                "name": "stapler",
                "tags": [{"tag": "office", "confidence": 0.92}],
                "attributes": [
                    {"key": "type", "value": "desktop stapler", "confidence": 0.85},
                    {"key": "color", "value": "black", "confidence": 0.89},
                ],
                "quantity": 2,
            },
            {
                "name": "printer",
                "tags": [{"tag": "office", "confidence": 0.93}, {"tag": "electronics", "confidence": 0.84}],
                "attributes": [
                    {"key": "type", "value": "inkjet", "confidence": 0.71},
                    {"key": "color", "value": "white", "confidence": 0.86},
                    {"key": "condition", "value": "needs ink", "confidence": 0.72},
                ],
                "quantity": 1,
            },
        ],
    },
    # Toys & Games (CLOSET-01)
    {
        "box_id": "CLOSET-01",
        "location": "closet, top shelf",
        "items": [
            {
                "name": "board games",
                "tags": [{"tag": "toys", "confidence": 0.92}],
                "attributes": [
                    {"key": "quantity", "value": "8 games", "confidence": 0.81},
                    {"key": "condition", "value": "mostly complete", "confidence": 0.68},
                    {"key": "types", "value": "strategy, party games", "confidence": 0.72},
                ],
                "quantity": 1,
            },
            {
                "name": "LEGO sets",
                "tags": [{"tag": "toys", "confidence": 0.93}],
                "attributes": [
                    {"key": "quantity", "value": "3 sets", "confidence": 0.77},
                    {"key": "condition", "value": "some pieces missing", "confidence": 0.69},
                    {"key": "theme", "value": "mixed themes", "confidence": 0.65},
                ],
                "quantity": 1,
            },
            {
                "name": "action figures",
                "tags": [{"tag": "toys", "confidence": 0.91}],
                "attributes": [
                    {"key": "quantity", "value": "12 figures", "confidence": 0.73},
                    {"key": "condition", "value": "good", "confidence": 0.72},
                    {"key": "brands", "value": "Marvel, Star Wars", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "dolls",
                "tags": [{"tag": "toys", "confidence": 0.90}],
                "attributes": [
                    {"key": "quantity", "value": "5 dolls", "confidence": 0.79},
                    {"key": "condition", "value": "some wear", "confidence": 0.65},
                    {"key": "type", "value": "vintage", "confidence": 0.57},
                ],
                "quantity": 1,
                "confidence": "uncertain",
            },
            {
                "name": "toy cars",
                "tags": [{"tag": "toys", "confidence": 0.91}],
                "attributes": [
                    {"key": "quantity", "value": "20+ cars", "confidence": 0.77},
                    {"key": "type", "value": "die-cast", "confidence": 0.73},
                    {"key": "condition", "value": "good", "confidence": 0.70},
                ],
                "quantity": 1,
            },
            {
                "name": "puzzle",
                "tags": [{"tag": "toys", "confidence": 0.89}],
                "attributes": [
                    {"key": "piece_count", "value": "1000 pieces", "confidence": 0.75},
                    {"key": "image", "value": "landscape", "confidence": 0.64},
                    {"key": "condition", "value": "complete", "confidence": 0.77},
                ],
                "quantity": 2,
            },
            {
                "name": "toy train set",
                "tags": [{"tag": "toys", "confidence": 0.90}, {"tag": "electronics", "confidence": 0.73}],
                "attributes": [
                    {"key": "type", "value": "electric train", "confidence": 0.70},
                    {"key": "color", "value": "black and silver", "confidence": 0.80},
                    {"key": "condition", "value": "runs but needs cleaning", "confidence": 0.62},
                ],
                "quantity": 1,
            },
            {
                "name": "doll house",
                "tags": [{"tag": "toys", "confidence": 0.89}],
                "attributes": [
                    {"key": "style", "value": "Victorian", "confidence": 0.68},
                    {"key": "size", "value": "medium", "confidence": 0.65},
                    {"key": "condition", "value": "good", "confidence": 0.72},
                ],
                "quantity": 1,
            },
        ],
    },
    # Garden & Outdoor (STORAGE-01)
    {
        "box_id": "STORAGE-01",
        "location": "storage shed, floor",
        "items": [
            {
                "name": "lawn mower",
                "tags": [{"tag": "garden", "confidence": 0.96}],
                "attributes": [
                    {"key": "type", "value": "push mower", "confidence": 0.82},
                    {"key": "color", "value": "red", "confidence": 0.89},
                    {"key": "condition", "value": "needs blade sharpening", "confidence": 0.66},
                ],
                "quantity": 1,
            },
            {
                "name": "garden shovel",
                "tags": [{"tag": "garden", "confidence": 0.95}, {"tag": "tools", "confidence": 0.81}],
                "attributes": [
                    {"key": "size", "value": "standard", "confidence": 0.85},
                    {"key": "material", "value": "metal", "confidence": 0.84},
                    {"key": "color", "value": "black", "confidence": 0.88},
                ],
                "quantity": 2,
            },
            {
                "name": "rake",
                "tags": [{"tag": "garden", "confidence": 0.94}],
                "attributes": [
                    {"key": "type", "value": "leaf rake", "confidence": 0.79},
                    {"key": "material", "value": "bamboo tines", "confidence": 0.65},
                    {"key": "color", "value": "brown", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "hose",
                "tags": [{"tag": "garden", "confidence": 0.93}],
                "attributes": [
                    {"key": "length", "value": "75 feet", "confidence": 0.77},
                    {"key": "material", "value": "rubber", "confidence": 0.68},
                    {"key": "color", "value": "green", "confidence": 0.88},
                ],
                "quantity": 1,
            },
            {
                "name": "watering can",
                "tags": [{"tag": "garden", "confidence": 0.92}],
                "attributes": [
                    {"key": "capacity", "value": "2 gallons", "confidence": 0.81},
                    {"key": "material", "value": "plastic", "confidence": 0.79},
                    {"key": "color", "value": "blue", "confidence": 0.86},
                ],
                "quantity": 2,
            },
            {
                "name": "garden gloves",
                "tags": [{"tag": "garden", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "leather", "confidence": 0.72},
                    {"key": "size", "value": "large", "confidence": 0.76},
                    {"key": "color", "value": "brown", "confidence": 0.84},
                ],
                "quantity": 3,
            },
            {
                "name": "fertilizer",
                "tags": [{"tag": "garden", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "granular", "confidence": 0.73},
                    {"key": "amount", "value": "25 lbs bag", "confidence": 0.78},
                ],
                "quantity": 2,
            },
            {
                "name": "potting soil",
                "tags": [{"tag": "garden", "confidence": 0.90}],
                "attributes": [
                    {"key": "amount", "value": "40 lb bags", "confidence": 0.81},
                    {"key": "type", "value": "all-purpose", "confidence": 0.72},
                ],
                "quantity": 3,
            },
            {
                "name": "plant pots",
                "tags": [{"tag": "garden", "confidence": 0.89}],
                "attributes": [
                    {"key": "material", "value": "ceramic and plastic", "confidence": 0.70},
                    {"key": "quantity", "value": "20 pots", "confidence": 0.76},
                    {"key": "sizes", "value": "assorted", "confidence": 0.79},
                ],
                "quantity": 1,
            },
        ],
    },
    # Craft Supplies (CLOSET-02)
    {
        "box_id": "CLOSET-02",
        "location": "closet, craft shelf",
        "items": [
            {
                "name": "paint set",
                "tags": [{"tag": "craft", "confidence": 0.92}],
                "attributes": [
                    {"key": "type", "value": "acrylic", "confidence": 0.84},
                    {"key": "color_count", "value": "36 colors", "confidence": 0.77},
                    {"key": "condition", "value": "mostly used", "confidence": 0.71},
                ],
                "quantity": 2,
            },
            {
                "name": "brush set",
                "tags": [{"tag": "craft", "confidence": 0.91}],
                "attributes": [
                    {"key": "quantity", "value": "24 brushes", "confidence": 0.80},
                    {"key": "types", "value": "various sizes", "confidence": 0.75},
                    {"key": "material", "value": "synthetic bristle", "confidence": 0.66},
                ],
                "quantity": 2,
            },
            {
                "name": "canvas",
                "tags": [{"tag": "craft", "confidence": 0.90}],
                "attributes": [
                    {"key": "quantity", "value": "15 canvases", "confidence": 0.74},
                    {"key": "sizes", "value": "assorted", "confidence": 0.72},
                    {"key": "type", "value": "stretched cotton", "confidence": 0.64},
                ],
                "quantity": 1,
            },
            {
                "name": "sketch pad",
                "tags": [{"tag": "craft", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "5 pads", "confidence": 0.81},
                    {"key": "size", "value": "11x14 inches", "confidence": 0.68},
                    {"key": "paper_type", "value": "sketch paper", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "colored pencils",
                "tags": [{"tag": "craft", "confidence": 0.90}],
                "attributes": [
                    {"key": "color_count", "value": "72 colors", "confidence": 0.79},
                    {"key": "quality", "value": "artist grade", "confidence": 0.62},
                    {"key": "brand", "value": "Prismacolor", "confidence": 0.61},
                ],
                "quantity": 1,
            },
            {
                "name": "markers",
                "tags": [{"tag": "craft", "confidence": 0.89}],
                "attributes": [
                    {"key": "type", "value": "permanent markers", "confidence": 0.76},
                    {"key": "quantity", "value": "40 markers", "confidence": 0.80},
                    {"key": "color_count", "value": "assorted colors", "confidence": 0.81},
                ],
                "quantity": 2,
            },
            {
                "name": "yarn",
                "tags": [{"tag": "craft", "confidence": 0.90}],
                "attributes": [
                    {"key": "quantity", "value": "20 skeins", "confidence": 0.73},
                    {"key": "material", "value": "acrylic blend", "confidence": 0.67},
                    {"key": "colors", "value": "assorted", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "knitting needles",
                "tags": [{"tag": "craft", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "15 pairs", "confidence": 0.75},
                    {"key": "material", "value": "bamboo and metal", "confidence": 0.69},
                    {"key": "sizes", "value": "US 1-15", "confidence": 0.72},
                ],
                "quantity": 1,
            },
        ],
    },
    # Automotive (GARAGE-03)
    {
        "box_id": "GARAGE-03",
        "location": "garage, wall mounted cabinet",
        "items": [
            {
                "name": "motor oil",
                "tags": [{"tag": "automotive", "confidence": 0.94}],
                "attributes": [
                    {"key": "type", "value": "5W-30", "confidence": 0.80},
                    {"key": "quantity", "value": "3 quarts", "confidence": 0.79},
                    {"key": "brand", "value": "Castrol", "confidence": 0.68},
                ],
                "quantity": 2,
            },
            {
                "name": "car battery",
                "tags": [{"tag": "automotive", "confidence": 0.95}],
                "attributes": [
                    {"key": "type", "value": "12V", "confidence": 0.88},
                    {"key": "condition", "value": "holds charge", "confidence": 0.71},
                    {"key": "brand", "value": "Interstate", "confidence": 0.64},
                ],
                "quantity": 1,
            },
            {
                "name": "car floor mats",
                "tags": [{"tag": "automotive", "confidence": 0.92}],
                "attributes": [
                    {"key": "quantity", "value": "4 mats", "confidence": 0.84},
                    {"key": "color", "value": "black", "confidence": 0.91},
                    {"key": "material", "value": "rubber", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "car air filter",
                "tags": [{"tag": "automotive", "confidence": 0.91}],
                "attributes": [
                    {"key": "quantity", "value": "2 filters", "confidence": 0.83},
                    {"key": "type", "value": "engine air filter", "confidence": 0.74},
                ],
                "quantity": 1,
            },
            {
                "name": "jumper cables",
                "tags": [{"tag": "automotive", "confidence": 0.93}],
                "attributes": [
                    {"key": "length", "value": "20 feet", "confidence": 0.77},
                    {"key": "gauge", "value": "4 AWG", "confidence": 0.61},
                    {"key": "color", "value": "red and black", "confidence": 0.88},
                ],
                "quantity": 1,
            },
            {
                "name": "car wax",
                "tags": [{"tag": "automotive", "confidence": 0.90}],
                "attributes": [
                    {"key": "type", "value": "liquid paste", "confidence": 0.68},
                    {"key": "quantity", "value": "2 containers", "confidence": 0.79},
                    {"key": "brand", "value": "Turtle Wax", "confidence": 0.66},
                ],
                "quantity": 1,
            },
            {
                "name": "car wash kit",
                "tags": [{"tag": "automotive", "confidence": 0.89}],
                "attributes": [
                    {"key": "items", "value": "soap, sponge, towel", "confidence": 0.72},
                    {"key": "quantity", "value": "1 kit", "confidence": 0.80},
                ],
                "quantity": 2,
            },
            {
                "name": "tire pressure gauge",
                "tags": [{"tag": "automotive", "confidence": 0.90}],
                "attributes": [
                    {"key": "type", "value": "digital", "confidence": 0.72},
                    {"key": "color", "value": "black", "confidence": 0.87},
                ],
                "quantity": 1,
            },
        ],
    },
    # Plumbing & Home Repair (BASEMENT-03)
    {
        "box_id": "BASEMENT-03",
        "location": "basement, utility shelf",
        "items": [
            {
                "name": "pipe wrench",
                "tags": [{"tag": "tools", "confidence": 0.92}, {"tag": "plumbing", "confidence": 0.89}],
                "attributes": [
                    {"key": "size", "value": "14 inch", "confidence": 0.81},
                    {"key": "material", "value": "steel", "confidence": 0.82},
                    {"key": "color", "value": "black", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "PVC pipes",
                "tags": [{"tag": "plumbing", "confidence": 0.93}],
                "attributes": [
                    {"key": "diameter", "value": "1 inch", "confidence": 0.74},
                    {"key": "quantity", "value": "6 pieces", "confidence": 0.77},
                    {"key": "length", "value": "varying", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "fittings",
                "tags": [{"tag": "plumbing", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "elbows, tees", "confidence": 0.71},
                    {"key": "material", "value": "PVC", "confidence": 0.80},
                    {"key": "quantity", "value": "20+ pieces", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "plunger",
                "tags": [{"tag": "plumbing", "confidence": 0.92}],
                "attributes": [
                    {"key": "type", "value": "cup plunger", "confidence": 0.81},
                    {"key": "color", "value": "red", "confidence": 0.88},
                    {"key": "quantity", "value": "2 plungers", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "caulk gun",
                "tags": [{"tag": "tools", "confidence": 0.88}, {"tag": "plumbing", "confidence": 0.75}],
                "attributes": [
                    {"key": "type", "value": "standard", "confidence": 0.77},
                    {"key": "color", "value": "yellow", "confidence": 0.84},
                ],
                "quantity": 1,
            },
            {
                "name": "caulk",
                "tags": [{"tag": "plumbing", "confidence": 0.90}],
                "attributes": [
                    {"key": "type", "value": "silicone and acrylic", "confidence": 0.68},
                    {"key": "color", "value": "white", "confidence": 0.87},
                    {"key": "quantity", "value": "6 tubes", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "drywall patches",
                "tags": [{"tag": "tools", "confidence": 0.87}],
                "attributes": [
                    {"key": "size", "value": "assorted", "confidence": 0.72},
                    {"key": "quantity", "value": "10 patches", "confidence": 0.76},
                ],
                "quantity": 1,
            },
            {
                "name": "spackle",
                "tags": [{"tag": "tools", "confidence": 0.88}],
                "attributes": [
                    {"key": "type", "value": "joint compound", "confidence": 0.71},
                    {"key": "quantity", "value": "1 large container", "confidence": 0.79},
                    {"key": "color", "value": "white", "confidence": 0.89},
                ],
                "quantity": 1,
            },
        ],
    },
    # Bedding & Bath (ATTIC-03)
    {
        "box_id": "ATTIC-03",
        "location": "attic, linen storage",
        "items": [
            {
                "name": "bed sheets",
                "tags": [{"tag": "bedding", "confidence": 0.94}],
                "attributes": [
                    {"key": "material", "value": "cotton", "confidence": 0.75},
                    {"key": "color", "value": "white", "confidence": 0.92},
                    {"key": "sets", "value": "3 sets", "confidence": 0.81},
                ],
                "quantity": 1,
            },
            {
                "name": "bed sheets",
                "tags": [{"tag": "bedding", "confidence": 0.94}],
                "attributes": [
                    {"key": "material", "value": "cotton blend", "confidence": 0.68},
                    {"key": "color", "value": "blue", "confidence": 0.90},
                    {"key": "sets", "value": "2 sets", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "pillows",
                "tags": [{"tag": "bedding", "confidence": 0.93}],
                "attributes": [
                    {"key": "quantity", "value": "4 pillows", "confidence": 0.84},
                    {"key": "material", "value": "memory foam", "confidence": 0.65},
                    {"key": "color", "value": "white", "confidence": 0.89},
                ],
                "quantity": 1,
            },
            {
                "name": "comforter",
                "tags": [{"tag": "bedding", "confidence": 0.93}],
                "attributes": [
                    {"key": "size", "value": "queen", "confidence": 0.78},
                    {"key": "material", "value": "polyester", "confidence": 0.71},
                    {"key": "color", "value": "beige", "confidence": 0.87},
                ],
                "quantity": 2,
            },
            {
                "name": "towels",
                "tags": [{"tag": "bath", "confidence": 0.93}],
                "attributes": [
                    {"key": "type", "value": "bath and hand towels", "confidence": 0.80},
                    {"key": "color", "value": "gray", "confidence": 0.88},
                    {"key": "quantity", "value": "12 towels", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "bath mat",
                "tags": [{"tag": "bath", "confidence": 0.92}],
                "attributes": [
                    {"key": "material", "value": "microfiber", "confidence": 0.69},
                    {"key": "color", "value": "navy", "confidence": 0.86},
                    {"key": "quantity", "value": "3 mats", "confidence": 0.81},
                ],
                "quantity": 1,
            },
            {
                "name": "shower curtain",
                "tags": [{"tag": "bath", "confidence": 0.91}],
                "attributes": [
                    {"key": "material", "value": "vinyl", "confidence": 0.74},
                    {"key": "color", "value": "clear", "confidence": 0.85},
                    {"key": "quantity", "value": "2 curtains", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "bath towel set",
                "tags": [{"tag": "bath", "confidence": 0.92}],
                "attributes": [
                    {"key": "color", "value": "white", "confidence": 0.89},
                    {"key": "quantity", "value": "2 sets", "confidence": 0.80},
                    {"key": "material", "value": "cotton", "confidence": 0.76},
                ],
                "quantity": 1,
            },
            {
                "name": "wash cloth",
                "tags": [{"tag": "bath", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "cotton", "confidence": 0.78},
                    {"key": "quantity", "value": "8 cloths", "confidence": 0.81},
                    {"key": "color", "value": "white", "confidence": 0.88},
                ],
                "quantity": 1,
            },
            {
                "name": "shower caddy",
                "tags": [{"tag": "bath", "confidence": 0.89}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.81},
                    {"key": "color", "value": "white", "confidence": 0.85},
                    {"key": "shelves", "value": "3 tiers", "confidence": 0.76},
                ],
                "quantity": 1,
            },
            {
                "name": "shower head",
                "tags": [{"tag": "bath", "confidence": 0.88}],
                "attributes": [
                    {"key": "type", "value": "rainfall showerhead", "confidence": 0.70},
                    {"key": "material", "value": "chrome", "confidence": 0.77},
                    {"key": "color", "value": "silver", "confidence": 0.84},
                ],
                "quantity": 1,
            },
            {
                "name": "soap holder",
                "tags": [{"tag": "bath", "confidence": 0.87}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.79},
                    {"key": "quantity", "value": "3 holders", "confidence": 0.78},
                    {"key": "color", "value": "white", "confidence": 0.86},
                ],
                "quantity": 1,
            },
            {
                "name": "bathroom scale",
                "tags": [{"tag": "bath", "confidence": 0.88}],
                "attributes": [
                    {"key": "type", "value": "digital", "confidence": 0.75},
                    {"key": "color", "value": "white", "confidence": 0.84},
                    {"key": "condition", "value": "works well", "confidence": 0.72},
                ],
                "quantity": 1,
            },
        ],
    },
    # Miscellaneous Storage (STORAGE-02)
    {
        "box_id": "STORAGE-02",
        "location": "storage shed, high shelf",
        "items": [
            {
                "name": "photo albums",
                "tags": [{"tag": "storage", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "6 albums", "confidence": 0.76},
                    {"key": "era", "value": "1990s-2000s", "confidence": 0.69},
                    {"key": "condition", "value": "good", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "old computer",
                "tags": [{"tag": "electronics", "confidence": 0.88}, {"tag": "storage", "confidence": 0.81}],
                "attributes": [
                    {"key": "type", "value": "desktop", "confidence": 0.75},
                    {"key": "condition", "value": "may not power on", "confidence": 0.64},
                    {"key": "color", "value": "beige", "confidence": 0.83},
                ],
                "quantity": 1,
                "confidence": "uncertain",
            },
            {
                "name": "suitcase",
                "tags": [{"tag": "storage", "confidence": 0.92}],
                "attributes": [
                    {"key": "quantity", "value": "2 cases", "confidence": 0.82},
                    {"key": "size", "value": "medium and large", "confidence": 0.70},
                    {"key": "color", "value": "black", "confidence": 0.89},
                ],
                "quantity": 1,
            },
            {
                "name": "storage bins",
                "tags": [{"tag": "storage", "confidence": 0.93}],
                "attributes": [
                    {"key": "material", "value": "plastic with lids", "confidence": 0.82},
                    {"key": "quantity", "value": "8 bins", "confidence": 0.84},
                    {"key": "size", "value": "large", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "boxes",
                "tags": [{"tag": "storage", "confidence": 0.90}],
                "attributes": [
                    {"key": "type", "value": "cardboard moving boxes", "confidence": 0.73},
                    {"key": "quantity", "value": "10 boxes", "confidence": 0.79},
                    {"key": "size", "value": "assorted", "confidence": 0.74},
                ],
                "quantity": 1,
            },
            {
                "name": "packing tape",
                "tags": [{"tag": "storage", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "5 rolls", "confidence": 0.85},
                    {"key": "color", "value": "brown", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "bubble wrap",
                "tags": [{"tag": "storage", "confidence": 0.88}],
                "attributes": [
                    {"key": "quantity", "value": "1 roll", "confidence": 0.80},
                    {"key": "bubble_size", "value": "medium", "confidence": 0.68},
                    {"key": "length", "value": "50 feet", "confidence": 0.72},
                ],
                "quantity": 1,
            },
            {
                "name": "packing peanuts",
                "tags": [{"tag": "storage", "confidence": 0.87}],
                "attributes": [
                    {"key": "quantity", "value": "1 large bag", "confidence": 0.79},
                    {"key": "type", "value": "loose fill", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "labels and markers",
                "tags": [{"tag": "storage", "confidence": 0.89}],
                "attributes": [
                    {"key": "items", "value": "label makers, permanent markers", "confidence": 0.71},
                    {"key": "quantity", "value": "assorted", "confidence": 0.76},
                ],
                "quantity": 1,
            },
        ],
    },
    # Hardware & Fasteners (STORAGE-03)
    {
        "box_id": "STORAGE-03",
        "location": "storage shed, lower shelf",
        "items": [
            {
                "name": "bolt assortment",
                "tags": [{"tag": "hardware", "confidence": 0.92}],
                "attributes": [
                    {"key": "size", "value": "various sizes", "confidence": 0.74},
                    {"key": "material", "value": "steel", "confidence": 0.80},
                    {"key": "quantity", "value": "500+ pieces", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "nuts",
                "tags": [{"tag": "hardware", "confidence": 0.91}],
                "attributes": [
                    {"key": "size", "value": "assorted", "confidence": 0.73},
                    {"key": "material", "value": "steel", "confidence": 0.79},
                    {"key": "quantity", "value": "500+ pieces", "confidence": 0.71},
                ],
                "quantity": 1,
            },
            {
                "name": "washers",
                "tags": [{"tag": "hardware", "confidence": 0.90}],
                "attributes": [
                    {"key": "size", "value": "various", "confidence": 0.72},
                    {"key": "quantity", "value": "bag", "confidence": 0.77},
                ],
                "quantity": 2,
            },
            {
                "name": "hinge",
                "tags": [{"tag": "hardware", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "brass", "confidence": 0.68},
                    {"key": "quantity", "value": "6 hinges", "confidence": 0.76},
                    {"key": "size", "value": "2 inch", "confidence": 0.70},
                ],
                "quantity": 1,
            },
            {
                "name": "hook and eye",
                "tags": [{"tag": "hardware", "confidence": 0.88}],
                "attributes": [
                    {"key": "material", "value": "steel", "confidence": 0.77},
                    {"key": "quantity", "value": "20 sets", "confidence": 0.74},
                ],
                "quantity": 1,
            },
            {
                "name": "chain",
                "tags": [{"tag": "hardware", "confidence": 0.89}],
                "attributes": [
                    {"key": "type", "value": "link chain", "confidence": 0.75},
                    {"key": "length", "value": "50 feet", "confidence": 0.71},
                    {"key": "thickness", "value": "light duty", "confidence": 0.66},
                ],
                "quantity": 1,
            },
            {
                "name": "anchor",
                "tags": [{"tag": "hardware", "confidence": 0.87}],
                "attributes": [
                    {"key": "type", "value": "wall anchors", "confidence": 0.74},
                    {"key": "quantity", "value": "50 anchors", "confidence": 0.77},
                    {"key": "size", "value": "assorted", "confidence": 0.68},
                ],
                "quantity": 1,
            },
        ],
    },
    # Lighting & Lamps (ATTIC-04)
    {
        "box_id": "ATTIC-04",
        "location": "attic, west corner",
        "items": [
            {
                "name": "table lamp",
                "tags": [{"tag": "lighting", "confidence": 0.93}],
                "attributes": [
                    {"key": "style", "value": "brass base", "confidence": 0.71},
                    {"key": "color", "value": "brass", "confidence": 0.87},
                    {"key": "condition", "value": "works", "confidence": 0.77},
                ],
                "quantity": 2,
            },
            {
                "name": "floor lamp",
                "tags": [{"tag": "lighting", "confidence": 0.92}],
                "attributes": [
                    {"key": "style", "value": "arc lamp", "confidence": 0.68},
                    {"key": "color", "value": "black", "confidence": 0.89},
                    {"key": "condition", "value": "missing shade", "confidence": 0.72},
                ],
                "quantity": 1,
                "confidence": "uncertain",
            },
            {
                "name": "desk lamp",
                "tags": [{"tag": "lighting", "confidence": 0.91}, {"tag": "office", "confidence": 0.78}],
                "attributes": [
                    {"key": "type", "value": "adjustable", "confidence": 0.76},
                    {"key": "color", "value": "white", "confidence": 0.88},
                    {"key": "material", "value": "plastic", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "ceiling light fixture",
                "tags": [{"tag": "lighting", "confidence": 0.89}],
                "attributes": [
                    {"key": "type", "value": "pendant", "confidence": 0.69},
                    {"key": "color", "value": "chrome", "confidence": 0.81},
                    {"key": "socket_type", "value": "E26", "confidence": 0.64},
                ],
                "quantity": 1,
            },
            {
                "name": "light bulb",
                "tags": [{"tag": "lighting", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "LED", "confidence": 0.87},
                    {"key": "wattage", "value": "60W equivalent", "confidence": 0.73},
                    {"key": "quantity", "value": "6 bulbs", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "light bulb",
                "tags": [{"tag": "lighting", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "incandescent", "confidence": 0.77},
                    {"key": "wattage", "value": "40W", "confidence": 0.70},
                    {"key": "quantity", "value": "4 bulbs", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "lamp shade",
                "tags": [{"tag": "lighting", "confidence": 0.88}],
                "attributes": [
                    {"key": "style", "value": "fabric", "confidence": 0.72},
                    {"key": "color", "value": "beige", "confidence": 0.84},
                    {"key": "quantity", "value": "3 shades", "confidence": 0.76},
                ],
                "quantity": 1,
            },
        ],
    },
    # Pet Supplies (CLOSET-03)
    {
        "box_id": "CLOSET-03",
        "location": "closet, bottom shelf",
        "items": [
            {
                "name": "dog collar",
                "tags": [{"tag": "pet", "confidence": 0.91}],
                "attributes": [
                    {"key": "size", "value": "large", "confidence": 0.76},
                    {"key": "material", "value": "nylon", "confidence": 0.79},
                    {"key": "color", "value": "red", "confidence": 0.87},
                ],
                "quantity": 2,
            },
            {
                "name": "leash",
                "tags": [{"tag": "pet", "confidence": 0.92}],
                "attributes": [
                    {"key": "length", "value": "6 feet", "confidence": 0.81},
                    {"key": "material", "value": "nylon", "confidence": 0.78},
                    {"key": "color", "value": "black", "confidence": 0.89},
                ],
                "quantity": 1,
            },
            {
                "name": "dog bed",
                "tags": [{"tag": "pet", "confidence": 0.90}],
                "attributes": [
                    {"key": "size", "value": "large", "confidence": 0.74},
                    {"key": "color", "value": "gray", "confidence": 0.85},
                    {"key": "material", "value": "canvas", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "cat carrier",
                "tags": [{"tag": "pet", "confidence": 0.91}],
                "attributes": [
                    {"key": "material", "value": "plastic", "confidence": 0.82},
                    {"key": "color", "value": "blue", "confidence": 0.86},
                    {"key": "size", "value": "medium", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "pet food bowl",
                "tags": [{"tag": "pet", "confidence": 0.90}],
                "attributes": [
                    {"key": "material", "value": "stainless steel", "confidence": 0.81},
                    {"key": "quantity", "value": "4 bowls", "confidence": 0.80},
                    {"key": "size", "value": "large", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "pet toys",
                "tags": [{"tag": "pet", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "8 toys", "confidence": 0.76},
                    {"key": "types", "value": "balls, chews, ropes", "confidence": 0.71},
                ],
                "quantity": 1,
            },
            {
                "name": "pet grooming supplies",
                "tags": [{"tag": "pet", "confidence": 0.88}],
                "attributes": [
                    {"key": "items", "value": "brush, comb, nail clippers", "confidence": 0.69},
                    {"key": "condition", "value": "good", "confidence": 0.74},
                ],
                "quantity": 1,
            },
        ],
    },
    # Sports & Fitness (GARAGE-04)
    {
        "box_id": "GARAGE-04",
        "location": "garage, upper storage rack",
        "items": [
            {
                "name": "tennis racket",
                "tags": [{"tag": "sports", "confidence": 0.93}],
                "attributes": [
                    {"key": "brand", "value": "Prince", "confidence": 0.67},
                    {"key": "color", "value": "black and white", "confidence": 0.84},
                    {"key": "condition", "value": "good", "confidence": 0.75},
                ],
                "quantity": 1,
            },
            {
                "name": "golf clubs",
                "tags": [{"tag": "sports", "confidence": 0.94}],
                "attributes": [
                    {"key": "set_type", "value": "full set", "confidence": 0.72},
                    {"key": "brand", "value": "Callaway", "confidence": 0.65},
                    {"key": "condition", "value": "used but good", "confidence": 0.71},
                ],
                "quantity": 1,
            },
            {
                "name": "golf bag",
                "tags": [{"tag": "sports", "confidence": 0.92}],
                "attributes": [
                    {"key": "color", "value": "black", "confidence": 0.88},
                    {"key": "material", "value": "nylon", "confidence": 0.75},
                    {"key": "pockets", "value": "multiple", "confidence": 0.74},
                ],
                "quantity": 1,
            },
            {
                "name": "fishing rod",
                "tags": [{"tag": "sports", "confidence": 0.92}],
                "attributes": [
                    {"key": "type", "value": "spinning", "confidence": 0.76},
                    {"key": "length", "value": "6.5 feet", "confidence": 0.71},
                    {"key": "color", "value": "silver", "confidence": 0.82},
                ],
                "quantity": 2,
            },
            {
                "name": "fishing reel",
                "tags": [{"tag": "sports", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "spincast", "confidence": 0.69},
                    {"key": "color", "value": "black", "confidence": 0.86},
                ],
                "quantity": 2,
            },
            {
                "name": "fishing tackle box",
                "tags": [{"tag": "sports", "confidence": 0.90}],
                "attributes": [
                    {"key": "size", "value": "large", "confidence": 0.75},
                    {"key": "color", "value": "green", "confidence": 0.83},
                    {"key": "material", "value": "plastic", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "badminton racket",
                "tags": [{"tag": "sports", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "2 rackets", "confidence": 0.81},
                    {"key": "color", "value": "blue", "confidence": 0.85},
                    {"key": "material", "value": "aluminum", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "badminton shuttlecock",
                "tags": [{"tag": "sports", "confidence": 0.88}],
                "attributes": [
                    {"key": "quantity", "value": "12 pieces", "confidence": 0.76},
                    {"key": "type", "value": "nylon", "confidence": 0.72},
                ],
                "quantity": 1,
            },
            {
                "name": "ping pong paddle",
                "tags": [{"tag": "sports", "confidence": 0.88}],
                "attributes": [
                    {"key": "quantity", "value": "4 paddles", "confidence": 0.79},
                    {"key": "color", "value": "black and red", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "ping pong ball",
                "tags": [{"tag": "sports", "confidence": 0.87}],
                "attributes": [
                    {"key": "quantity", "value": "40 balls", "confidence": 0.77},
                    {"key": "color", "value": "white and orange", "confidence": 0.81},
                ],
                "quantity": 1,
            },
        ],
    },
    # Electronics Cables & Adapters (STORAGE-04)
    {
        "box_id": "STORAGE-04",
        "location": "storage shelf, electronics bin",
        "items": [
            {
                "name": "VGA cable",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "length", "value": "15 feet", "confidence": 0.76},
                    {"key": "color", "value": "gray", "confidence": 0.85},
                    {"key": "quantity", "value": "2 cables", "confidence": 0.81},
                ],
                "quantity": 1,
            },
            {
                "name": "DisplayPort cable",
                "tags": [{"tag": "electronics", "confidence": 0.93}],
                "attributes": [
                    {"key": "length", "value": "6 feet", "confidence": 0.81},
                    {"key": "color", "value": "black", "confidence": 0.88},
                    {"key": "condition", "value": "good", "confidence": 0.76},
                ],
                "quantity": 1,
            },
            {
                "name": "3.5mm audio cable",
                "tags": [{"tag": "electronics", "confidence": 0.91}],
                "attributes": [
                    {"key": "length", "value": "10 feet", "confidence": 0.74},
                    {"key": "color", "value": "black", "confidence": 0.89},
                    {"key": "quantity", "value": "3 cables", "confidence": 0.79},
                ],
                "quantity": 1,
            },
            {
                "name": "USB adapter",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "type", "value": "USB 2.0", "confidence": 0.75},
                    {"key": "quantity", "value": "6 adapters", "confidence": 0.80},
                    {"key": "color", "value": "black", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "power adapter",
                "tags": [{"tag": "electronics", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "laptop AC adapter", "confidence": 0.68},
                    {"key": "wattage", "value": "45W", "confidence": 0.69},
                    {"key": "quantity", "value": "2 adapters", "confidence": 0.76},
                ],
                "quantity": 1,
            },
            {
                "name": "audio splitter",
                "tags": [{"tag": "electronics", "confidence": 0.89}],
                "attributes": [
                    {"key": "type", "value": "3.5mm", "confidence": 0.76},
                    {"key": "quantity", "value": "3 splitters", "confidence": 0.77},
                ],
                "quantity": 1,
            },
            {
                "name": "cable organizer",
                "tags": [{"tag": "electronics", "confidence": 0.88}],
                "attributes": [
                    {"key": "material", "value": "rubber", "confidence": 0.80},
                    {"key": "quantity", "value": "10 pieces", "confidence": 0.81},
                    {"key": "color", "value": "black", "confidence": 0.87},
                ],
                "quantity": 1,
            },
            {
                "name": "USB extension cable",
                "tags": [{"tag": "electronics", "confidence": 0.91}],
                "attributes": [
                    {"key": "length", "value": "15 feet", "confidence": 0.75},
                    {"key": "color", "value": "white", "confidence": 0.86},
                    {"key": "type", "value": "USB 3.0", "confidence": 0.68},
                ],
                "quantity": 1,
            },
        ],
    },
    # Office Electronics (BASEMENT-04)
    {
        "box_id": "BASEMENT-04",
        "location": "basement, office corner",
        "items": [
            {
                "name": "keyboard",
                "tags": [{"tag": "electronics", "confidence": 0.93}, {"tag": "office", "confidence": 0.88}],
                "attributes": [
                    {"key": "type", "value": "mechanical", "confidence": 0.69},
                    {"key": "color", "value": "black", "confidence": 0.89},
                    {"key": "brand", "value": "Corsair", "confidence": 0.64},
                ],
                "quantity": 1,
            },
            {
                "name": "mouse",
                "tags": [{"tag": "electronics", "confidence": 0.92}, {"tag": "office", "confidence": 0.87}],
                "attributes": [
                    {"key": "type", "value": "wireless", "confidence": 0.77},
                    {"key": "color", "value": "black", "confidence": 0.90},
                    {"key": "brand", "value": "Logitech", "confidence": 0.65},
                ],
                "quantity": 2,
            },
            {
                "name": "monitor",
                "tags": [{"tag": "electronics", "confidence": 0.94}, {"tag": "office", "confidence": 0.89}],
                "attributes": [
                    {"key": "size", "value": "24 inch", "confidence": 0.76},
                    {"key": "resolution", "value": "1920x1080", "confidence": 0.71},
                    {"key": "color", "value": "black", "confidence": 0.88},
                ],
                "quantity": 1,
            },
            {
                "name": "webcam",
                "tags": [{"tag": "electronics", "confidence": 0.91}],
                "attributes": [
                    {"key": "resolution", "value": "1080p", "confidence": 0.74},
                    {"key": "color", "value": "black", "confidence": 0.87},
                    {"key": "brand", "value": "Logitech", "confidence": 0.63},
                ],
                "quantity": 1,
            },
            {
                "name": "microphone",
                "tags": [{"tag": "electronics", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "USB condenser", "confidence": 0.68},
                    {"key": "color", "value": "black", "confidence": 0.86},
                    {"key": "with_stand", "value": "yes", "confidence": 0.73},
                ],
                "quantity": 1,
            },
            {
                "name": "desk speaker",
                "tags": [{"tag": "electronics", "confidence": 0.90}],
                "attributes": [
                    {"key": "type", "value": "active speaker", "confidence": 0.71},
                    {"key": "color", "value": "black", "confidence": 0.88},
                    {"key": "quantity", "value": "1 pair", "confidence": 0.80},
                ],
                "quantity": 1,
            },
            {
                "name": "surge protector",
                "tags": [{"tag": "electronics", "confidence": 0.92}],
                "attributes": [
                    {"key": "outlet_count", "value": "6 outlets", "confidence": 0.84},
                    {"key": "color", "value": "white", "confidence": 0.87},
                    {"key": "with_usb", "value": "yes", "confidence": 0.78},
                ],
                "quantity": 2,
            },
            {
                "name": "monitor stand",
                "tags": [{"tag": "office", "confidence": 0.88}],
                "attributes": [
                    {"key": "material", "value": "metal", "confidence": 0.76},
                    {"key": "color", "value": "black", "confidence": 0.87},
                    {"key": "adjustable", "value": "yes", "confidence": 0.71},
                ],
                "quantity": 1,
            },
        ],
    },
    # Hobby & Collectibles (CLOSET-04)
    {
        "box_id": "CLOSET-04",
        "location": "closet, upper shelf",
        "items": [
            {
                "name": "vinyl records",
                "tags": [{"tag": "collectible", "confidence": 0.90}],
                "attributes": [
                    {"key": "quantity", "value": "25 records", "confidence": 0.73},
                    {"key": "era", "value": "1970s-1980s", "confidence": 0.68},
                    {"key": "condition", "value": "played but good", "confidence": 0.65},
                ],
                "quantity": 1,
            },
            {
                "name": "vinyl record player",
                "tags": [{"tag": "electronics", "confidence": 0.88}, {"tag": "collectible", "confidence": 0.81}],
                "attributes": [
                    {"key": "brand", "value": "Audio-Technica", "confidence": 0.66},
                    {"key": "color", "value": "black", "confidence": 0.85},
                    {"key": "condition", "value": "works well", "confidence": 0.74},
                ],
                "quantity": 1,
            },
            {
                "name": "comic books",
                "tags": [{"tag": "collectible", "confidence": 0.89}],
                "attributes": [
                    {"key": "quantity", "value": "30 issues", "confidence": 0.72},
                    {"key": "publishers", "value": "Marvel, DC", "confidence": 0.70},
                    {"key": "condition", "value": "fair to good", "confidence": 0.66},
                ],
                "quantity": 1,
            },
            {
                "name": "trading cards",
                "tags": [{"tag": "collectible", "confidence": 0.88}],
                "attributes": [
                    {"key": "type", "value": "sports cards", "confidence": 0.71},
                    {"key": "quantity", "value": "500+ cards", "confidence": 0.69},
                    {"key": "eras", "value": "mixed", "confidence": 0.67},
                ],
                "quantity": 1,
            },
            {
                "name": "model car",
                "tags": [{"tag": "collectible", "confidence": 0.87}],
                "attributes": [
                    {"key": "scale", "value": "1:43", "confidence": 0.72},
                    {"key": "quantity", "value": "12 models", "confidence": 0.75},
                    {"key": "condition", "value": "boxed", "confidence": 0.70},
                ],
                "quantity": 1,
            },
            {
                "name": "stamp collection",
                "tags": [{"tag": "collectible", "confidence": 0.86}],
                "attributes": [
                    {"key": "quantity", "value": "album with 500+ stamps", "confidence": 0.68},
                    {"key": "origins", "value": "worldwide", "confidence": 0.66},
                    {"key": "condition", "value": "well preserved", "confidence": 0.71},
                ],
                "quantity": 1,
            },
            {
                "name": "coin collection",
                "tags": [{"tag": "collectible", "confidence": 0.86}],
                "attributes": [
                    {"key": "quantity", "value": "100+ coins", "confidence": 0.70},
                    {"key": "types", "value": "US and foreign", "confidence": 0.68},
                    {"key": "condition", "value": "various", "confidence": 0.65},
                ],
                "quantity": 1,
            },
            {
                "name": "poster",
                "tags": [{"tag": "collectible", "confidence": 0.85}],
                "attributes": [
                    {"key": "subject", "value": "movie and music", "confidence": 0.71},
                    {"key": "quantity", "value": "8 posters", "confidence": 0.74},
                    {"key": "condition", "value": "rolled in tube", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "figurine",
                "tags": [{"tag": "collectible", "confidence": 0.86}],
                "attributes": [
                    {"key": "type", "value": "ceramic", "confidence": 0.72},
                    {"key": "quantity", "value": "15 pieces", "confidence": 0.73},
                    {"key": "theme", "value": "wildlife", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "pressed flowers",
                "tags": [{"tag": "collectible", "confidence": 0.82}],
                "attributes": [
                    {"key": "display", "value": "framed", "confidence": 0.69},
                    {"key": "quantity", "value": "6 frames", "confidence": 0.72},
                    {"key": "condition", "value": "preserved", "confidence": 0.70},
                ],
                "quantity": 1,
            },
        ],
    },
    # Miscellaneous Supplies (STORAGE-05)
    {
        "box_id": "STORAGE-05",
        "location": "storage shed, overflow shelf",
        "items": [
            {
                "name": "cleaning supplies",
                "tags": [{"tag": "supplies", "confidence": 0.91}],
                "attributes": [
                    {"key": "items", "value": "bleach, ammonia, disinfectant", "confidence": 0.72},
                    {"key": "quantity", "value": "variety pack", "confidence": 0.74},
                ],
                "quantity": 1,
            },
            {
                "name": "paper towel",
                "tags": [{"tag": "supplies", "confidence": 0.90}],
                "attributes": [
                    {"key": "quantity", "value": "12 pack", "confidence": 0.82},
                    {"key": "color", "value": "white", "confidence": 0.88},
                    {"key": "brand", "value": "Bounty", "confidence": 0.66},
                ],
                "quantity": 1,
            },
            {
                "name": "toilet paper",
                "tags": [{"tag": "supplies", "confidence": 0.91}],
                "attributes": [
                    {"key": "quantity", "value": "24 pack", "confidence": 0.84},
                    {"key": "ply", "value": "2-ply", "confidence": 0.79},
                    {"key": "brand", "value": "Charmin", "confidence": 0.67},
                ],
                "quantity": 1,
            },
            {
                "name": "trash bag",
                "tags": [{"tag": "supplies", "confidence": 0.90}],
                "attributes": [
                    {"key": "size", "value": "large", "confidence": 0.80},
                    {"key": "quantity", "value": "30 bags", "confidence": 0.81},
                    {"key": "color", "value": "black", "confidence": 0.86},
                ],
                "quantity": 1,
            },
            {
                "name": "plastic storage bag",
                "tags": [{"tag": "supplies", "confidence": 0.89}],
                "attributes": [
                    {"key": "size", "value": "gallon and quart", "confidence": 0.75},
                    {"key": "quantity", "value": "60 bags", "confidence": 0.79},
                    {"key": "type", "value": "freezer bag", "confidence": 0.71},
                ],
                "quantity": 1,
            },
            {
                "name": "sponge",
                "tags": [{"tag": "supplies", "confidence": 0.88}],
                "attributes": [
                    {"key": "quantity", "value": "8 sponges", "confidence": 0.80},
                    {"key": "type", "value": "scrubbing", "confidence": 0.76},
                    {"key": "color", "value": "yellow and green", "confidence": 0.82},
                ],
                "quantity": 1,
            },
            {
                "name": "rubber glove",
                "tags": [{"tag": "supplies", "confidence": 0.88}],
                "attributes": [
                    {"key": "quantity", "value": "3 pairs", "confidence": 0.81},
                    {"key": "size", "value": "large", "confidence": 0.76},
                    {"key": "color", "value": "yellow", "confidence": 0.84},
                ],
                "quantity": 1,
            },
            {
                "name": "laundry detergent",
                "tags": [{"tag": "supplies", "confidence": 0.91}],
                "attributes": [
                    {"key": "type", "value": "liquid", "confidence": 0.81},
                    {"key": "quantity", "value": "64 oz bottle", "confidence": 0.78},
                    {"key": "brand", "value": "Tide", "confidence": 0.68},
                ],
                "quantity": 1,
            },
            {
                "name": "fabric softener",
                "tags": [{"tag": "supplies", "confidence": 0.88}],
                "attributes": [
                    {"key": "type", "value": "dryer sheets", "confidence": 0.80},
                    {"key": "quantity", "value": "250 sheets", "confidence": 0.79},
                    {"key": "scent", "value": "fresh linen", "confidence": 0.72},
                ],
                "quantity": 1,
            },
            {
                "name": "stain remover",
                "tags": [{"tag": "supplies", "confidence": 0.87}],
                "attributes": [
                    {"key": "type", "value": "pre-wash spray", "confidence": 0.76},
                    {"key": "quantity", "value": "2 bottles", "confidence": 0.77},
                    {"key": "brand", "value": "Shout", "confidence": 0.65},
                ],
                "quantity": 1,
            },
        ],
    },
]


def main():
    if DB_FILE.exists():
        print(f"Deleting existing {DB_FILE}...")
        DB_FILE.unlink()

    print("Initializing DB...")
    db.init_db()

    total_items = 0
    for box in BOXES:
        print(f"Seeding {box['box_id']} ({len(box['items'])} items)...", end=" ", flush=True)
        result = db.save_box(
            box_id=box["box_id"],
            location=box["location"],
            items=box["items"],
        )
        total_items += result['saved']
        tag_summary = sorted({t["tag"] for item in box["items"] for t in item["tags"]})
        print(f"saved {result['saved']} items — tags: {', '.join(tag_summary)}")

    print(f"\nDone. Seeded {total_items} total items across {len(BOXES)} boxes.")
    print("Run: python web_app.py")
    print("Then open: http://127.0.0.1:47821")


if __name__ == "__main__":
    main()
