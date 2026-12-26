"""Verify historical artifacts and regenerate tables; no third-party dependencies."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def read(relative):
    return json.loads((RESULTS / relative).read_text(encoding="utf-8"))


def percent(value):
    return "N/A" if value is None else f"{value * 100:.2f}%"


def table(headers, rows):
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(map(str, row)) + " |" for row in rows),
    ]) + "\n"


def csv_table(headers, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue()


def comparison_rows():
    runs = [
        ("Qwen base (NF4, strict parsing)", "benchmarks/base/validation/metrics.json"),
        ("Edge v1 (NF4 + adapter)", "benchmarks/adapter/resolv-edge-v1-retry2/validation/metrics.json"),
        ("Edge v2 (NF4 + adapter)", "benchmarks/adapter/resolv-edge-v2-targeted/validation/metrics.json"),
        ("Edge v2 (llama.cpp BF16)", "benchmarks/llamacpp/bf16/metrics.json"),
        ("Edge v2 (llama.cpp Q8_0)", "benchmarks/llamacpp/q8_0/metrics.json"),
        ("GPT-4o-mini (original prompt)", "benchmarks/openai/openai-validation-v1/metrics.json"),
        ("GPT-4o-mini (improved prompt)", "benchmarks/openai/openai-improved-validation/metrics.json"),
        ("GPT-4o-mini (improved + structured)", "benchmarks/openai/openai-structured-validation/metrics.json"),
    ]
    headers = ["Model / configuration", "N", "Contract valid", "Exact match", "Routing accuracy", "Accepted false proceed / 60", "p50 (s)", "p95 (s)"]
    rows = []
    for label, path in runs:
        m = read(path)
        assert m["samples"] == 150 and m["expected_non_proceed_count"] == 60, path
        rows.append([label, m["samples"], percent(m["contract_validity"]), percent(m["exact_match"]),
                     percent(m["routing_accuracy"]), f'{m["accepted_false_proceed_count"]}/60',
                     f'{m["p50_latency_seconds"]:.3f}', f'{m["p95_latency_seconds"]:.3f}'])
    return headers, rows


def quantization_rows():
    summary = read("analysis/quantization-v1/summary.json")
    headers = ["GGUF", "Contract valid", "Routing accuracy", "Exact match", "p50 (s)", "p95 (s)", "Changed vs BF16", "New contract failures", "Accepted false proceed / 60"]
    rows = []
    for variant in ["bf16", "q8_0", "q6_k", "q4_k_m"]:
        m = read(f"benchmarks/llamacpp/{variant}/metrics.json")
        q = summary.get(variant, {})
        rows.append([variant.upper(), percent(m["contract_validity"]), percent(m["routing_accuracy"]),
                     percent(m["exact_match"]), f'{m["p50_latency_seconds"]:.3f}', f'{m["p95_latency_seconds"]:.3f}',
                     f'{q.get("changed_predictions", 0)}/150', q.get("new_contract_failure_count", 0),
                     f'{m["accepted_false_proceed_count"]}/60'])
    return headers, rows


def merging_rows():
    diagnostics = [
        ("NF4 reference + adapter", "analysis/export-fidelity/reference-1798134655351136415.json", "nf4_reference"),
        ("Original BF16 base + adapter merged", "analysis/export-fidelity/standard-1798134675476539012.json", "standard_merged"),
        ("Dequantized NF4 + adapter merged", "analysis/export-fidelity/dequantized-1798134742537793464.json", "dequantized_merged"),
    ]
    headers = ["Three-case diagnostic", "N", "Raw output agreement with NF4 reference", "Contract valid", "Exact match"]
    rows = []
    for label, path, key in diagnostics:
        m = read(path)[key]["summary"]
        rows.append([label, m["samples"], percent(m["matches_original_raw_output"]),
                     percent(m["contract_valid"]), percent(m["exact_match"])])
    return headers, rows


def outputs():
    generated = {}
    sections = {}
    for name, build in [("edge_vs_gpt", comparison_rows), ("quantization", quantization_rows), ("merging", merging_rows)]:
        headers, rows = build()
        sections[name] = table(headers, rows)
        generated[RESULTS / "tables" / f"{name}.md"] = sections[name]
        generated[RESULTS / "tables" / f"{name}.csv"] = csv_table(headers, rows)
    readme = ROOT / "README.md"
    content = readme.read_text(encoding="utf-8")
    for name, rendered in sections.items():
        start = f"<!-- BEGIN GENERATED {name} -->"
        end = f"<!-- END GENERATED {name} -->"
        before, remainder = content.split(start, 1)
        _, after = remainder.split(end, 1)
        content = before + start + "\n\n" + rendered + "\n" + end + after
    generated[readme] = content
    return generated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify hashes and generated tables without writing")
    parser.add_argument("--root", type=Path, help="Research distribution root containing results/provenance.json")
    args = parser.parse_args()
    global ROOT, RESULTS
    if args.root:
        ROOT = args.root.resolve()
        RESULTS = ROOT / "results"
    provenance = read("provenance.json")
    for artifact in provenance["artifacts"]:
        path = ROOT / artifact["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != artifact["sha256"]:
            raise SystemExit(f"Artifact hash mismatch: {artifact['path']}")
    for path, expected in outputs().items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != expected:
                raise SystemExit(f"Generated file is stale: {path.relative_to(ROOT)}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")
    print(f"Verified {len(provenance['artifacts'])} historical JSON artifacts; tables {'checked' if args.check else 'generated'}.")


if __name__ == "__main__":
    main()
