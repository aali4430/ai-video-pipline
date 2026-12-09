"""Revise the script using aggregated issues. The revised script is always re-validated by the caller."""
from __future__ import annotations

from schema import load_schema, schema_errors
from stages.common import build_user_prompt

ROLE = "revision"

REVISION_RULES = (
    "Fix every critical and major issue. Change only what the issues require; "
    "leave scenes without issues untouched. Keep scene_id values sequential from 1 and keep the "
    "same JSON structure. Do not mark an issue resolved unless the script text actually changed to fix it. "
    "Return {\"script\": <full revised script>, \"revision_report\": <what you changed and any issue you could not fix>}."
)


def _split(data):
    """Accept {'script':..., 'revision_report':...} or a bare script object."""
    if isinstance(data, dict) and isinstance(data.get("script"), dict):
        report = data.get("revision_report") or data.get("report") or {
            k: v for k, v in data.items() if k != "script"
        }
        return data["script"], report
    return data, {}


def _changed_scene_ids(old: dict, new: dict) -> list:
    old_by_id = {s.get("scene_id"): s for s in old.get("scenes", []) if isinstance(s, dict)}
    changed = []
    for s in new.get("scenes", []):
        if isinstance(s, dict) and old_by_id.get(s.get("scene_id")) != s:
            changed.append(s.get("scene_id"))
    return changed


def run_revision(cfg, client, original_input, script, aggregate_result, round_no):
    script_schema = load_schema("script")

    def validate(data):
        revised, _ = _split(data)
        return schema_errors(revised, script_schema)

    data = client.generate_json(
        model=cfg.model_name(ROLE),
        system=cfg.prompt(ROLE),
        prompt=build_user_prompt(
            {
                "Original request": original_input,
                "Current script": script,
                "Issues to resolve": aggregate_result["issues"],
                "Rules": REVISION_RULES,
            }
        ),
        schema=None,
        options=cfg.options(ROLE),
        think=cfg.think(ROLE),
        validate=validate,
        tag=f"r{round_no}-revision",
    )
    revised, model_report = _split(data)

    report = dict(model_report) if isinstance(model_report, dict) else {"model_report": model_report}
    report["_computed"] = {
        "revision_number": round_no,
        "model": cfg.model_name(ROLE),
        "prompt_version": cfg.prompt_version(ROLE),
        "issues_received": [i["id"] for i in aggregate_result["issues"]],
        "changed_scene_ids": _changed_scene_ids(script, revised),
        "scene_count_before": len(script.get("scenes", [])),
        "scene_count_after": len(revised.get("scenes", [])),
    }
    rev_errors = schema_errors(report, load_schema("revision-report")) if _has_schema("revision-report") else []
    report["_computed"]["report_schema_errors"] = rev_errors[:10]
    return revised, report


def _has_schema(name: str) -> bool:
    try:
        load_schema(name)
        return True
    except FileNotFoundError:
        return False
