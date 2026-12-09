"""Run: input -> generate -> schema check -> [factual] -> [scientific] -> QA -> instruction -> aggregate -> [revise] -> candidate.

Stages in [brackets] are optional and controlled by settings["stages"]; a disabled stage is never called
and writes no report. Schema validation of the script is mandatory and cannot be switched off.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime

from artifacts import Workspace
from config import load_config
from ollama_client import OllamaClient
from qa import run_qa
from schema import load_schema, schema_errors
from stages.aggregator import aggregate
from stages.generator import run_generator
from stages.revision import run_revision
from stages.validators import run_factual, run_instruction, run_scientific


class PipelineError(Exception):
    pass


def log(msg: str):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _load_input(ws: Workspace) -> dict:
    if not ws.input_path.exists():
        raise PipelineError(f"Missing {ws.input_path}")
    try:
        data = ws.read_json(ws.input_path)
    except json.JSONDecodeError as e:
        raise PipelineError(f"input.json is not valid JSON: {e}") from e
    if not isinstance(data, dict) or not data:
        raise PipelineError("input.json must be a non-empty JSON object")
    return data


def _save_report(ws: Workspace, label: str, round_no: int, report: dict):
    ws.write_json(ws.validation_dir / f"{label}-report-round-{round_no}.json", report)
    ws.write_json(ws.validation_dir / f"{label}-report.json", report)  # latest


def _validate_round(cfg, client, ws, original_input, script, round_no):
    reports: dict = {}

    if cfg.stage_enabled("factual_validator"):
        log(f"Round {round_no}: factual validation ({cfg.model_name('factual_validator')})")
        reports["factual"] = run_factual(cfg, client, original_input, script, round_no)
        _save_report(ws, "factual", round_no, reports["factual"])
    else:
        log(f"Round {round_no}: factual validation OFF")

    if cfg.stage_enabled("scientific_validator"):
        log(f"Round {round_no}: scientific validation ({cfg.model_name('scientific_validator')})")
        reports["scientific"] = run_scientific(cfg, client, original_input, script, round_no)
        _save_report(ws, "scientific", round_no, reports["scientific"])
    else:
        log(f"Round {round_no}: scientific validation OFF")

    qa = run_qa(script, cfg.settings, original_input)

    if cfg.stage_enabled("instruction_validator"):
        log(f"Round {round_no}: instruction validation ({cfg.model_name('instruction_validator')})")
        reports["instruction"] = run_instruction(
            cfg, client, original_input, script, qa,
            reports.get("factual"), reports.get("scientific"), round_no,
        )
        _save_report(ws, "instruction", round_no, reports["instruction"])
    else:
        log(f"Round {round_no}: instruction validation OFF")

    return reports, qa


def _blockers(cfg, agg: dict, qa: dict, schema_errs: list[str]) -> list[str]:
    """Conditions that make approval impossible (as opposed to issues the human may accept)."""
    v = cfg.settings["validation"]
    issues = agg["issues"]
    out = []
    if schema_errs:
        out.append(f"Script fails JSON schema ({len(schema_errs)} error(s)).")
    if not qa["passed"]:
        out.append("Deterministic QA has errors.")
    if any(i["source"] == "factual" and i["severity"] == "critical" for i in issues):
        out.append("Unresolved critical factual issue(s).")
    if v["fail_on_critical_scientific_issue"] and any(
        i["source"] == "scientific" and i["severity"] == "critical" for i in issues
    ):
        out.append("Unresolved critical scientific issue(s).")
    if cfg.stage_enabled("instruction_validator") and v["require_instruction_compliance"] and any(
        i["source"] == "instruction" and i["severity"] in v["instruction_blocking_severities"] for i in issues
    ):
        out.append("Unresolved instruction-compliance issue(s).")
    return out


def _benchmark(cfg, ws: Workspace, log_offset: int, wall_seconds: float, rounds: int, history: list):
    b = cfg.settings["benchmark"]
    if not b["enabled"]:
        return
    out = {"pipeline_id": cfg.name, "rounds_used": rounds, "stages": cfg.settings["stages"], "history": history}
    if b["save_model_metadata"]:
        out["models"] = {r: cfg.model_name(r) for r in cfg.active_roles()}
        out["prompt_versions"] = {r: cfg.prompt_version(r) for r in cfg.active_roles()}
    if b["save_execution_time"]:
        out["wall_seconds"] = round(wall_seconds, 1)

    per_model: dict = {}
    if ws.log_path.exists():
        with ws.log_path.open("rb") as f:
            f.seek(log_offset)
            lines = f.read().decode("utf-8").splitlines()
        for line in lines:
            e = json.loads(line)
            m = per_model.setdefault(e["model"], {"calls": 0, "failed_attempts": 0})
            m["calls"] += 1
            m["failed_attempts"] += 0 if e.get("ok") else 1
            if b["save_execution_time"]:
                m["seconds"] = round(m.get("seconds", 0) + (e.get("seconds") or 0), 1)
            if b["save_token_usage"]:
                m["prompt_tokens"] = m.get("prompt_tokens", 0) + (e.get("prompt_tokens") or 0)
                m["output_tokens"] = m.get("output_tokens", 0) + (e.get("output_tokens") or 0)
    out["per_model"] = per_model
    ws.write_json(ws.root / "benchmark.json", out)


def run_pipeline(
    workspace_path, pipeline: str, reuse_draft: bool = False, skip_model_check: bool = False, enable: tuple = ()
) -> dict:
    start = time.time()
    ws = Workspace(workspace_path)
    cfg = load_config(pipeline)
    for stage in enable:  # one-off CLI override, e.g. --enable revision
        cfg.settings["stages"][stage] = True
    on = [k for k, v in cfg.settings["stages"].items() if v]
    off = [k for k, v in cfg.settings["stages"].items() if not v]
    log(f"Stages ON: generator, schema, qa, {', '.join(on) or '-'} | OFF: {', '.join(off) or '-'}")
    ws.ensure_dirs()
    raw_input = _load_input(ws)
    original_input = cfg.effective_input(raw_input, ws.root.name)
    ws.write_json(ws.root / "effective-input.json", original_input)
    input_hash = hashlib.sha256(ws.input_path.read_bytes()).hexdigest()
    log_offset = ws.log_path.stat().st_size if ws.log_path.exists() else 0

    client = OllamaClient.from_settings(cfg.settings, raw_dir=ws.raw_dir, log_path=ws.log_path)
    if not skip_model_check:
        log("Checking Ollama models")
        client.ensure_models(cfg.active_models())

    script_schema = load_schema("script")

    # --- draft ---
    if reuse_draft:
        if not ws.draft_path.exists():
            raise PipelineError("--reuse-draft given but script-draft.json does not exist")
        script = ws.read_json(ws.draft_path)
        errs = schema_errors(script, script_schema)
        if errs:
            raise PipelineError("Existing draft fails script schema:\n  " + "\n  ".join(errs[:10]))
        log("Reusing existing script-draft.json")
    else:
        backup = ws.backup(ws.draft_path)
        if backup:
            log(f"Previous draft kept as {backup.name}")
        log(f"Generating draft ({cfg.model_name('generator')})")
        script = run_generator(cfg, client, original_input)
        ws.write_json(ws.draft_path, script)

    # --- validate / revise loop ---
    revision_on = cfg.stage_enabled("revision")
    max_rev = cfg.settings["execution"]["max_revision_attempts"] if revision_on else 0
    revise_on = cfg.settings["execution"]["revise_on"]
    history = []
    round_no = 0

    while True:
        reports, qa = _validate_round(cfg, client, ws, original_input, script, round_no)
        agg = aggregate(round_no, reports, qa, revise_on)
        ws.write_json(ws.validation_dir / f"aggregate-round-{round_no}.json", agg)
        ws.write_json(ws.qa_report_path, qa)
        history.append({"round": round_no, "counts": agg["counts"], "qa_passed": agg["qa_passed"]})
        log(f"Round {round_no}: issues {agg['counts']} | QA passed: {agg['qa_passed']}")

        if not agg["needs_revision"]:
            break
        if not revision_on:
            log("Revision stage is OFF; issues are reported but the script is not changed")
            break
        if round_no >= max_rev:
            log(f"Reached max revision attempts ({max_rev}); unresolved issues remain")
            break

        round_no += 1
        log(f"Revision {round_no} ({cfg.model_name('revision')})")
        script, rev_report = run_revision(cfg, client, original_input, script, reports, qa, agg, round_no)
        ws.write_json(ws.revision_path(round_no), script)
        ws.write_json(ws.revision_report_path(round_no), rev_report)

    ws.write_json(ws.candidate_path, script)

    # Mandatory final gate: the exact object written as the candidate must satisfy the script schema.
    schema_errs = schema_errors(script, script_schema)
    if schema_errs:
        log(f"Candidate FAILS script schema ({len(schema_errs)} error(s)); first: {schema_errs[0]}")

    blockers = _blockers(cfg, agg, qa, schema_errs)
    if blockers:
        status = "blocked"
    elif agg["needs_revision"]:
        status = "unresolved_issues"
    else:
        status = "ready_for_approval"

    sources_missing = (
        cfg.stage_enabled("factual_validator")
        and bool(cfg.settings["validation"]["require_factual_sources"])
        and not original_input.get("evidence")
    )
    summary = {
        "pipeline": cfg.name,
        "pipeline_config": cfg.pipeline_path.stem,
        "status": status,
        "blockers": blockers,
        "stages": dict(cfg.settings["stages"]),
        "schema_valid": not schema_errs,
        "schema_errors": schema_errs[:20],
        "factual_sources_missing": sources_missing,
        "rounds_used": round_no,
        "input_sha256": input_hash,
        "models": {r: cfg.model_name(r) for r in cfg.active_roles()},
        "prompt_versions": {r: cfg.prompt_version(r) for r in cfg.active_roles()},
        "qa_passed": agg["qa_passed"],
        "qa_stats": qa["stats"],
        "remaining_issues": agg["issues"],
        "history": history,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
    }
    ws.write_json(ws.summary_path, summary)
    _benchmark(cfg, ws, log_offset, time.time() - start, round_no, history)
    log(f"Done: {status}. Candidate saved to {ws.candidate_path.name}")
    return summary
