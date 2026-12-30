"""Scheme registry, source links, and the citation allowlist."""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from app.config import CONFIG_DIR
from app.models import Scheme, Sources

_HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
_UNSAFE_RE = re.compile(r"[\s\\\x00-\x1f\x7f]")
REQUIRED_LINKS = ("education_default", "education_costs", "amc_home")


def _load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass(frozen=True)
class Registry:
    schemes: tuple[Scheme, ...]
    sources: Sources

    def scheme(self, scheme_id: str) -> Scheme:
        for scheme in self.schemes:
            if scheme.id == scheme_id:
                return scheme
        raise KeyError(scheme_id)

    def is_allowed(self, url: str) -> bool:
        if any(url == s.url for s in self.schemes):
            return True
        if not url.startswith("https://") or _UNSAFE_RE.search(url):
            return False
        try:
            parts = urlsplit(url)
        except ValueError:
            return False
        # Comparing netloc rejects credentials and explicit ports.
        host = parts.netloc.lower()
        if not _HOST_RE.match(host):
            return False
        return any(
            host == d or host.endswith("." + d) for d in self.sources.allowed_domains
        )


def load_registry(config_dir: Path = CONFIG_DIR) -> Registry:
    raw = _load_yaml(config_dir / "schemes.yaml")["schemes"]
    schemes = tuple(Scheme(**s) for s in raw)
    sources = Sources(**_load_yaml(config_dir / "sources.yaml"))
    registry = Registry(schemes, sources)

    for field in ("id", "url"):
        values = [getattr(s, field) for s in schemes]
        if len(values) != len(set(values)):
            raise ValueError(f"Duplicate scheme {field} in schemes.yaml")
    aliases = [a.lower() for s in schemes for a in s.aliases]
    if len(aliases) != len(set(aliases)):
        raise ValueError("Duplicate alias in schemes.yaml")
    for s in schemes:
        if s.factsheet not in sources.factsheets:
            raise ValueError(f"Unknown factsheet for scheme {s.id}")
    for key in REQUIRED_LINKS:
        if key not in sources.links:
            raise ValueError(f"Missing link '{key}' in sources.yaml")
    for link in (*sources.factsheets.values(), *sources.links.values()):
        if not registry.is_allowed(link.url):
            raise ValueError(f"URL not allowed: {link.url}")
    return registry


@lru_cache
def get_registry() -> Registry:
    return load_registry()


def is_allowed_url(url: str) -> bool:
    return get_registry().is_allowed(url)
