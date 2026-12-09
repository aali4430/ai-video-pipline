from __future__ import annotations

import json


def build_user_prompt(sections: dict) -> str:
    """Render labelled JSON/text sections into one user message."""
    parts = []
    for title, obj in sections.items():
        body = obj if isinstance(obj, str) else json.dumps(obj, indent=2, ensure_ascii=False)
        fence = "" if isinstance(obj, str) else "```json\n"
        end = "" if isinstance(obj, str) else "\n```"
        parts.append(f"## {title}\n{fence}{body}{end}")
    return "\n\n".join(parts) + "\n\nRespond with a single JSON object only."


def enforce_fixed_fields(script, original_input: dict, cfg):
    """Code, not the model, owns schema_version, project_id and the video block (and title if input gives one)."""
    if not isinstance(script, dict):
        return script
    d = cfg.settings["script_defaults"]
    s = dict(script)
    s["schema_version"] = d["schema_version"]
    s["project_id"] = original_input["project_id"]
    video = dict(s["video"]) if isinstance(s.get("video"), dict) else {}
    video.update(
        {
            "format": d["video"]["format"],
            "aspect_ratio": d["video"]["aspect_ratio"],
            "target_duration_seconds": original_input["target_duration_seconds"],
        }
    )
    s["video"] = video
    if original_input.get("title"):
        s["title"] = original_input["title"]
    return s
