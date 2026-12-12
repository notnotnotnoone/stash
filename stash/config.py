import os
import yaml
from pathlib import Path

_CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"
_cache: dict | None = None


def load() -> dict:
    global _cache
    if _cache is None:
        if not _CONFIG_PATH.exists():
            _cache = {}
        else:
            with open(_CONFIG_PATH) as f:
                _cache = yaml.safe_load(f) or {}
    return _cache


_MISSING: object = object()


def get(key: str, default=_MISSING) -> str:
    """Get config value from config.yaml or environment variable.

    Environment variables take precedence over config.yaml.
    Pass default=None (or any value) to allow a missing key.
    """
    # Check environment first
    env_val = os.environ.get(key)
    if env_val:
        return env_val

    # Fall back to config.yaml
    value = load().get(key)
    if not value:
        if default is not _MISSING:
            return default
        raise RuntimeError(f"Missing '{key}' in config.yaml or environment")
    return value
