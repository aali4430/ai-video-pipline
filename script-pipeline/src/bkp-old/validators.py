"""Factual, scientific and instruction validators. Each returns a validation report dict."""
from __future__ import annotations

from schema import for_ollama, load_schema, schema_errors
from stages.common import build_user_prompt

NO_EVIDENCE_NOTE = (
    "No external evidence has been supplied. Judge only from your own knowledge. "
    "Label every finding as model-knowledge only, do not claim any source was verified, "
    "and mark claims you cannot confirm as unverified rather than correct."
)


def _run(role: str, label: str, cfg, client, sections: dict, round_no: int) -> dict:
    schema = load_schema("validation-report")
    report = client.generate_json(
        model=cfg.model_name(role),
        system=cfg.prompt(role),
        prompt=build_user_prompt(sections),
        schema=for_ollama(schema),
        options=cfg.options(role),
        think=cfg.think(role),
        validate=lambda d: schema_errors(d, schema),
        tag=f"r{round_no}-{label}",
    )
    # Added after schema validation so strict schemas are not violated.
    report["_meta"] = {
        "validator": label,
        "model": cfg.model_name(role),
        "prompt_version": cfg.prompt_version(role),
        "round": round_no,
    }
    if label == "factual":
        report["_meta"]["evidence_mode"] = "model-knowledge-only"
    return report


def run_factual(cfg, client, original_input, script, round_no) -> dict:
    return _run(
        "factual_validator", "factual", cfg, client,
        {"Original request": original_input, "Script": script, "Evidence": NO_EVIDENCE_NOTE},
        round_no,
    )


def run_scientific(cfg, client, original_input, script, round_no) -> dict:
    return _run(
        "scientific_validator", "scientific", cfg, client,
        {"Original request": original_input, "Script": script},
        round_no,
    )


def run_instruction(cfg, client, original_input, script, qa_report, factual, scientific, round_no) -> dict:
    return _run(
        "instruction_validator", "instruction", cfg, client,
        {
            "Original request": original_input,
            "Script": script,
            "Deterministic QA results": qa_report,
            "Factual validation report": factual,
            "Scientific validation report": scientific,
        },
        round_no,
    )
