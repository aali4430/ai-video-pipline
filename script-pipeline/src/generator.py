from __future__ import annotations

from schema import for_ollama, load_schema, schema_errors
from stages.common import build_user_prompt

ROLE = "generator"


def run_generator(cfg, client, original_input: dict) -> dict:
    schema = load_schema("script")
    return client.generate_json(
        model=cfg.model_name(ROLE),
        system=cfg.prompt(ROLE),
        prompt=build_user_prompt({"Video request (input.json)": original_input}),
        schema=for_ollama(schema),
        options=cfg.options(ROLE),
        think=cfg.think(ROLE),
        validate=lambda d: schema_errors(d, schema),
        tag="generator",
    )
