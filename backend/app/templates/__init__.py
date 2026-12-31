"""Workflows every new tenant starts with. Each JSON file is a complete, validated definition."""

import json
from pathlib import Path

from app.engine.definition import Definition

_FOLDER = Path(__file__).parent


def load_templates() -> list[dict]:
    templates = [
        json.loads(path.read_text(encoding="utf-8")) for path in sorted(_FOLDER.glob("*.json"))
    ]
    for template in templates:
        # Stored with every default filled in, the same form the API saves.
        definition = Definition.model_validate(template["definition"])
        template["definition"] = definition.model_dump(mode="json")
    return templates
