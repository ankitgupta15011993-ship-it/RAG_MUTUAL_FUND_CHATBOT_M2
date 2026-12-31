"""Load intent rules and fixed-response templates from config."""

from functools import lru_cache
from pathlib import Path

import yaml

from app.config import CONFIG_DIR
from app.text import contains_url, count_sentences

REQUIRED_RESPONSE_KEYS = (
    "refusal", "performance", "pii_blocked", "clarification",
    "out_of_scope", "not_found", "ui",
)
MAX_SENTENCES = 3


def _load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML mapping in {path.name}")
    return data


def _walk_messages(node, trail: str) -> list[tuple[str, str]]:
    if isinstance(node, str):
        return [(trail, node)]
    if isinstance(node, dict):
        items = []
        for key, value in node.items():
            items.extend(_walk_messages(value, f"{trail}.{key}" if trail else key))
        return items
    if isinstance(node, list):
        items = []
        for i, value in enumerate(node):
            items.extend(_walk_messages(value, f"{trail}[{i}]"))
        return items
    raise ValueError(f"Unexpected value at {trail}")


def _validate_responses(data: dict) -> None:
    for key in REQUIRED_RESPONSE_KEYS:
        if key not in data:
            raise ValueError(f"Missing '{key}' in responses.yaml")
    ui = data["ui"]
    for field in ("welcome", "disclaimer", "examples"):
        if field not in ui:
            raise ValueError(f"Missing ui.{field} in responses.yaml")
    if len(ui["examples"]) != 3:
        raise ValueError("ui.examples must list exactly three questions")
    for trail, text in _walk_messages({k: v for k, v in data.items() if k != "ui"}, ""):
        message = " ".join(text.split())
        sample = message.replace("{candidates}", "HDFC NIFTY 50 Index Fund and HDFC BSE Sensex Index Fund")
        if count_sentences(sample) > MAX_SENTENCES:
            raise ValueError(f"{trail} exceeds {MAX_SENTENCES} sentences")
        if contains_url(sample):
            raise ValueError(f"{trail} contains a URL")


@lru_cache
def load_intents(config_dir: Path = CONFIG_DIR) -> dict:
    data = _load_yaml(config_dir / "intents.yaml")
    for key in ("advisory", "performance", "topics", "other_amcs", "unsupported_hdfc"):
        if key not in data:
            raise ValueError(f"Missing '{key}' in intents.yaml")
    return data


@lru_cache
def load_responses(config_dir: Path = CONFIG_DIR) -> dict:
    data = _load_yaml(config_dir / "responses.yaml")
    _validate_responses(data)
    return data
