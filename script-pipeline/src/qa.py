"""Deterministic QA. No models involved."""
from __future__ import annotations

import re

REQUIRED_SCENE_TEXT = ("narration", "thumbnail_text", "image_prompt")


def get_motion(scene: dict):
    """Motion lives in video_prompt.motion; a flat 'motion' field is tolerated."""
    vp = scene.get("video_prompt")
    if isinstance(vp, dict) and vp.get("motion") is not None:
        return vp["motion"]
    return scene.get("motion")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def run_qa(script, settings: dict, original_input: dict | None = None) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    def err(code, message, scene_id=None):
        errors.append({"code": code, "scene_id": scene_id, "message": message})

    def warn(code, message, scene_id=None):
        warnings.append({"code": code, "scene_id": scene_id, "message": message})

    qa_cfg = settings.get("qa", {})
    wpm = qa_cfg.get("words_per_minute", 90)
    min_w = qa_cfg.get("min_scene_words", 6)
    max_w = qa_cfg.get("max_scene_words", 40)
    motions = set(settings.get("motions") or settings.get("supported_motions") or [])
    stats = {"scene_count": 0, "total_words": 0, "estimated_seconds": 0.0}

    def finish():
        return {"passed": not errors, "errors": errors, "warnings": warnings, "stats": stats}

    if not isinstance(script, dict):
        err("root_type", "Script root must be a JSON object")
        return finish()

    # ---- root-level metadata ----
    for key in ("schema_version", "project_id", "title", "tags", "cover"):
        if not _text(script.get(key)):
            err(f"{key}_missing", f"Missing or empty '{key}'")

    for key in ("hashtags", "tiktok-hashtags"):
        v = script.get(key)
        if not isinstance(v, list) or not v:
            err(f"{key}_missing", f"'{key}' must be a non-empty list")
        else:
            bad = [h for h in v if not (isinstance(h, str) and re.fullmatch(r"#\S+", h))]
            if bad:
                err(f"{key}_format", f"'{key}' entries must look like #word; bad: {bad[:3]}")

    video = script.get("video")
    vt = None
    if not isinstance(video, dict):
        err("video_missing", "Missing 'video' object")
    else:
        for f in ("format", "aspect_ratio"):
            if not _text(video.get(f)):
                err(f"video_{f}_missing", f"video.{f} missing or empty")
        vt = video.get("target_duration_seconds")
        if not isinstance(vt, (int, float)) or isinstance(vt, bool) or vt <= 0:
            err("video_duration", "video.target_duration_seconds must be a positive number")
            vt = None

    thumb = script.get("thumbnail")
    if not isinstance(thumb, dict):
        err("thumbnail_missing", "Missing 'thumbnail' object")
    else:
        for f in ("text", "image_prompt"):
            if not _text(thumb.get(f)):
                err(f"thumbnail_{f}_missing", f"thumbnail.{f} missing or empty")

    # ---- scenes ----
    scenes = script.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        err("scenes", "'scenes' must be a non-empty list")
        return finish()

    if not motions:
        err("motions_not_configured", "No supported motion values in config (set 'motions' in pipeline-settings.yaml)")

    seen_ids: set = set()
    seen_narration: dict[str, int] = {}
    seen_prompts: dict[str, int] = {}
    total_words = 0
    duration_sum = 0.0
    durations_ok = True

    for idx, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            err("scene_type", f"Scene at position {idx} is not an object", idx)
            durations_ok = False
            continue

        sid = scene.get("scene_id")
        if not isinstance(sid, int) or isinstance(sid, bool):
            err("scene_id_type", f"Scene at position {idx}: scene_id must be an integer", idx)
            sid = idx
        else:
            if sid in seen_ids:
                err("scene_id_duplicate", f"Duplicate scene_id {sid}", sid)
            seen_ids.add(sid)
            if sid != idx:
                err("scene_id_sequence", f"Expected scene_id {idx} at position {idx}, found {sid}", sid)

        for field in REQUIRED_SCENE_TEXT:
            if not _text(scene.get(field)):
                err(f"{field}_missing", f"Scene {sid}: '{field}' missing or empty", sid)

        d = scene.get("duration_seconds")
        if not isinstance(d, (int, float)) or isinstance(d, bool) or d <= 0:
            err("duration_seconds_invalid", f"Scene {sid}: duration_seconds must be a positive number", sid)
            durations_ok = False
        else:
            duration_sum += d

        audio = scene.get("audio")
        if not isinstance(audio, dict):
            err("audio_missing", f"Scene {sid}: missing 'audio' object", sid)
        else:
            for f in ("voice_style", "emotion"):
                if not _text(audio.get(f)):
                    err(f"audio_{f}_missing", f"Scene {sid}: audio.{f} missing or empty", sid)

        vp = scene.get("video_prompt")
        if not isinstance(vp, dict):
            err("video_prompt_missing", f"Scene {sid}: missing 'video_prompt' object", sid)
        else:
            for f in ("camera_movement", "transition"):
                if not _text(vp.get(f)):
                    err(f"video_prompt_{f}_missing", f"Scene {sid}: video_prompt.{f} missing or empty", sid)

        motion = get_motion(scene)
        if not _text(motion):
            err("motion_missing", f"Scene {sid}: motion missing or empty", sid)
        elif motions and motion not in motions:
            err("motion_invalid", f"Scene {sid}: motion '{motion}' not in {sorted(motions)}", sid)

        narration = scene.get("narration")
        if _text(narration):
            words = len(narration.split())
            total_words += words
            if words < min_w:
                warn("narration_short", f"Scene {sid}: only {words} words", sid)
            if words > max_w:
                warn("narration_long", f"Scene {sid}: {words} words (max {max_w})", sid)
            key = _norm(narration)
            if key in seen_narration:
                err("narration_duplicate", f"Scene {sid} repeats narration of scene {seen_narration[key]}", sid)
            else:
                seen_narration[key] = sid

        prompt = scene.get("image_prompt")
        if _text(prompt):
            key = _norm(prompt)
            if key in seen_prompts:
                warn("image_prompt_duplicate", f"Scene {sid} repeats image_prompt of scene {seen_prompts[key]}", sid)
            else:
                seen_prompts[key] = sid

    stats["scene_count"] = len(scenes)
    stats["total_words"] = total_words
    stats["estimated_seconds"] = round(total_words / wpm * 60, 1) if wpm else 0.0

    # ---- duration / word-count targets (estimates; real timing is measured after TTS) ----
    inp = original_input if isinstance(original_input, dict) else {}
    target_s = inp.get("target_duration_seconds") or vt
    target_w = inp.get("target_word_count")
    if not isinstance(target_w, (int, float)) and isinstance(target_s, (int, float)) and wpm:
        target_w = round(target_s * wpm / 60)
    if isinstance(target_w, (int, float)) and target_w > 0:
        diff = abs(total_words - target_w) / target_w
        msg = f"Narration is {total_words} words; target is about {round(target_w)}"
        if diff > 0.35:
            err("word_count_off_target", msg)
        elif diff > 0.15:
            warn("word_count_off_target", msg)
    if durations_ok and isinstance(target_s, (int, float)) and target_s > 0:
        if abs(duration_sum - target_s) / target_s > 0.10:
            warn("scene_durations_sum", f"Scene duration_seconds sum to {duration_sum:g}s; target is {target_s}s")
    if isinstance(vt, (int, float)) and isinstance(inp.get("target_duration_seconds"), (int, float)) and vt != inp["target_duration_seconds"]:
        err("video_duration_mismatch", f"video.target_duration_seconds {vt} differs from requested {inp['target_duration_seconds']}")

    return finish()
