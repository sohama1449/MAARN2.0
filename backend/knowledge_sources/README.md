# Knowledge sources

AgriMind AI ships with an **empty** knowledge base. Administrators add documents through
**Admin → Knowledge documents** (PDF, .txt or .md). Every document must record its
title and publisher (and ideally a source URL and year), and those details are shown
as citations in every answer.

Suitable sources: ICAR institutes, State Agricultural Universities, Krishi Vigyan Kendras,
state/central agriculture departments, official scheme guidelines (tag the topic `scheme`
so the Government Scheme agent can use them).

Scanned PDFs without a text layer must be OCR-processed before upload.

## Reference crops (optional bulk import)

`python -m app.cli import-crops crops.json` accepts a JSON list like the template below.
Fill it only with values taken from the cited source.

```json
[
  {
    "name": "<crop name>",
    "scientific_name": "<optional>",
    "category": "<cereal | pulse | oilseed | vegetable | ...>",
    "seasons": ["<kharif|rabi|zaid>"],
    "duration_days_min": null,
    "duration_days_max": null,
    "growth_stages": ["<stage 1>", "<stage 2>"],
    "ph_min": null, "ph_max": null,
    "temp_min_c": null, "temp_max_c": null,
    "rainfall_min_mm": null, "rainfall_max_mm": null,
    "suitable_soils": [],
    "source_title": "<REQUIRED: document the values come from>",
    "source_publisher": "<publisher>",
    "source_url": "<url>",
    "varieties": [
      {"name": "<variety>", "duration_days": null, "recommended_states": [], "source_title": "<REQUIRED>"}
    ]
  }
]
```
