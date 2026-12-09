"""Minimal Ollama HTTP client: availability check, JSON generation, retries, raw logging."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

import requests

from artifacts import timestamp


class OllamaError(RuntimeError):
    pass


def _extract_json(text: str):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.S)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass
    raise ValueError("response is not valid JSON")


class OllamaClient:
    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        timeout: int = 900,
        keep_alive: str | int = "1m",
        retries: int = 1,
        use_schema_format: bool = True,
        raw_dir: Path | None = None,
        log_path: Path | None = None,
        progress_seconds: float = 15,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.keep_alive = keep_alive
        self.retries = retries
        self.use_schema_format = use_schema_format
        self.raw_dir = Path(raw_dir) if raw_dir else None
        self.log_path = Path(log_path) if log_path else None
        self.progress_seconds = progress_seconds

    @classmethod
    def from_settings(cls, settings: dict, raw_dir=None, log_path=None) -> "OllamaClient":
        o = settings["ollama"]
        return cls(
            base_url=o["base_url"],
            timeout=o["timeout_seconds"],
            keep_alive=o["keep_alive"],
            retries=o["retries"],
            use_schema_format=o["use_schema_format"],
            raw_dir=raw_dir,
            log_path=log_path,
        )

    # --- availability ---
    def list_models(self) -> set[str]:
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=15)
            r.raise_for_status()
        except requests.RequestException as e:
            raise OllamaError(f"Cannot reach Ollama at {self.base_url}: {e}") from e
        names = set()
        for m in r.json().get("models", []):
            for key in ("name", "model"):
                if m.get(key):
                    names.add(m[key])
        return names

    def ensure_models(self, wanted: list[str]) -> None:
        have = self.list_models()
        missing = [m for m in wanted if m not in have and f"{m}:latest" not in have]
        if missing:
            cmds = "\n".join(f"  ollama pull {m}" for m in missing)
            raise OllamaError(f"Missing Ollama models:\n{cmds}")

    # --- generation ---
    def generate_json(
        self,
        *,
        model: str,
        system: str,
        prompt: str,
        schema: dict | None = None,
        options: dict | None = None,
        think=None,
        validate: Callable[[object], list[str]] | None = None,
        tag: str = "call",
    ):
        """Call /api/generate and return parsed JSON that passes `validate`.

        Retries up to `self.retries` times, feeding the problems back to the model.
        Raises OllamaError if no attempt produces acceptable output.
        """
        problems: list[str] = []
        current_prompt = prompt
        for attempt in range(1, self.retries + 2):
            payload = {
                "model": model,
                "system": system,
                "prompt": current_prompt,
                "stream": True,
                "format": schema if (schema and self.use_schema_format) else "json",
                "options": options or {},
                "keep_alive": self.keep_alive,
            }
            if think is not None:
                payload["think"] = think

            start = time.time()
            text_parts: list[str] = []
            think_parts: list[str] = []
            final: dict = {}
            chunks = 0
            last_print = start
            try:
                with requests.post(
                    f"{self.base_url}/api/generate", json=payload, stream=True, timeout=(15, self.timeout)
                ) as r:
                    if r.status_code != 200:
                        raise OllamaError(f"[{tag}] {model} HTTP {r.status_code}: {r.text[:300]}")
                    for line in r.iter_lines():
                        if not line:
                            continue
                        chunk = json.loads(line)
                        if chunk.get("error"):
                            raise OllamaError(f"[{tag}] {model}: {chunk['error']}")
                        if chunk.get("response"):
                            text_parts.append(chunk["response"])
                            chunks += 1
                        if chunk.get("thinking"):
                            think_parts.append(chunk["thinking"])
                            chunks += 1
                        now = time.time()
                        if now - start > self.timeout:
                            raise OllamaError(f"[{tag}] {model} exceeded {self.timeout}s")
                        if self.progress_seconds and now - last_print >= self.progress_seconds:
                            last_print = now
                            kind = "thinking" if think_parts and not text_parts else "writing"
                            print(
                                f"    ... {tag}: {kind}, {chunks} tokens, {now - start:.0f}s, "
                                f"{chunks / max(now - start, 1):.1f} tok/s",
                                flush=True,
                            )
                        if chunk.get("done"):
                            final = chunk
            except requests.Timeout as e:
                raise OllamaError(f"[{tag}] {model} timed out after {self.timeout}s") from e
            except requests.RequestException as e:
                raise OllamaError(f"[{tag}] request to Ollama failed: {e}") from e

            body = dict(final)
            body["response"] = "".join(text_parts)
            if think_parts:
                body["thinking"] = "".join(think_parts)
            text = body["response"]
            duration = round(time.time() - start, 2)
            self._save_raw(tag, attempt, payload, body)

            done_reason = final.get("done_reason")
            if done_reason == "length" or not text.strip():
                why = (
                    f"stopped at the token limit (done_reason=length, {final.get('eval_count')} tokens; "
                    f"num_predict={(options or {}).get('num_predict')}, num_ctx={(options or {}).get('num_ctx')})"
                    if done_reason == "length"
                    else "returned an empty response"
                )
                hint = (
                    f" The model produced {len(body.get('thinking', ''))} characters of thinking and no answer."
                    " Set `think: false` for this role in the pipeline YAML."
                    if body.get("thinking")
                    else " Raise num_predict / num_ctx under model_options in pipeline-settings.yaml."
                )
                self._log({"ts": timestamp(), "tag": tag, "model": model, "attempt": attempt, "seconds": duration,
                           "ok": False, "problems": [why]})
                raise OllamaError(f"[{tag}] {model} {why}.{hint} Retrying would fail the same way, so the run stops.")

            data = None
            try:
                data = _extract_json(text)
                if isinstance(data, str):  # double-encoded JSON, e.g. "{\"a\": 1}"
                    try:
                        data = _extract_json(data)
                    except ValueError:
                        pass
                if not isinstance(data, dict):
                    raise ValueError(f"top-level JSON must be an object, got {type(data).__name__}")
                problems = validate(data) if validate else []
            except ValueError as e:
                problems = [str(e)]

            self._log(
                {
                    "ts": timestamp(),
                    "tag": tag,
                    "model": model,
                    "attempt": attempt,
                    "seconds": duration,
                    "prompt_tokens": body.get("prompt_eval_count"),
                    "output_tokens": body.get("eval_count"),
                    "thinking_chars": len(body.get("thinking", "")),
                    "ok": not problems,
                    "problems": problems[:10],
                }
            )
            if not problems:
                return data

            current_prompt = (
                prompt
                + "\n\nYour previous response was rejected for these reasons:\n"
                + "\n".join(f"- {p}" for p in problems[:15])
                + "\n\nReturn a corrected, complete JSON object only."
            )

        raise OllamaError(f"[{tag}] {model} produced no valid output: {problems[:5]}")

    # --- diagnostics ---
    def _save_raw(self, tag, attempt, payload, body):
        if not self.raw_dir:
            return
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        path = self.raw_dir / f"{timestamp()}-{tag}-attempt{attempt}.json"
        path.write_text(
            json.dumps({"request": payload, "response": body}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _log(self, entry: dict):
        if not self.log_path:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
