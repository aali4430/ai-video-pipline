"""Workspace folder layout and safe file writes."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


class Workspace:
    def __init__(self, path: str | Path):
        self.root = Path(path)

    # --- files ---
    @property
    def input_path(self): return self.root / "input.json"
    @property
    def draft_path(self): return self.root / "script-draft.json"
    @property
    def candidate_path(self): return self.root / "script-candidate.json"
    @property
    def script_path(self): return self.root / "script.json"
    @property
    def qa_report_path(self): return self.root / "qa-report.json"
    @property
    def summary_path(self): return self.root / "run-summary.json"
    @property
    def approval_path(self): return self.root / "approval.json"
    @property
    def validation_dir(self): return self.root / "validation"
    @property
    def revisions_dir(self): return self.root / "revisions"
    @property
    def raw_dir(self): return self.root / "raw"
    @property
    def log_path(self): return self.root / "run-log.jsonl"

    def revision_path(self, n: int): return self.revisions_dir / f"revision-{n:03d}.json"
    def revision_report_path(self, n: int): return self.revisions_dir / f"revision-{n:03d}-report.json"

    def ensure_dirs(self):
        for d in (self.root, self.validation_dir, self.revisions_dir, self.raw_dir):
            d.mkdir(parents=True, exist_ok=True)

    # --- io ---
    @staticmethod
    def read_json(path: Path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    @staticmethod
    def write_json(path: Path, obj) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    @staticmethod
    def backup(path: Path) -> Path | None:
        path = Path(path)
        if not path.exists():
            return None
        dest = path.with_name(f"{path.stem}.prev-{timestamp()}{path.suffix}")
        path.rename(dest)
        return dest
