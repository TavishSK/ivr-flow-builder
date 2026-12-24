from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from app.services.ai_intent_service import AIIntentService
from app.services.ollama_client import OllamaClient
from app.services.rule_classifier import classify_intent

ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = ROOT / "backend" / "evaluation" / "intent_dataset.json"
REPORT_DIRECTORY = ROOT / "reports"

EXPECTED_INTENTS = ("yes", "no", "callback", "unclear")
CONFIDENCE_THRESHOLD = 0.7


def load_dataset() -> dict[str, Any]:
    with DATASET_PATH.open(encoding="utf-8") as file:
        dataset = json.load(file)

    samples = dataset.get("samples")

    if not isinstance(samples, list) or len(samples) != 60:
        raise ValueError("The evaluation dataset must contain 60 samples.")

    ids = [sample.get("id") for sample in samples]

    if len(ids) != len(set(ids)):
        raise ValueError("Evaluation sample IDs must be unique.")

    counts = Counter(
        sample.get("label") for sample in samples
    )

    if set(counts) != set(EXPECTED_INTENTS):
        raise ValueError("Dataset labels do not match the four intents.")

    if any(counts[intent] != 15 for intent in EXPECTED_INTENTS):
        raise ValueError(
            "The dataset must contain exactly 15 examples per intent."
        )

    for sample in samples:
        if (
            not isinstance(sample.get("text"), str)
            or not sample["text"].strip()
        ):
            raise ValueError(
                f"Sample {sample.get('id')} has empty caller text."
            )

        if not isinstance(sample.get("group"), str):
            raise TypeError(
                f"Sample {sample.get('id')} has no evaluation group."
            )

    return dataset


def percentile(
    values: list[float],
    percent: float,
) -> float | None:
    if not values:
        return None

    ordered = sorted(values)

    if len(ordered) == 1:
        return round(ordered[0], 3)

    position = (len(ordered) - 1) * percent / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower

    result = (
        ordered[lower] * (1 - weight)
        + ordered[upper] * weight
    )

    return round(result, 3)


def _expected_label(sample: dict[str, Any]) -> str:
    label = sample.get("label", sample.get("expected"))

    if not isinstance(label, str):
        raise TypeError(
            "Evaluation result is missing its expected label."
        )

    return label


def classification_metrics(
    samples: list[dict[str, Any]],
    prediction_key: str,
) -> dict[str, Any]:
    total = len(samples)

    correct = sum(
        sample[prediction_key] == _expected_label(sample)
        for sample in samples
    )

    classified = sum(
        sample[prediction_key] is not None
        for sample in samples
    )

    return {
        "correct": correct,
        "incorrect": total - correct,
        "total": total,
        "accuracy_percent": round(correct / total * 100, 2),
        "classified": classified,
        "coverage_percent": round(classified / total * 100, 2),
    }


def calculate_group_metrics(
    samples: list[dict[str, Any]],
) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for sample in samples:
        grouped[sample["group"]].append(sample)

    result = {}

    for group, group_samples in sorted(grouped.items()):
        result[group] = {
            "sample_count": len(group_samples),
            "model_only": classification_metrics(
                group_samples,
                "model_prediction",
            ),
            "effective_ai_pipeline": classification_metrics(
                group_samples,
                "pipeline_prediction",
            ),
            "rule_based": classification_metrics(
                group_samples,
                "rule_prediction",
            ),
        }

    return result


def calculate_per_intent_metrics(
    samples: list[dict[str, Any]],
) -> dict[str, Any]:
    result = {}

    for intent in EXPECTED_INTENTS:
        selected = [
            sample
            for sample in samples
            if _expected_label(sample) == intent
        ]

        result[intent] = {
            "sample_count": len(selected),
            "model_only": classification_metrics(
                selected,
                "model_prediction",
            ),
            "effective_ai_pipeline": classification_metrics(
                selected,
                "pipeline_prediction",
            ),
            "rule_based": classification_metrics(
                selected,
                "rule_prediction",
            ),
        }

    return result


async def evaluate_dataset(
    model_name: str,
    timeout_seconds: float,
) -> dict[str, Any]:
    dataset = load_dataset()

    client = OllamaClient(
        model=model_name,
        timeout_seconds=timeout_seconds,
    )

    ai_service = AIIntentService(
        client=client,
        timeout_seconds=timeout_seconds,
    )

    results: list[dict[str, Any]] = []

    model_latencies: list[float] = []
    pipeline_latencies: list[float] = []
    rule_latencies: list[float] = []

    fallback_count = 0
    model_attempts = 0
    model_failures = 0
    invalid_model_responses = 0
    model_output_count = 0
    cache_count = 0

    print(f"Dataset: {len(dataset['samples'])} caller replies")
    print(f"Model: {model_name}")
    print(f"Timeout per inference: {timeout_seconds:.2f} seconds")
    print("Starting sequential evaluation...\n")

    for index, sample in enumerate(dataset["samples"], start=1):
        caller_text = sample["text"]
        expected_label = sample["label"]

        # Standalone deterministic rule-based baseline.
        rule_started = perf_counter()
        rule_result = classify_intent(caller_text)
        rule_latency_ms = (perf_counter() - rule_started) * 1000

        rule_latencies.append(rule_latency_ms)

        # Actual AI service, including retries, confidence checks,
        # caching and the rule-based fallback path.
        ai_started = perf_counter()

        decision = await ai_service.classify(
            caller_text=caller_text,
            node_id="evaluation_node",
            intents=list(EXPECTED_INTENTS),
            confidence_threshold=CONFIDENCE_THRESHOLD,
            flow_id="fixed_evaluation_dataset",
            flow_version=1,
        )

        pipeline_elapsed_ms = (
            perf_counter() - ai_started
        ) * 1000

        pipeline_latencies.append(pipeline_elapsed_ms)

        # Model-only result is recorded even when confidence is below
        # the runtime threshold. Failed model calls have no prediction.
        model_prediction = decision.model_intent

        # The pipeline has no usable intent when its fallback edge
        # is selected. Such samples count as incorrect.
        pipeline_prediction = (
            None if decision.use_fallback else decision.intent
        )

        if decision.model_latency_ms is not None:
            model_latencies.append(
                decision.model_latency_ms
            )

        if model_prediction is not None:
            model_output_count += 1

        if decision.use_fallback:
            fallback_count += 1

        if decision.decision_path == "cache":
            cache_count += 1

        model_attempts += decision.model_attempts
        model_failures += decision.model_failures
        invalid_model_responses += (
            decision.invalid_model_responses
        )

        result = {
            "id": sample["id"],
            "text": caller_text,
            "group": sample["group"],
            "expected": expected_label,
            "model_prediction": model_prediction,
            "model_confidence": decision.model_confidence,
            "pipeline_prediction": pipeline_prediction,
            "rule_prediction": rule_result.intent,
            "decision_path": decision.decision_path,
            "fallback_used": decision.use_fallback,
            "fallback_reason": decision.fallback_reason,
            "model_latency_ms": (
                round(decision.model_latency_ms, 3)
                if decision.model_latency_ms is not None
                else None
            ),
            "pipeline_latency_ms": round(
                pipeline_elapsed_ms,
                3,
            ),
            "rule_latency_ms": round(
                rule_latency_ms,
                3,
            ),
            "model_attempts": decision.model_attempts,
            "model_failures": decision.model_failures,
            "invalid_model_responses": (
                decision.invalid_model_responses
            ),
        }

        results.append(result)

        model_display = model_prediction or "unclassified"
        pipeline_display = pipeline_prediction or "fallback"

        print(
            f"[{index:02d}/60] {sample['id']} "
            f"expected={expected_label:<8} "
            f"model={model_display:<8} "
            f"pipeline={pipeline_display:<8} "
            f"path={decision.decision_path}"
        )

    model_metrics = classification_metrics(
        results,
        "model_prediction",
    )

    pipeline_metrics = classification_metrics(
        results,
        "pipeline_prediction",
    )

    rule_metrics = classification_metrics(
        results,
        "rule_prediction",
    )

    total = len(results)

    report = {
        "report_title": "IVR AI Intent Classification Evaluation",
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset": {
            "name": dataset["dataset_name"],
            "version": dataset["dataset_version"],
            "sample_count": total,
            "label_distribution": dict(
                Counter(_expected_label(sample) for sample in results)
            ),
            "group_distribution": dict(
                Counter(sample["group"] for sample in results)
            ),
        },
        "configuration": {
            "model": model_name,
            "timeout_seconds": timeout_seconds,
            "confidence_threshold": CONFIDENCE_THRESHOLD,
            "intents": list(EXPECTED_INTENTS),
            "evaluation_order": "sequential",
        },
        "model_only": {
            **model_metrics,
            "latency_ms": {
                "count": len(model_latencies),
                "p50": percentile(model_latencies, 50),
                "p95": percentile(model_latencies, 95),
            },
        },
        "effective_ai_pipeline": {
            **pipeline_metrics,
            "fallback_count": fallback_count,
            "fallback_rate_percent": round(
                fallback_count / total * 100,
                2,
            ),
            "latency_ms": {
                "count": len(pipeline_latencies),
                "p50": percentile(pipeline_latencies, 50),
                "p95": percentile(pipeline_latencies, 95),
            },
        },
        "rule_based": {
            **rule_metrics,
            "latency_ms": {
                "count": len(rule_latencies),
                "p50": percentile(rule_latencies, 50),
                "p95": percentile(rule_latencies, 95),
            },
        },
        "model_diagnostics": {
            "model_outputs_received": model_output_count,
            "model_attempts": model_attempts,
            "model_failures": model_failures,
            "samples_with_model_output": model_output_count,
            "invalid_model_responses": invalid_model_responses,
            "cache_hits": cache_count,
        },
        "per_intent": calculate_per_intent_metrics(results),
        "per_group": calculate_group_metrics(results),
        "no_input_handling": {
            "included_in_60_reply_dataset": False,
            "handled_by": "collect-node timeout and no_input edge",
            "automated_runtime_test": (
                "test_collect_timeout_retries_then_uses_no_input"
            ),
        },
        "samples": results,
    }

    return report


def format_metric(value: Any) -> str:
    if value is None:
        return "N/A"

    return str(value)


def render_markdown(report: dict[str, Any]) -> str:
    model = report["model_only"]
    pipeline = report["effective_ai_pipeline"]
    rules = report["rule_based"]
    diagnostics = report["model_diagnostics"]
    config = report["configuration"]

    lines = [
        "# IVR AI Intent Classification Evaluation",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "## 1. Evaluation Configuration",
        "",
        f"- Dataset: {report['dataset']['name']}",
        f"- Dataset version: {report['dataset']['version']}",
        f"- Samples: {report['dataset']['sample_count']}",
        f"- Model: {config['model']}",
        f"- Confidence threshold: {config['confidence_threshold']}",
        f"- Model timeout: {config['timeout_seconds']} seconds",
        "- Evaluation order: sequential",
        "",
        "## 2. Overall Results",
        "",
        "| Metric | Model only | Effective AI pipeline | Rule based |",
        "|---|---:|---:|---:|",
        (
            "| Accuracy | "
            f"{model['accuracy_percent']}% | "
            f"{pipeline['accuracy_percent']}% | "
            f"{rules['accuracy_percent']}% |"
        ),
        (
            "| Correct | "
            f"{model['correct']}/{model['total']} | "
            f"{pipeline['correct']}/{pipeline['total']} | "
            f"{rules['correct']}/{rules['total']} |"
        ),
        (
            "| Coverage | "
            f"{model['coverage_percent']}% | "
            f"{pipeline['coverage_percent']}% | "
            f"{rules['coverage_percent']}% |"
        ),
        "",
        "Unclassified model or pipeline outcomes count as incorrect.",
        "",
        "## 3. Per-Intent Accuracy",
        "",
        "| Intent | Samples | Model only | Effective AI | Rule based |",
        "|---|---:|---:|---:|---:|",
    ]

    for intent, metrics in report["per_intent"].items():
        lines.append(
            f"| {intent} | {metrics['sample_count']} | "
            f"{metrics['model_only']['accuracy_percent']}% | "
            f"{metrics['effective_ai_pipeline']['accuracy_percent']}% | "
            f"{metrics['rule_based']['accuracy_percent']}% |"
        )

    lines.extend([
        "",
        "## 4. Evaluation Group Accuracy",
        "",
        "| Group | Samples | Model only | Effective AI | Rule based |",
        "|---|---:|---:|---:|---:|",
    ])

    for group, metrics in report["per_group"].items():
        lines.append(
            f"| {group} | {metrics['sample_count']} | "
            f"{metrics['model_only']['accuracy_percent']}% | "
            f"{metrics['effective_ai_pipeline']['accuracy_percent']}% | "
            f"{metrics['rule_based']['accuracy_percent']}% |"
        )

    lines.extend([
        "",
        "## 5. Latency",
        "",
        "| Measurement | p50 (ms) | p95 (ms) | Samples |",
        "|---|---:|---:|---:|",
    ])

    for name, metrics in (
        ("Model inference", model["latency_ms"]),
        ("Effective AI pipeline", pipeline["latency_ms"]),
        ("Rule classifier", rules["latency_ms"]),
    ):
        lines.append(
            f"| {name} | {format_metric(metrics['p50'])} | "
            f"{format_metric(metrics['p95'])} | {metrics['count']} |"
        )

    lines.extend([
        "",
        "## 6. Fallback and Model Diagnostics",
        "",
        f"- Fallback count: {pipeline['fallback_count']}",
        f"- Fallback rate: {pipeline['fallback_rate_percent']}%",
        f"- Model outputs received: {diagnostics['model_outputs_received']}",
        f"- Model attempts: {diagnostics['model_attempts']}",
        f"- Model failures: {diagnostics['model_failures']}",
        (
            "- Invalid model responses: "
            f"{diagnostics['invalid_model_responses']}"
        ),
        f"- Cache hits: {diagnostics['cache_hits']}",
        "",
        "## 7. No-Input Handling",
        "",
        (
            "Silence is not sent to the language model as ordinary text. "
            "It is handled by the collect-node timeout and no_input edge. "
            "The existing runtime timeout test covers this behaviour."
        ),
        "",
        "## 8. Interpretation",
        "",
        (
            "The model-only result measures the raw allowed intent returned "
            "by the model, irrespective of the confidence threshold. "
            "The effective AI pipeline result measures the intent actually "
            "accepted by the AI service after confidence checks and "
            "rule-based fallback. An unclassified or fallback-edge outcome "
            "is counted as incorrect for classification accuracy."
        ),
        "",
        (
            "These are measured results from the configured local environment. "
            "They are not estimates and may vary across hardware, model versions, "
            "and Ollama availability."
        ),
        "",
        "## 9. Sample-Level Results",
        "",
        "| ID | Expected | Model | Pipeline | Rules | Path | Fallback |",
        "|---|---|---|---|---|---|---|",
    ])

    for sample in report["samples"]:
        model_prediction = sample["model_prediction"] or "unclassified"
        pipeline_prediction = (
            sample["pipeline_prediction"] or "unclassified"
        )

        lines.append(
            f"| {sample['id']} | {sample['expected']} | "
            f"{model_prediction} | {pipeline_prediction} | "
            f"{sample['rule_prediction']} | "
            f"{sample['decision_path']} | "
            f"{sample['fallback_used']} |"
        )

    lines.append("")
    return "\n".join(lines)


async def async_main(args: argparse.Namespace) -> None:
    report = await evaluate_dataset(
        model_name=args.model,
        timeout_seconds=args.timeout,
    )

    REPORT_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = REPORT_DIRECTORY / "AI_EVALUATION.json"
    markdown_path = REPORT_DIRECTORY / "AI_EVALUATION.md"

    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    markdown_path.write_text(
        render_markdown(report),
        encoding="utf-8",
    )

    print("\n========== EVALUATION SUMMARY ==========")
    print(
        "Model-only accuracy: "
        f"{report['model_only']['accuracy_percent']}%"
    )
    print(
        "Effective AI pipeline accuracy: "
        f"{report['effective_ai_pipeline']['accuracy_percent']}%"
    )
    print(
        "Rule-based accuracy: "
        f"{report['rule_based']['accuracy_percent']}%"
    )
    print(
        "Fallback rate: "
        f"{report['effective_ai_pipeline']['fallback_rate_percent']}%"
    )
    print(
        "Model latency p50/p95: "
        f"{report['model_only']['latency_ms']['p50']} / "
        f"{report['model_only']['latency_ms']['p95']} ms"
    )
    print(
        "Rule latency p50/p95: "
        f"{report['rule_based']['latency_ms']['p50']} / "
        f"{report['rule_based']['latency_ms']['p95']} ms"
    )
    print(
        "Model failures: "
        f"{report['model_diagnostics']['model_failures']}"
    )
    print("\nReports generated:")
    print(json_path)
    print(markdown_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the IVR AI intent classifier."
    )

    parser.add_argument(
        "--model",
        default=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(
            os.getenv("OLLAMA_TIMEOUT_SECONDS", "3.0")
        ),
    )

    args = parser.parse_args()

    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero.")

    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
