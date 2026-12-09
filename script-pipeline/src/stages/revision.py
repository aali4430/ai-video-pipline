"""Revise the script using validator reports. The caller always re-validates the result."""
from __future__ import annotations

from schema import load_schema, schema_errors
from stages.common import build_user_prompt, enforce_fixed_fields
from stages.validators import SKIPPED_NOTE, clean

ROLE = "revision"


def _report_or_skipped(reports: dict, key: str):
    return clean(reports[key]) if reports.get(key) else SKIPPED_NOTE


def _split(data):
    if isinstance(data, dict) and isinstance(data.get("script"), dict):
        return data["script"], data.get("revision_report")
    return data, None


def _normalize_report(report, cfg, round_no):
    r = dict(report) if isinstance(report, dict) else {}
    r["pipeline_id"] = cfg.name
    r["revision_number"] = round_no
    r.setdefault("status", "COMPLETED")
    r.setdefault("changes", [])
    r.setdefault("unresolved_issue_ids", [])
    return r


def _changed_scene_ids(old: dict, new: dict) -> list:
    old_by_id = {s.get("scene_id"): s for s in old.get("scenes", []) if isinstance(s, dict)}
    return [
        s.get("scene_id")
        for s in new.get("scenes", [])
        if isinstance(s, dict) and old_by_id.get(s.get("scene_id")) != s
    ]


def run_revision(cfg, client, original_input, script, reports, qa, aggregate_result, round_no):
    script_schema = load_schema("script")
    report_schema = load_schema("revision-report")

    def validate(data):
        revised, report = _split(data)
        problems = schema_errors(enforce_fixed_fields(revised, original_input, cfg), script_schema)
        if not isinstance(report, dict):
            problems.append("missing 'revision_report' object")
        else:
            problems += [f"revision_report {e}" for e in schema_errors(_normalize_report(report, cfg, round_no), report_schema)]
        return problems

    data = client.generate_json(
        model=cfg.model_name(ROLE),
        system=cfg.prompt(ROLE),
        prompt=build_user_prompt(
            {
                "original_input": original_input,
                "script": script,
                "factual_validation": _report_or_skipped(reports, "factual"),
                "scientific_validation": _report_or_skipped(reports, "scientific"),
                "instruction_validation": _report_or_skipped(reports, "instruction"),
                "deterministic_qa_issues": qa.get("errors", []),
                "pipeline_rules": cfg.pipeline_rules(),
            }
        ),
        schema=None,
        options=cfg.options(ROLE),
        think=cfg.think(ROLE),
        validate=validate,
        tag=f"r{round_no}-revision",
    )
    revised, model_report = _split(data)
    revised = enforce_fixed_fields(revised, original_input, cfg)
    report = _normalize_report(model_report, cfg, round_no)
    report["_computed"] = {
        "model": cfg.model_name(ROLE),
        "prompt_version": cfg.prompt_version(ROLE),
        "issues_received": [i["id"] for i in aggregate_result["issues"]],
        "changed_scene_ids": _changed_scene_ids(script, revised),
        "scene_count_before": len(script.get("scenes", [])),
        "scene_count_after": len(revised.get("scenes", [])),
    }
    return revised, report
