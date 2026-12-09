# Script Pipeline

## Purpose

The Script Pipeline generates, validates, revises, and approves short-form video scripts for the What If content format.

It is designed to work with the existing local content-generation workflow:

**Topic → Script JSON → TTS → Audio timestamps → Visual generation → Video rendering**

The pipeline focuses on producing a reliable script artifact for the existing `step1_script.py` stage. It does not replace the TTS, visual-generation, or FFmpeg rendering stages.

## 1. Current output contract

The generator must produce a JSON object compatible with the current scene-based script format.

```json
{
  "title": "What if the Moon disappeared?",
  "scenes": [
    {
      "scene_id": 1,
      "narration": "The Moon just vanished tonight. Here is what happens next.",
      "thumbnail_text": "Moon Disappeared Forever",
      "image_prompt": "Wide cinematic shot of Earth from low orbit at night...",
      "motion": "zoom_in"
    }
  ]
}
```

### Required fields

| Field            | Purpose                               |
| ---------------- | ------------------------------------- |
| `title`          | Video title or topic                  |
| `scenes`         | Ordered list of scenes                |
| `scene_id`       | Unique scene number                   |
| `narration`      | Text passed to TTS                    |
| `thumbnail_text` | Short visual hook or thumbnail phrase |
| `image_prompt`   | Prompt for image generation           |
| `motion`         | Camera movement instruction           |

Do not silently rename these fields. Any future schema change must be coordinated with the downstream Python scripts.

## 2. Script-writing requirements

The standard target is approximately 35 seconds and 90 spoken words. The exact word count can vary slightly to preserve natural narration.

- Start with a strong hook.
- Use short, conversational sentences.
- Keep sentences at twelve words or fewer where practical.
- Spell out numbers and units in narration.
- Do not put parentheses, emojis, hashtags, or stage directions in narration.
- Use scientifically supported information.
- Clearly qualify uncertain or speculative statements.
- Finish with a memorable line, loop, or teaser.
- Divide narration into scenes suitable for visual generation.
- Keep image prompts descriptive and visually specific.
- Use motion values supported by the downstream renderer.

## 3. Pipeline architecture

1. **Input preparation:** Receive topic, audience, duration, style, and any user-supplied requirements.
2. **Generation:** Generate a complete first-draft script using the configured generator model.
3. **Parallel validation:** Run factual and scientific validation independently.
4. **Instruction validation:** Check the script against the original requirements and output contract.
5. **Revision:** Revise only the issues identified by validators.
6. **Revalidation:** Re-run the validators after revision.
7. **Deterministic QA:** Validate JSON parsing, required fields, scene IDs, narration length, and other machine-checkable rules.
8. **Human approval:** Approve the final artifact before passing it downstream.

Factual and scientific validation are separate responsibilities. A statement can be factually sourced but scientifically misleading because it lacks context or uses an incorrect causal explanation.

## 4. Model configuration

The two configurations are alternatives to benchmark, not an assumption that one is already superior.

| Role                  | Pipeline 1                            | Pipeline 2                            |
| --------------------- | ------------------------------------- | ------------------------------------- |
| Generator             | `gemma4:e4b-it-q4_K_M`                | `qwen3:8b`                            |
| Factual validator     | `ministral-3:8b-instruct-2512-q4_K_M` | `ministral-3:8b-instruct-2512-q4_K_M` |
| Scientific validator  | `qwen3:8b`                            | `gemma4:e4b-it-q4_K_M`                |
| Instruction validator | `qwen3:4b-instruct-2507-q4_K_M`       | `qwen3:4b-instruct-2507-q4_K_M`       |
| Revision              | `gemma4:e4b-it-q4_K_M`                | `qwen3:8b`                            |

Model names must match the tags actually installed in Ollama. Confirm availability before running a pipeline.

## 5. Evidence policy

A language model's memory is not sufficient evidence for a factual approval.

The factual validator should receive an evidence packet containing available source material, source URLs or identifiers, publication details where available, and the claims being checked.

If evidence has not been supplied or retrieved, the validator must report the claim as `UNVERIFIED`, not invent a source or mark it verified.

The scientific validator should examine the scientific explanation, causal reasoning, assumptions, uncertainty, and whether the script overstates what the evidence establishes.

## 6. Revision policy

- Preserve correct and approved content.
- Do not rewrite the entire script unnecessarily.
- Address each reported issue explicitly.
- Do not introduce new factual claims without evidence.
- Do not convert uncertainty into certainty.
- Do not remove important qualifications merely to shorten narration.
- Record the issues addressed and any unresolved issues.
- Re-run validation after revision.

Set a configurable maximum revision count. The initial recommended limit is three rounds. Scripts that still have critical unresolved issues must not be automatically approved.

## 7. Project artifacts

Keep reusable pipeline resources separate from individual video outputs.

```text
script-pipeline/
├── README.md
├── config/
├── prompts/
├── schemas/
├── benchmarks/
└── src/

projects/
└── project-001/
    └── 02-script/
        ├── input.json
        ├── script-draft.json
        ├── script.json
        ├── qa-report.json
        ├── source-references.json
        └── revisions/
```

The `script.json` file is the approved output. Drafts, validation reports, evidence, and revision history must remain available for traceability.

## 8. Implementation direction

The orchestration layer can be implemented in C#/.NET. Ollama provides the local model interface. Keep model invocation, prompt construction, validation, revision, and artifact persistence as separate responsibilities.

The pipeline must not depend on a model returning valid JSON merely because JSON was requested. Parse and validate every response. Retry malformed responses under a controlled policy, and preserve the raw response for diagnostics.

## 9. Current scope and exclusions

Included:

- Script generation
- Factual validation
- Scientific validation
- Instruction validation
- Revision and revalidation
- JSON and deterministic quality checks
- Human approval and artifact versioning

Not included in this phase:

- TTS generation
- Image generation
- Video rendering
- Automatic publishing
- A completed benchmark dataset

No benchmark test cases have been added yet. The benchmark structure and rubric can be prepared now; actual model comparisons should wait until representative test cases and expected evaluation criteria exist.

## 10. Definition of done

A script is ready for downstream processing only when:

- Its JSON parses successfully.
- It matches the agreed script schema.
- All required scenes and fields are present.
- Critical factual and scientific issues are resolved.
- Instruction validation passes.
- Deterministic QA passes.
- A human approves the final artifact.

The pipeline should retain enough information to explain how the approved script was generated, checked, and revised.
