# Script Pipeline Evaluation Rubric

## 1. Purpose

This rubric is used to compare Pipeline 1 and Pipeline 2 and evaluate the quality of generated What If scripts.

The goal is not simply to select the model that writes the most entertaining script. The preferred pipeline must balance scientific reliability, factual accuracy, instruction compliance, narration quality, and visual production readiness.

No benchmark test cases have been added yet. This document defines the evaluation method to use once representative cases are prepared.

## 2. Evaluation dimensions

<text>Each dimension receives a score from zero to five. Weighted points are calculated using the dimension's percentage weight.</text>

| Dimension                         |   Weight |
| --------------------------------- | -------: |
| Scientific accuracy and reasoning |      25% |
| Factual accuracy and evidence     |      25% |
| Instruction compliance            |      20% |
| Narration quality                 |      15% |
| Visual prompt quality             |      10% |
| JSON and structural validity      |       5% |
| **Total**                         | **100%** |

## 3. Scoring scale

| Score | Meaning                                               |
| ----: | ----------------------------------------------------- |
|     0 | Completely unacceptable                               |
|     1 | Major problems; unusable                              |
|     2 | Significant problems; substantial correction required |
|     3 | Acceptable, with some improvements required           |
|     4 | Very good; only minor issues                          |
|     5 | Excellent; meets the requirement consistently         |

Weighted score formula:

`Weighted points = (dimension score / 5) × dimension weight`

Total score is the sum of all weighted points.

## 4. Detailed criteria

### A. Scientific accuracy and reasoning — 25%

Evaluate:

- Correct scientific mechanisms.
- Correct causal relationships.
- Appropriate use of scientific terminology.
- Correct treatment of hypothetical assumptions.
- No misleading simplification.
- Proper qualification of uncertain predictions.
- No unsupported claims of scientific consensus.

A script should not receive a high score merely because its statements sound scientific.

### B. Factual accuracy and evidence — 25%

Evaluate:

- Correct numbers and measurements.
- Correct dates and timelines.
- Reliable supporting evidence.
- Appropriate precision.
- Accurate representation of source material.
- No invented references or statistics.
- Transparent treatment of unverified claims.

An important unsupported claim should reduce the score even if it happens to be correct.

### C. Instruction compliance — 20%

Evaluate:

- Topic relevance.
- Opening hook.
- Approximate target duration.
- Short, TTS-friendly sentences.
- Spelled-out numbers and units where required.
- No prohibited narration content.
- Proper ending.
- Correct scene structure.
- Required fields present.
- Original user instructions followed.

### D. Narration quality — 15%

Evaluate:

- Natural spoken English.
- Strong opening.
- Logical progression.
- Good pacing.
- Clear explanations.
- Concise language.
- No unnecessary repetition.
- Memorable ending.
- Suitable tone for the intended audience.

### E. Visual prompt quality — 10%

Evaluate:

- Clear visual descriptions.
- Scene-to-narration alignment.
- Specific and useful visual details.
- Consistent documentary style.
- Appropriate scene variety.
- No contradictory visual instructions.
- Appropriate motion instructions.

### F. JSON and structural validity — 5%

Evaluate:

- Valid JSON syntax.
- Correct root structure.
- Correct property names.
- Correct data types.
- Sequential scene identifiers.
- Required fields present.
- No unexpected output outside JSON.

This category should primarily be measured by automated schema validation, not model opinion.

## 5. Critical failure gates

A high numerical score must not hide a critical failure.

The following conditions prevent automatic approval:

- A central factual claim is contradicted by reliable evidence.
- A central scientific explanation is fundamentally incorrect.
- A serious misleading claim remains unresolved.
- Required output structure is invalid.
- The script does not address the requested topic.
- A critical user instruction is violated.
- A required claim is presented as verified without adequate evidence.

Critical failures should be recorded separately from the weighted score.

## 6. Pipeline comparison method

Run both pipelines using:

- Identical input topics.
- Identical user requirements.
- Identical evidence packets.
- The same output schema.
- The same validation criteria.
- The same evaluation rubric.

Preserve each run's:

- Generated script.
- Factual validation report.
- Scientific validation report.
- Instruction validation report.
- Revision history.
- Final QA report.
- Model configuration.
- Execution duration.
- Revision count.

Where practical, have a human reviewer assess scripts without knowing which pipeline generated them. This reduces preference bias.

## 7. Additional operational metrics

In addition to the quality score, measure:

| Metric                  | Why it matters                                     |
| ----------------------- | -------------------------------------------------- |
| Generation time         | Measures script-generation latency                 |
| Validation time         | Measures validation overhead                       |
| Revision count          | Indicates first-pass quality and correction burden |
| Total pipeline time     | Measures end-to-end efficiency                     |
| JSON failure rate       | Measures output reliability                        |
| Unresolved issue count  | Measures remaining risk                            |
| Model memory usage      | Measures hardware compatibility                    |
| Human correction effort | Measures practical production cost                 |

A slightly slower pipeline may be preferable if it produces substantially more reliable scripts.

## 8. Recommended selection criteria

Use the following as initial decision guidance, not as measured results:

- Prefer a pipeline with no unresolved critical issues.
- Prefer higher scientific and factual scores.
- Prefer consistent instruction compliance.
- Prefer fewer revisions when final quality is equivalent.
- Consider hardware constraints and total runtime.
- Do not select a pipeline solely on narration quality.

A pipeline with a high total score but unresolved critical scientific or factual errors should not be selected for automatic production.

## 9. Evaluation record template

Use this structure for each evaluated run:

```json
{
  "test_case_id": "CASE-001",
  "pipeline": "pipeline-1",
  "scores": {
    "scientific_accuracy": 0,
    "factual_accuracy": 0,
    "instruction_compliance": 0,
    "narration_quality": 0,
    "visual_prompt_quality": 0,
    "json_validity": 0
  },
  "critical_failures": [],
  "revision_count": 0,
  "unresolved_issues": [],
  "generation_time_seconds": null,
  "total_pipeline_time_seconds": null,
  "human_review_notes": ""
}
```

Scores above are placeholders, not evaluation results.

## 10. Benchmark readiness

The rubric is ready to use, but the benchmark is not yet populated.

Before comparing the two pipelines, create a representative set of topics across different areas, such as:

- Space and astronomy.
- Physics.
- Human biology.
- Earth science and climate.
- History and technology.

Each case should include an input topic, requirements, available evidence, and expected evaluation considerations.

Do not fabricate a gold-standard answer for a topic where the underlying science is uncertain. The evaluation criteria should distinguish established facts, model assumptions, and speculative outcomes.
