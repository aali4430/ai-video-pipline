# Script Pipeline — Implementation Plan

## 1. Objective

Build a reusable local AI script-generation pipeline that produces reliable, production-ready What If video scripts.

The pipeline will:

1. Accept a video topic and requirements.
2. Generate a scene-based script.
3. Validate factual claims.
4. Validate scientific reasoning.
5. Validate instruction compliance.
6. Revise identified issues.
7. Revalidate the revised script.
8. Perform deterministic quality checks.
9. Save the approved script and supporting reports.

The first implementation should focus exclusively on script generation and validation. TTS, image generation, and video rendering remain separate downstream stages.

## 2. Existing environment and integration

The existing production workflow is:

```text
ChatGPT Web
    |
    v
step1_script.py
    |
    v
Kokoro-82M + Faster-Whisper
    |
    v
Lykon/DreamShaper-8
    |
    v
FFmpeg rendering
```

The new pipeline should produce an approved JSON artifact compatible with the existing script format.

The current script structure is:

```json
{
  "title": "What if the Moon disappeared?",
  "scenes": [
    {
      "scene_id": 1,
      "narration": "Example narration.",
      "thumbnail_text": "Moon Disappeared Forever",
      "image_prompt": "Detailed image-generation prompt.",
      "motion": "zoom_in"
    }
  ]
}
```

Do not change the downstream contract without updating and testing `step1_script.py`.

## 3. Proposed architecture

Use C#/.NET for orchestration and Ollama for local model execution.

```text
                    Script Input
                         |
                         v
                 Input Validation
                         |
                         v
                  Script Generator
                         |
                         v
                   Draft Script
                         |
               +---------+---------+
               |                   |
               v                   v
        Factual Validator   Scientific Validator
               |                   |
               +---------+---------+
                         |
                         v
                Instruction Validator
                         |
                         v
                 Validation Aggregator
                         |
                  +------+------+
                  |             |
                  v             v
                 PASS       NEEDS_REVISION
                  |             |
                  |             v
                  |          Revision
                  |             |
                  |             v
                  |        Revalidation
                  |             |
                  +------+------+
                         |
                         v
                 Deterministic QA
                         |
                         v
                   Human Approval
                         |
                         v
                  Approved script.json
```

Factual and scientific validation should run in parallel because they have independent responsibilities.

Instruction validation can run after the other reports are available, allowing it to check both the original requirements and the generated output.

## 4. Model configuration

### Pipeline 1

| Responsibility        | Model                                 |
| --------------------- | ------------------------------------- |
| Generator             | `gemma4:e4b-it-q4_K_M`                |
| Factual validator     | `ministral-3:8b-instruct-2512-q4_K_M` |
| Scientific validator  | `qwen3:8b`                            |
| Instruction validator | `qwen3:4b-instruct-2507-q4_K_M`       |
| Revision              | `gemma4:e4b-it-q4_K_M`                |

### Pipeline 2

| Responsibility        | Model                                 |
| --------------------- | ------------------------------------- |
| Generator             | `qwen3:8b`                            |
| Factual validator     | `ministral-3:8b-instruct-2512-q4_K_M` |
| Scientific validator  | `gemma4:e4b-it-q4_K_M`                |
| Instruction validator | `qwen3:4b-instruct-2507-q4_K_M`       |
| Revision              | `qwen3:8b`                            |

These are benchmark candidates. Do not assume either pipeline is better until both are evaluated against the same inputs and criteria.

Confirm the exact model tags using Ollama before implementation.

## 5. Implementation phases

### Phase 1 — Contracts and configuration

**Goal:** Establish stable inputs, outputs, and model settings.

Tasks:

- Finalize the script JSON schema against the existing sample and `step1_script.py`.
- Define input JSON structure.
- Define validation-report structure.
- Define revision-report structure.
- Add Pipeline 1 and Pipeline 2 configuration files.
- Define supported motion values from the actual downstream renderer.
- Define configurable generation and validation settings.

Deliverables:

- `schemas/script.schema.json`
- `schemas/validation-report.schema.json`
- `schemas/revision-report.schema.json`
- `config/pipeline-1.yaml`
- `config/pipeline-2.yaml`
- `config/pipeline-settings.yaml`

**Acceptance criteria:**

- Existing sample script parses against the finalized schema.
- Both model configurations load successfully.
- Invalid input is rejected before model execution.

### Phase 2 — Ollama model integration

**Goal:** Establish reliable local model execution.

Tasks:

- Implement Ollama HTTP client.
- Check model availability before execution.
- Invoke the configured model for each pipeline role.
- Support configurable generation parameters.
- Handle timeouts and model errors.
- Capture raw model responses.
- Parse structured JSON responses.
- Add controlled retry handling for malformed output.

Relevant Ollama API endpoints include:

- `/api/tags` — inspect locally available models.
- `/api/generate` — generate model responses.

Use the actual installed Ollama API version and validate request/response behavior during implementation.

**Acceptance criteria:**

- Each configured model can be invoked.
- Missing models produce clear errors.
- Malformed JSON is not silently accepted.
- Raw responses are retained for diagnostics.

### Phase 3 — Script generation

**Goal:** Generate the first draft using `generator.md`.

Tasks:

- Build the generator prompt from the original input.
- Pass the configured model.
- Request JSON output.
- Parse the generated script.
- Validate the basic JSON structure.
- Save the draft as `script-draft.json`.

**Acceptance criteria:**

- The generator produces the required root structure.
- Every scene has the required fields.
- Scene IDs are sequential.
- The script is suitable for the existing downstream workflow.

### Phase 4 — Evidence and factual validation

**Goal:** Establish an evidence-aware factual validation process.

Tasks:

- Extract factual claims from generated narration.
- Build or retrieve an evidence packet for those claims.
- Store source identifiers and source metadata.
- Invoke the factual validator.
- Parse its validation report.
- Preserve unsupported claims as unverified.
- Store `source-references.json`.

Important: Ollama is a local model runtime, not a source-retrieval system. The model must not be treated as having verified external sources merely because it can discuss them.

For the first version, evidence can be supplied manually. Automated source retrieval can be implemented as a separate capability later.

**Acceptance criteria:**

- Claims are individually identifiable.
- Evidence references are traceable.
- Unsupported claims are not automatically approved.
- The report can be parsed and stored.

### Phase 5 — Scientific validation

**Goal:** Check scientific explanations independently.

Tasks:

- Invoke the configured scientific validator.
- Evaluate mechanisms and causal reasoning.
- Check assumptions in hypothetical scenarios.
- Identify misleading simplifications.
- Identify speculative conclusions.
- Produce a structured scientific report.

**Acceptance criteria:**

- Scientific findings are associated with scenes.
- Major and critical issues are identified.
- Uncertainty is not silently converted into certainty.
- The report is stored separately from factual validation.

### Phase 6 — Instruction validation

**Goal:** Ensure that the script follows the original requirements.

Tasks:

- Pass the original input and generated script.
- Check the required What If format.
- Check narration constraints.
- Check scene structure.
- Check required fields.
- Check motion values against configured renderer support.
- Produce an instruction validation report.

Implement deterministic checks in C# wherever possible. Use the language model for semantic checks that cannot be reliably expressed as ordinary program rules.

**Acceptance criteria:**

- The original request is retained throughout the pipeline.
- Required output fields are checked.
- Machine-checkable requirements are verified in code.
- Missing configuration is reported rather than guessed.

### Phase 7 — Validation aggregation and revision

**Goal:** Resolve reported issues without unnecessary rewriting.

Tasks:

- Aggregate all three validation reports.
- Identify critical and major issues.
- Decide whether revision is required.
- Pass the current script and reports to the revision model.
- Save the revised script and revision report.
- Increment the revision number.
- Re-run all validators after revision.
- Stop when validation passes or the maximum revision count is reached.

Initial recommendation: maximum three revision rounds, configurable.

**Acceptance criteria:**

- No critical issue is silently ignored.
- Each revision is traceable.
- Unresolved issues remain visible.
- The revised script is revalidated.
- A model cannot approve its own revision without independent validation.

### Phase 8 — Deterministic QA and human approval

**Goal:** Protect the downstream production pipeline.

Implement checks for:

- Valid JSON.
- Required properties.
- Correct property types.
- Non-empty narration.
- Unique sequential scene IDs.
- Valid motion values.
- Approximate narration word count.
- Approximate duration.
- Empty or duplicate scene content.
- Missing image prompts.
- Missing thumbnail text.

Some checks, such as narration duration, are estimates. Actual timing should be measured after TTS generation.

Require human approval before replacing the final `script.json`.

**Acceptance criteria:**

- Invalid output cannot be approved.
- QA reports are saved.
- Human approval is recorded.
- Approved output is compatible with the existing production scripts.

## 6. Suggested C# project structure

```text
script-pipeline/
└── src/
    ├── ScriptPipeline.sln
    ├── Orchestrator/
    ├── Models/
    ├── Validators/
    ├── Revision/
    ├── Evaluation/
    ├── Evidence/
    └── Common/
```

### Responsibilities

| Component    | Responsibility                                          |
| ------------ | ------------------------------------------------------- |
| Orchestrator | Manage pipeline stages and execution                    |
| Models       | Invoke Ollama and manage model configuration            |
| Validators   | Execute factual, scientific, and instruction validation |
| Revision     | Apply validation findings to the script                 |
| Evaluation   | Calculate benchmark scores and compare pipelines        |
| Evidence     | Manage source packets and claim references              |
| Common       | Shared contracts, JSON handling, logging, and utilities |

Keep model-specific code out of the orchestrator. Model selection should be configuration-driven.

## 7. Artifact and version management

For every video project, preserve:

```text
02-script/
├── input.json
├── script-draft.json
├── script.json
├── qa-report.json
├── source-references.json
├── validation/
│   ├── factual-report.json
│   ├── scientific-report.json
│   └── instruction-report.json
└── revisions/
    ├── revision-001.json
    ├── revision-001-report.json
    ├── revision-002.json
    └── revision-002-report.json
```

Do not overwrite the original draft during revision.

The approved `script.json` should only be updated after final validation, deterministic QA, and human approval.

## 8. Benchmarking plan

No test cases have been added yet.

Before declaring a preferred pipeline:

1. Prepare representative What If topics.
2. Define expected factual and scientific evaluation criteria.
3. Run both pipelines against identical inputs.
4. Save all generated scripts and validation reports.
5. Evaluate using `evaluation-rubric.md`.
6. Compare quality, revision count, latency, and resource use.
7. Select the preferred configuration based on measured results.

Do not use the same model's self-assessment as the only measure of its quality.

## 9. Operational considerations

- Models may compete for GPU memory. Begin with sequential model execution if resources are constrained.
- Factual and scientific validators are logically parallel, but execution can be scheduled sequentially to avoid GPU memory pressure.
- Log model name, prompt version, duration, token counts when available, and errors.
- Store model and prompt configuration with each run.
- Keep the original input immutable.
- Keep evidence provenance.
- Set timeouts and retry limits.
- Never treat a malformed response as a successful validation.
- Do not automatically publish scripts.

## 10. Completion criteria

The initial implementation is complete when:

- Both pipeline configurations can execute.
- Script generation produces compatible JSON.
- Three independent validation reports are generated.
- Revision and revalidation work.
- Deterministic QA runs.
- Artifacts are versioned.
- Human approval is required.
- The final script can be passed to the existing `step1_script.py` workflow.

Benchmark-based model selection is a subsequent activity, not a prerequisite for implementing the pipeline.
