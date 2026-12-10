"""Clasificador Geográfico Estadístico 2025 (INEC)."""
import json
from pathlib import Path

ECUADOR = json.loads(Path(__file__).with_name('ecuador.json').read_text(encoding='utf-8'))
