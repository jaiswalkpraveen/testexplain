# Evaluate diagnosis quality

[Back to README](../../README.md)

Implemented evaluation tools are not an accuracy claim. A human-reviewed real
dataset and a deliberate real-model scorecard are still pending. Target **30
distinct incidents**; label smaller sets preliminary. Shared failures and
retries do not count as independent incidents.

```mermaid
flowchart LR
    A[Native report] --> B[Extract offline]
    B --> C[Human sanitizes + labels]
    C --> D[Real model predicts]
    D --> E[Score offline]
    E --> F[Compare baseline + inspect mistakes]
```

## 1. Extract locally

```bash
uv run testexplain m3 extract /path/to/playwright-report.json \
  --output .local/evaluation/review.json
```

This creates an unlabelled record per unexpected failed or timed-out attempt.
It uses native report messages/stacks, not trace/HAR context, and does not call
a model. Extraction does **not** sanitize raw fields.

## 2. Review and label

Inspect every field, including IDs, titles, file paths, messages, and stacks.
Remove sensitive details and unsafe or duplicate incidents. For every retained
case, supply `expected_category`, `expected_severity`, `expected_unknown`, and
`label_rationale`. Ground truth must come from humans, not an LLM.

Keep records under ignored `.local/`; never commit company reports, labels,
predictions, or credentials.

## 3. Predict deliberately

[Configure a real gateway](usage.md#configure-a-real-model), then run:

```bash
uv run testexplain m3 predict .local/evaluation/review.json \
  --output .local/evaluation/predictions.json
```

This sends reviewed input to the provider; expected labels do not enter the
prompt. Empty, incomplete, or duplicate-ID reviews are rejected. `--fake` is
only for workflow checks, never model-quality evidence. Extract and predict
refuse existing output files; choose new names for subsequent runs.

## 4. Score without a model

```bash
make m3-score REVIEWS=.local/evaluation/review.json \
  PREDICTIONS=.local/evaluation/predictions.json
```

The scorecard reports category accuracy, macro-F1 over all eight categories,
per-category metrics, confusion matrix, majority-class baseline, unknown rate,
severity MAE, and confidence-band diagnostics. Inspect mistakes, especially
high-confidence errors, rather than relying only on aggregate scores.

Record the model, prompt version, run date, distinct-incident count, preliminary
status, actual metrics, and limitations. Publish the measured result even if it
does not beat the majority baseline. This evaluates the model and prompt; it
does not train or fine-tune a model. See [M3 notes](../milestones/M3.md) for metric
definitions and validation history.
