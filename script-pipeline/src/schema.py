"""JSON-schema helpers."""
from __future__ import annotations

import json
from functools import lru_cache

from jsonschema.validators import validator_for

from config import ROOT

SCHEMA_DIR = ROOT / "schemas"


@lru_cache(maxsize=None)
def load_schema(name: str) -> dict:
    """name: 'script' | 'validation-report' | 'revision-report'"""
    path = SCHEMA_DIR / f"{name}.schema.json"
    if not path.exists():
        raise FileNotFoundError(f"Schema not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def schema_errors(instance, schema: dict) -> list[str]:
    cls = validator_for(schema)
    cls.check_schema(schema)
    errs = sorted(cls(schema).iter_errors(instance), key=lambda e: list(e.absolute_path))
    out = []
    for e in errs:
        loc = "/".join(str(p) for p in e.absolute_path) or "(root)"
        out.append(f"{loc}: {e.message}")
    return out


def for_ollama(schema: dict) -> dict:
    """Strip meta keys Ollama's grammar builder does not need."""
    return {k: v for k, v in schema.items() if k not in ("$schema", "$id")}
