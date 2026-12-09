"""Factual, scientific and instruction validators. Each returns a validation report dict."""
from __future__ import annotations

from schema import for_ollama, load_schema, schema_errors
from stages.common import build_user_prompt

NO_EVIDENCE_NOTE = (
    "NO EVIDENCE SUPPLIED. Work in model-knowledge-only mode as described in your instructions."
)
SKIPPED_NOTE = "SKIPPED: this validation stage is disabled in settings, so there is no report. Do not infer or invent findings for it."
SEVS = ("critical", "major", "minor")


def clean(report: dict) -> dict:
    """Drop code-added metadata before passing a report to another model."""
    return {k: v for k, v in report.items() if not k.startswith("_")}


def _normalize(report, cfg, label):
    """Code is authoritative for pipeline_id, validation_type and summary counts."""
    if not isinstance(report, dict):
        return report
    r = dict(report)
    r["pipeline_id"] = cfg.name
    r["validation_type"] = label
    issues = r.get("issues")
    if isinstance(issues, list):
        counts = {s: sum(1 for i in issues if isinstance(i, dict) and str(i.get("severity", "")).lower() == s) for s in SEVS}
        r["summary"] = {"total_issues": len(issues), **counts}
    return r


def _evidence(original_input: dict):
    return original_input.get("evidence") or NO_EVIDENCE_NOTE


def _without_evidence(original_input: dict) -> dict:
    return {k: v for k, v in original_input.items() if k != "evidence"}


def _run(role: str, label: str, cfg, client, sections: dict, round_no: int) -> dict:
    schema = load_schema("validation-report")
    report = client.generate_json(
        model=cfg.model_name(role),
        system=cfg.prompt(role),
        prompt=build_user_prompt(sections),
        schema=for_ollama(schema),
        options=cfg.options(role),
        think=cfg.think(role),
        validate=lambda d: schema_errors(_normalize(d, cfg, label), schema),
        tag=f"r{round_no}-{label}",
    )
    report = _normalize(report, cfg, label)
    report["_meta"] = {
        "model": cfg.model_name(role),
        "prompt_version": cfg.prompt_version(role),
        "round": round_no,
    }
    return report


def run_factual(cfg, client, original_input, script, round_no) -> dict:
    report = _run(
        "factual_validator", "factual", cfg, client,
        {
            "original_input": _without_evidence(original_input),
            "script": script,
            "evidence_packet": _evidence(original_input),
        },
        round_no,
    )
    report["_meta"]["evidence_mode"] = "supplied" if original_input.get("evidence") else "model-knowledge-only"
    return report


def run_scientific(cfg, client, original_input, script, round_no) -> dict:
    return _run(
        "scientific_validator", "scientific", cfg, client,
        {
            "original_input": _without_evidence(original_input),
            "script": script,
            "evidence_packet": _evidence(original_input),
        },
        round_no,
    )


def run_instruction(cfg, client, original_input, script, qa_report, factual=None, scientific=None, round_no=0) -> dict:
    """`factual` / `scientific` are None when those stages are disabled."""
    return _run(
        "instruction_validator", "instruction", cfg, client,
        {
            "original_input": original_input,
            "script": script,
            "pipeline_rules": cfg.pipeline_rules(),
            "deterministic_qa_results": qa_report,
            "factual_validation": clean(factual) if factual else SKIPPED_NOTE,
            "scientific_validation": clean(scientific) if scientific else SKIPPED_NOTE,
        },
        round_no,
    )
