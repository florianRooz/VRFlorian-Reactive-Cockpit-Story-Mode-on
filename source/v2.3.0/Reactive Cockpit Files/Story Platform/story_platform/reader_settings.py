"""Player output levels, independent of authored envelopes and system volume."""
import json
import math
from .config import APP_DIR
from .storage import atomic_write_json

SETTINGS_PATH = APP_DIR / "reader_settings.json"

def levels(path=SETTINGS_PATH):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    result = {}
    for key in ("music", "dialogue"):
        try:
            value = float(data.get(key, 80))
            if not math.isfinite(value):
                value = 80
        except (ValueError, TypeError, AttributeError):
            value = 80
        result[key] = max(0, min(100, value))
    return result

def save_levels(values, path=SETTINGS_PATH):
    atomic_write_json(path, {key: max(0, min(100, float(values[key]))) for key in ("music", "dialogue")})
