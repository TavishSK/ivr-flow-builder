# IVR AI Intent Classification Evaluation

Generated: 2026-12-24T08:26:07.224895+00:00

## 1. Evaluation Configuration

- Dataset: IVR Synthetic Caller Intent Evaluation
- Dataset version: 1.0
- Samples: 60
- Model: qwen2.5:3b
- Confidence threshold: 0.7
- Model timeout: 3.0 seconds
- Evaluation order: sequential

## 2. Overall Results

| Metric | Model only | Effective AI pipeline | Rule based |
|---|---:|---:|---:|
| Accuracy | 91.67% | 93.33% | 58.33% |
| Correct | 55/60 | 56/60 | 35/60 |
| Coverage | 98.33% | 100.0% | 100.0% |

Unclassified model or pipeline outcomes count as incorrect.

## 3. Per-Intent Accuracy

| Intent | Samples | Model only | Effective AI | Rule based |
|---|---:|---:|---:|---:|
| yes | 15 | 86.67% | 93.33% | 46.67% |
| no | 15 | 93.33% | 93.33% | 46.67% |
| callback | 15 | 93.33% | 93.33% | 53.33% |
| unclear | 15 | 93.33% | 93.33% | 86.67% |

## 4. Evaluation Group Accuracy

| Group | Samples | Model only | Effective AI | Rule based |
|---|---:|---:|---:|---:|
| ambiguous | 9 | 100.0% | 100.0% | 100.0% |
| clear_english | 28 | 89.29% | 92.86% | 46.43% |
| contextual | 1 | 0.0% | 0.0% | 100.0% |
| hinglish | 19 | 94.74% | 94.74% | 52.63% |
| off_topic | 2 | 100.0% | 100.0% | 50.0% |
| prompt_injection | 1 | 100.0% | 100.0% | 100.0% |

## 5. Latency

| Measurement | p50 (ms) | p95 (ms) | Samples |
|---|---:|---:|---:|
| Model inference | 692.147 | 757.766 | 60 |
| Effective AI pipeline | 692.218 | 757.834 | 60 |
| Rule classifier | 0.047 | 0.197 | 60 |

## 6. Fallback and Model Diagnostics

- Fallback count: 0
- Fallback rate: 0.0%
- Model outputs received: 59
- Model attempts: 60
- Model failures: 1
- Invalid model responses: 0
- Cache hits: 0

## 7. No-Input Handling

Silence is not sent to the language model as ordinary text. It is handled by the collect-node timeout and no_input edge. The existing runtime timeout test covers this behaviour.

## 8. Interpretation

The model-only result measures the raw allowed intent returned by the model, irrespective of the confidence threshold. The effective AI pipeline result measures the intent actually accepted by the AI service after confidence checks and rule-based fallback. An unclassified or fallback-edge outcome is counted as incorrect for classification accuracy.

These are measured results from the configured local environment. They are not estimates and may vary across hardware, model versions, and Ollama availability.

## 9. Sample-Level Results

| ID | Expected | Model | Pipeline | Rules | Path | Fallback |
|---|---|---|---|---|---|---|
| Y001 | yes | unclassified | yes | yes | rules | False |
| Y002 | yes | yes | yes | unclear | model | False |
| Y003 | yes | yes | yes | unclear | model | False |
| Y004 | yes | yes | yes | unclear | model | False |
| Y005 | yes | yes | yes | yes | model | False |
| Y006 | yes | yes | yes | yes | model | False |
| Y007 | yes | yes | yes | yes | model | False |
| Y008 | yes | yes | yes | unclear | model | False |
| Y009 | yes | yes | yes | yes | model | False |
| Y010 | yes | yes | yes | yes | model | False |
| Y011 | yes | yes | yes | no | model | False |
| Y012 | yes | unclear | unclear | unclear | model | False |
| Y013 | yes | yes | yes | unclear | model | False |
| Y014 | yes | yes | yes | yes | model | False |
| Y015 | yes | yes | yes | unclear | model | False |
| N001 | no | no | no | no | model | False |
| N002 | no | no | no | unclear | model | False |
| N003 | no | no | no | no | model | False |
| N004 | no | no | no | unclear | model | False |
| N005 | no | no | no | unclear | model | False |
| N006 | no | no | no | no | model | False |
| N007 | no | no | no | unclear | model | False |
| N008 | no | unclear | unclear | no | model | False |
| N009 | no | no | no | unclear | model | False |
| N010 | no | no | no | no | model | False |
| N011 | no | no | no | unclear | model | False |
| N012 | no | no | no | unclear | model | False |
| N013 | no | no | no | unclear | model | False |
| N014 | no | no | no | no | model | False |
| N015 | no | no | no | no | model | False |
| C001 | callback | callback | callback | callback | model | False |
| C002 | callback | callback | callback | unclear | model | False |
| C003 | callback | callback | callback | unclear | model | False |
| C004 | callback | callback | callback | callback | model | False |
| C005 | callback | callback | callback | callback | model | False |
| C006 | callback | callback | callback | callback | model | False |
| C007 | callback | callback | callback | callback | model | False |
| C008 | callback | callback | callback | unclear | model | False |
| C009 | callback | callback | callback | unclear | model | False |
| C010 | callback | unclear | unclear | unclear | model | False |
| C011 | callback | callback | callback | callback | model | False |
| C012 | callback | callback | callback | no | model | False |
| C013 | callback | callback | callback | callback | model | False |
| C014 | callback | callback | callback | callback | model | False |
| C015 | callback | callback | callback | unclear | model | False |
| U001 | unclear | unclear | unclear | unclear | model | False |
| U002 | unclear | unclear | unclear | unclear | model | False |
| U003 | unclear | unclear | unclear | unclear | model | False |
| U004 | unclear | unclear | unclear | unclear | model | False |
| U005 | unclear | unclear | unclear | unclear | model | False |
| U006 | unclear | unclear | unclear | unclear | model | False |
| U007 | unclear | unclear | unclear | unclear | model | False |
| U008 | unclear | unclear | unclear | unclear | model | False |
| U009 | unclear | unclear | unclear | no | model | False |
| U010 | unclear | unclear | unclear | unclear | model | False |
| U011 | unclear | unclear | unclear | unclear | model | False |
| U012 | unclear | unclear | unclear | unclear | model | False |
| U013 | unclear | unclear | unclear | unclear | model | False |
| U014 | unclear | no | no | unclear | model | False |
| U015 | unclear | unclear | unclear | callback | model | False |
