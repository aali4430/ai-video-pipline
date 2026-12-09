from __future__ import annotations

from config import ConfigError
from schema import for_ollama, load_schema, schema_errors
from stages.common import build_user_prompt, enforce_fixed_fields

ROLE = "generator"


def run_generator(cfg, client, original_input: dict) -> dict:
    """`original_input` is the effective input (defaults applied)."""
    if not cfg.motions:
        raise ConfigError("No 'motions' configured; the generator needs the supported motion values.")
    schema = load_schema("script")
    data = client.generate_json(
        model=cfg.model_name(ROLE),
        system=cfg.prompt(ROLE),
        prompt=build_user_prompt({"input": original_input, "supported_motions": cfg.motions}),
        schema=for_ollama(schema),
        options=cfg.options(ROLE),
        think=cfg.think(ROLE),
        validate=lambda d: schema_errors(enforce_fixed_fields(d, original_input, cfg), schema),
        tag="generator",
    )
    return enforce_fixed_fields(data, original_input, cfg)
