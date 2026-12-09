"""Load pipeline + settings YAML and expose them through a small Config object.

config/pipeline-N.yaml
    pipeline: {id, name, description}
    models:
      <role>: {provider: ollama, name: <tag>, ...optional per-role overrides such as think/temperature}
    roles: generator, factual_validator, scientific_validator, instruction_validator, revision

config/pipeline-settings.yaml (sections not present fall back to DEFAULTS below)
    stages                                         -> on/off switch per optional stage (see DEFAULTS)
    execution, validation, output, benchmark       -> pipeline behaviour
    ollama                                         -> connection, timeout, retries
    model_options: {generation, validation, revision}  -> sampling options per role group
    motions: [...]                                 -> supported renderer motions (required)
    qa: {words_per_minute, min_scene_words, max_scene_words}
"""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
PROMPT_DIR = ROOT / "prompts"

ROLES = (
    "generator",
    "factual_validator",
    "scientific_validator",
    "instruction_validator",
    "revision",
)

PROMPT_FILES = {
    "generator": "generator.md",
    "factual_validator": "factual-validator.md",
    "scientific_validator": "scientific-validator.md",
    "instruction_validator": "instruction-validator.md",
    "revision": "revision.md",
}

# role -> key inside settings["model_options"]
ROLE_SECTION = {
    "generator": "generation",
    "revision": "revision",
    "factual_validator": "validation",
    "scientific_validator": "validation",
    "instruction_validator": "validation",
}

# role -> key inside settings["stages"]. The generator is always on and has no switch.
ROLE_STAGE = {
    "factual_validator": "factual_validation",
    "scientific_validator": "scientific_validation",
    "instruction_validator": "instruction_validation",
    "revision": "revision",
}

DEFAULTS = {
    # Stage switches. Disabled stages keep their code, prompt, schema and model entry
    # but are never called. Flip to true here, in pipeline-settings.yaml, or with `run --enable <stage>`.
    "stages": {
        "factual_validation": False,
        "scientific_validation": False,
        "instruction_validation": True,
        "revision": False,
    },
    "execution": {
        "mode": "sequential",
        "max_revision_attempts": 0,
        "revalidate_after_revision": True,
        "revise_on": ["critical", "major"],
    },
    "validation": {
        "require_factual_sources": True,
        "fail_on_critical_scientific_issue": True,
        "require_instruction_compliance": True,
        "instruction_blocking_severities": ["critical", "major"],
    },
    "output": {"format": {"type": "object"}, "strict_schema_validation": True, "require_human_approval": True},
    "benchmark": {
        "enabled": True,
        "save_model_metadata": True,
        "save_execution_time": True,
        "save_token_usage": True,
    },
    "ollama": {
        "base_url": "http://localhost:11434",
        "timeout_seconds": 2700,
        "keep_alive": "1m",
        "retries": 1,
        "use_schema_format": True,
    },
    "model_options": {
        "generation": {"temperature": 0.7, "top_p": 0.9, "num_ctx": 8192, "num_predict": 6144},
        "validation": {"temperature": 0.1, "num_ctx": 8192, "num_predict": 4096},
        "revision": {"temperature": 0.4, "num_ctx": 16384, "num_predict": 6144},
    },
    "motions": [],
    "qa": {"words_per_minute": 90, "min_scene_words": 6, "max_scene_words": 40},
    "script_defaults": {
        "schema_version": "1.0.0",
        "target_duration_seconds": 90,
        "target_word_count": 225,
        "video": {"format": "short", "aspect_ratio": "9:16"},
    },
}


class ConfigError(Exception):
    pass


def _deep_merge(base: dict, extra: dict | None) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a YAML mapping")
    return data


def _normalize_models(raw: dict, path: Path) -> dict:
    block = raw.get("models", raw)
    models = {}
    for role in ROLES:
        entry = block.get(role)
        if entry is None:
            raise ConfigError(f"{path.name}: missing model for role '{role}'")
        if isinstance(entry, str):
            entry = {"name": entry}
        if not isinstance(entry, dict):
            raise ConfigError(f"{path.name}: role '{role}' must be a string or mapping")
        entry = dict(entry)
        provider = entry.pop("provider", "ollama")
        if provider != "ollama":
            raise ConfigError(f"{path.name}: role '{role}' uses unsupported provider '{provider}'")
        name = entry.pop("name", None) or entry.pop("model", None)
        if not name:
            raise ConfigError(f"{path.name}: role '{role}' has no model name")
        models[role] = {"name": name, "overrides": entry}
    return models


def _check_settings(s: dict, source: str) -> None:
    def need(cond, msg):
        if not cond:
            raise ConfigError(f"{source}: {msg}")

    ex = s["execution"]
    need(ex["mode"] == "sequential", "execution.mode must be 'sequential' (parallel is not implemented)")
    need(ex["revalidate_after_revision"] is True, "execution.revalidate_after_revision must be true; a revision may not approve itself")
    need(isinstance(ex["max_revision_attempts"], int) and ex["max_revision_attempts"] >= 0, "execution.max_revision_attempts must be an integer >= 0")
    need(s["output"]["strict_schema_validation"] is True, "output.strict_schema_validation must be true")
    need(s["output"]["require_human_approval"] is True, "output.require_human_approval must be true in this version")
    need(s["output"]["format"] == "json", "output.format must be 'json'")
    st = s["stages"]
    unknown = sorted(set(st) - set(ROLE_STAGE.values()))
    need(not unknown, f"unknown stage(s) in 'stages': {unknown}")
    need(all(isinstance(v, bool) for v in st.values()), "every value in 'stages' must be true or false")
    sev = s["validation"]["instruction_blocking_severities"]
    need(
        isinstance(sev, list) and sev and set(sev) <= {"critical", "major", "minor"},
        "validation.instruction_blocking_severities must be a non-empty list of critical/major/minor",
    )


@dataclass
class Config:
    name: str  # pipeline id, e.g. "pipeline-1"
    label: str
    models: dict
    settings: dict
    pipeline_path: Path

    def model_name(self, role: str) -> str:
        return self.models[role]["name"]

    def unique_models(self) -> list[str]:
        return sorted({m["name"] for m in self.models.values()})

    def stage_enabled(self, role: str) -> bool:
        """The generator always runs; every other role follows settings['stages']."""
        stage = ROLE_STAGE.get(role)
        return True if stage is None else bool(self.settings["stages"][stage])

    def active_roles(self) -> list[str]:
        return [r for r in ROLES if self.stage_enabled(r)]

    def active_models(self) -> list[str]:
        """Models that will actually be called (used for the Ollama availability check)."""
        return sorted({self.models[r]["name"] for r in self.active_roles()})

    def options(self, role: str) -> dict:
        opts = dict(self.settings["model_options"].get(ROLE_SECTION[role], {}))
        opts.pop("think", None)
        for k, v in self.models[role]["overrides"].items():
            if k != "think":
                opts[k] = v
        return opts

    def think(self, role: str):
        overrides = self.models[role]["overrides"]
        if "think" in overrides:
            return overrides["think"]
        return self.settings["model_options"].get(ROLE_SECTION[role], {}).get("think")

    def prompt(self, role: str) -> str:
        path = PROMPT_DIR / PROMPT_FILES[role]
        if not path.exists():
            raise ConfigError(f"Prompt file not found: {path}")
        return path.read_text(encoding="utf-8")

    def prompt_version(self, role: str) -> str:
        return hashlib.sha1(self.prompt(role).encode("utf-8")).hexdigest()[:8]

    def effective_input(self, original: dict, project_id: str) -> dict:
        """input.json plus defaults (90 s / 225 words / project_id). The original file is never modified."""
        d = self.settings["script_defaults"]
        wpm = self.settings["qa"]["words_per_minute"]
        eff = dict(original)
        eff.setdefault("project_id", project_id)
        duration = original.get("target_duration_seconds", d["target_duration_seconds"])
        eff["target_duration_seconds"] = duration
        if "target_word_count" not in original:
            eff["target_word_count"] = (
                round(duration * wpm / 60) if "target_duration_seconds" in original else d["target_word_count"]
            )
        return eff

    def pipeline_rules(self) -> dict:
        q = self.settings["qa"]
        return {
            "supported_motions": self.motions or "NOT CONFIGURED",
            "words_per_minute": q["words_per_minute"],
            "min_scene_words": q["min_scene_words"],
            "max_scene_words": q["max_scene_words"],
            "rules": [
                "Narration must suit text-to-speech: short sentences, spelled-out numbers and units, no parentheses, emojis, hashtags or stage directions.",
                "Image prompts describe visuals only and must not request text, captions, watermarks or logos.",
                "scene_id values are unique and sequential from 1.",
                "Output is one JSON object matching the script schema, with no extra properties.",
            ],
        }

    @property
    def motions(self) -> list[str]:
        s = self.settings
        return list(s.get("motions") or s.get("supported_motions") or [])


def load_config(pipeline: str, settings_path: Path | None = None) -> Config:
    """`pipeline` is a name like 'pipeline-1' or a path to a YAML file."""
    p = Path(pipeline)
    if not p.suffix:
        p = CONFIG_DIR / f"{pipeline}.yaml"
    elif not p.is_absolute() and not p.exists():
        p = CONFIG_DIR / p.name
    raw = _read_yaml(p)
    meta = raw.get("pipeline") if isinstance(raw.get("pipeline"), dict) else {}

    sp = settings_path or CONFIG_DIR / "pipeline-settings.yaml"
    settings = _deep_merge(DEFAULTS, _read_yaml(sp))
    settings = _deep_merge(settings, raw.get("settings"))
    _check_settings(settings, sp.name)

    return Config(
        name=str(meta.get("id") or raw.get("name") or p.stem),
        label=str(meta.get("name") or meta.get("id") or p.stem),
        models=_normalize_models(raw, p),
        settings=settings,
        pipeline_path=p,
    )
