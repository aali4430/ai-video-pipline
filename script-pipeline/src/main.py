"""CLI.

  python src/main.py check   [workspace] [--pipeline pipeline-1] [--models]
  python src/main.py qa      <workspace> [--file script-draft.json]
  python src/main.py run     <workspace> [--pipeline pipeline-1] [--reuse-draft] [--skip-model-check]
                             [--enable factual_validation|scientific_validation|revision]
  python src/main.py approve <workspace>
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

from artifacts import Workspace
from config import ROLE_STAGE, ROOT, ConfigError, load_config
from ollama_client import OllamaClient, OllamaError
from orchestrator import PipelineError, run_pipeline
from qa import get_motion, run_qa
from schema import load_schema, schema_errors


def resolve_workspace(arg: str) -> Path:
    p = Path(arg)
    if p.exists():
        return p
    alt = ROOT / arg
    if alt.exists():
        return alt
    alt = ROOT / "workspace" / arg
    if alt.exists():
        return alt
    raise SystemExit(f"Workspace not found: {arg}")


def print_qa(qa: dict):
    print(f"QA passed: {qa['passed']}  stats: {qa['stats']}")
    for e in qa["errors"]:
        print(f"  ERROR   [{e['code']}] {e['message']}")
    for w in qa["warnings"]:
        print(f"  warning [{w['code']}] {w['message']}")


def cmd_check(args) -> int:
    ok = True
    for name in ("script", "validation-report", "revision-report"):
        try:
            load_schema(name)
            print(f"schema OK: {name}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"schema FAIL: {name}: {e}")

    for pipeline in ("pipeline-1", "pipeline-2"):
        try:
            cfg = load_config(pipeline)
            for role in cfg.models:
                cfg.prompt(role)
            print(f"config OK: {pipeline} -> active models {cfg.active_models()}")
        except ConfigError as e:
            ok = False
            print(f"config FAIL: {pipeline}: {e}")

    cfg = load_config(args.pipeline)
    if not cfg.motions:
        ok = False
        print("config WARN: no 'motions' configured in pipeline-settings.yaml")

    if args.workspace:
        ws = Workspace(resolve_workspace(args.workspace))
        if ws.draft_path.exists():
            draft = ws.read_json(ws.draft_path)
            errs = schema_errors(draft, load_schema("script"))
            print("draft schema:", "OK" if not errs else "FAIL")
            for e in errs[:10]:
                print("  ", e)
            ok = ok and not errs
            print_qa(run_qa(draft, cfg.settings))

    if args.models:
        try:
            client = OllamaClient.from_settings(cfg.settings)
            for pipeline in ("pipeline-1", "pipeline-2"):
                client.ensure_models(load_config(pipeline).active_models())
            print("ollama models OK")
        except OllamaError as e:
            ok = False
            print(f"ollama FAIL: {e}")
    return 0 if ok else 1


def cmd_qa(args) -> int:
    ws = Workspace(resolve_workspace(args.workspace))
    path = ws.root / args.file
    cfg = load_config(args.pipeline)
    qa = run_qa(ws.read_json(path), cfg.settings)
    print_qa(qa)
    return 0 if qa["passed"] else 1


def cmd_run(args) -> int:
    try:
        summary = run_pipeline(
            resolve_workspace(args.workspace), args.pipeline, args.reuse_draft, args.skip_model_check,
            tuple(args.enable or ()),
        )
    except (PipelineError, OllamaError, ConfigError) as e:
        print(f"\nPipeline stopped: {e}", file=sys.stderr)
        return 1
    print(f"\nStatus: {summary['status']} | rounds used: {summary['rounds_used']}")
    print("Next: python src/main.py approve", args.workspace)
    return 0


def cmd_approve(args) -> int:
    ws = Workspace(resolve_workspace(args.workspace))
    if not ws.candidate_path.exists() or not ws.summary_path.exists():
        print("No candidate found. Run the pipeline first.")
        return 1
    script = ws.read_json(ws.candidate_path)
    summary = ws.read_json(ws.summary_path)
    cfg = load_config(summary.get("pipeline_config") or summary["pipeline"])
    eff = ws.root / "effective-input.json"
    qa = run_qa(script, cfg.settings, ws.read_json(eff if eff.exists() else ws.input_path))
    schema_errs = schema_errors(script, load_schema("script"))

    print(f"\nTITLE: {script.get('title')}\n")
    for s in script.get("scenes", []):
        print(f"--- Scene {s.get('scene_id')} | {get_motion(s)} | thumb: {s.get('thumbnail_text')}")
        print(s.get("narration"), "\n")
    print_qa(qa)
    print(f"Script schema: {'OK' if not schema_errs else 'FAIL'}")
    for e in schema_errs[:10]:
        print("  ", e)

    remaining = [i for i in summary["remaining_issues"]]
    print(f"\nPipeline status: {summary['status']} | rounds: {summary['rounds_used']}")
    stages = summary.get("stages") or {}
    if not (stages.get("factual_validation") and stages.get("scientific_validation")):
        print("NOTE: factual and/or scientific validation were OFF for this run. Please verify facts yourself.")
    elif summary.get("factual_sources_missing"):
        print("NOTE: factual checks were model-knowledge only. Please verify facts yourself.")
    if remaining:
        print(f"\nRemaining validator issues ({len(remaining)}):")
        for i in remaining:
            print(f"  [{i['severity']}] {i['source']} scene={i['scene_id']}: {i['description']}")

    blockers = list(summary.get("blockers", []))
    if schema_errs and not any("schema" in b for b in blockers):
        blockers.append(f"Script fails JSON schema ({len(schema_errs)} error(s)).")
    if not qa["passed"] and "Deterministic QA has errors." not in blockers:
        blockers.append("Deterministic QA has errors.")
    if blockers:
        print("\nApproval refused:")
        for b in blockers:
            print("  -", b)
        return 1

    phrase = "approve"
    if summary.get("factual_sources_missing"):
        phrase = "approve-unsourced"
        print("\nWARNING: require_factual_sources is true but no evidence was supplied in input.json.")
        print("Facts were checked from model knowledge only.")
    if input(f"\nType '{phrase}' to write script.json: ").strip().lower() != phrase:
        print("Not approved.")
        return 1

    backup = ws.backup(ws.script_path)
    ws.write_json(ws.script_path, script)
    ws.write_json(
        ws.approval_path,
        {
            "approved_by": getpass.getuser(),
            "approved_at": datetime.now().isoformat(timespec="seconds"),
            "pipeline": summary["pipeline"],
            "status_at_approval": summary["status"],
            "unresolved_issue_count": len(remaining),
            "approved_without_sources": bool(summary.get("factual_sources_missing")),
            "script_sha256": hashlib.sha256(ws.script_path.read_bytes()).hexdigest(),
            "previous_script_backup": backup.name if backup else None,
        },
    )
    print(f"Wrote {ws.script_path}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="What If script pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check")
    c.add_argument("workspace", nargs="?")
    c.add_argument("--pipeline", default="pipeline-1")
    c.add_argument("--models", action="store_true", help="also verify Ollama models are installed")
    c.set_defaults(fn=cmd_check)

    q = sub.add_parser("qa")
    q.add_argument("workspace")
    q.add_argument("--file", default="script-draft.json")
    q.add_argument("--pipeline", default="pipeline-1")
    q.set_defaults(fn=cmd_qa)

    r = sub.add_parser("run")
    r.add_argument("workspace")
    r.add_argument("--pipeline", default="pipeline-1")
    r.add_argument("--reuse-draft", action="store_true")
    r.add_argument("--skip-model-check", action="store_true")
    r.add_argument(
        "--enable", action="append", choices=sorted(ROLE_STAGE.values()),
        help="switch on an optional stage for this run only (repeatable)",
    )
    r.set_defaults(fn=cmd_run)

    a = sub.add_parser("approve")
    a.add_argument("workspace")
    a.set_defaults(fn=cmd_approve)

    args = p.parse_args()
    try:
        return args.fn(args)
    except KeyboardInterrupt:
        print("\nInterrupted. Nothing was approved. Re-run the command to continue.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
