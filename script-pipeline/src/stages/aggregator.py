"""Merge validator reports and deterministic QA into one issue list + revise/pass decision.

Reads issues tolerantly (several common key names). If your validation-report schema uses
different names, extend the `_pick(...)` key lists below.
"""
from __future__ import annotations

SEVERITIES = ("critical", "major", "minor")
FAIL_WORDS = {"fail", "failed", "needs_revision", "reject", "rejected", "revise"}


def _pick(d: dict, *keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def _desc(item: dict) -> str:
    text = _pick(item, "explanation", "description", "message", "issue", default="")
    claim = _pick(item, "claim", "statement")
    return f'"{claim}": {text}' if claim else text


def _severity(value) -> str:
    s = str(value or "").strip().lower()
    return s if s in SEVERITIES else "major"  # unknown severity is treated conservatively


def _from_report(source: str, report: dict) -> list[dict]:
    raw = report.get("issues") or report.get("findings") or []
    issues = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            continue
        issues.append(
            {
                "source": source,
                "id": str(_pick(item, "id", "issue_id", default=f"{source}-{i}")),
                "severity": _severity(_pick(item, "severity")),
                "scene_id": _pick(item, "scene_id", "scene"),
                "description": _desc(item),
                "suggested_fix": _pick(item, "suggested_correction", "suggested_fix", "suggestion", "recommended_action", "fix"),
            }
        )

    passed = report.get("passed")
    verdict = str(_pick(report, "verdict", "status", "result", default="")).lower()
    says_fail = passed is False or verdict in FAIL_WORDS
    if says_fail and not any(x["severity"] in ("critical", "major") for x in issues):
        issues.append(
            {
                "source": source,
                "id": f"{source}-verdict",
                "severity": "major",
                "scene_id": None,
                "description": f"{source} validator reported a failing verdict without a blocking issue.",
                "suggested_fix": None,
            }
        )
    return issues


def _from_qa(qa: dict) -> list[dict]:
    return [
        {
            "source": "deterministic",
            "id": f"qa-{i}",
            "severity": "critical",
            "scene_id": e.get("scene_id"),
            "description": e.get("message", ""),
            "suggested_fix": None,
        }
        for i, e in enumerate(qa.get("errors", []), start=1)
    ]


def aggregate(round_no: int, reports: dict, qa: dict, revise_on: list[str]) -> dict:
    issues: list[dict] = []
    for source, report in reports.items():
        issues.extend(_from_report(source, report))
    issues.extend(_from_qa(qa))

    counts = {s: sum(1 for i in issues if i["severity"] == s) for s in SEVERITIES}
    blocking = [i for i in issues if i["severity"] in revise_on]
    return {
        "round": round_no,
        "needs_revision": bool(blocking),
        "counts": counts,
        "qa_passed": qa.get("passed", False),
        "blocking": blocking,
        "issues": issues,
    }
