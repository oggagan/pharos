"""Tiny loader for the synthetic pharmacy data (JSON files in tools/data/)."""
import json
from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).resolve().parent / "data"


@lru_cache(maxsize=None)
def load(name: str):
    return json.loads((_DATA / f"{name}.json").read_text(encoding="utf-8"))
