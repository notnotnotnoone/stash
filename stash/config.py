import yaml
from pathlib import Path

_CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"
_cache: dict | None = None


def load() -> dict:
    global _cache
    if _cache is None:
        with open(_CONFIG_PATH) as f:
            _cache = yaml.safe_load(f)
    return _cache


def get(key: str) -> str:
    value = load().get(key)
    if not value:
        raise RuntimeError(f"Missing '{key}' in config.yaml")
    return value
