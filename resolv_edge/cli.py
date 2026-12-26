"""Self-service V2 tooling. No training or paid API calls are invoked here."""
import argparse
import importlib.metadata
import hashlib
import json
import os
import platform
import shutil
import sys
from pathlib import Path

from .artifacts import BASE_MODEL, BASE_REVISION, download, home, load_manifest, verify
from .contracts import SupervisorPrediction, SupervisorRequest


def request_for(message, context):
    return SupervisorRequest.model_validate_json(json.dumps({"message": message, "context": context}))


def smoke_rows():
    from .runtime import messages
    cases = json.loads((Path(__file__).parent / "release/smoke.json").read_text())
    rows = []
    for case in cases:
        req = SupervisorRequest.model_validate_json(json.dumps(case["request"]))
        rows.append({"prompt": messages(req), "completion": [{"role": "assistant", "content": json.dumps(case["expected"])}]})
    return rows


def parser():
    p = argparse.ArgumentParser(prog="resolv-edge", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Report platform, optional dependencies and runtime availability")
    info = sub.add_parser("info", help="Model/data status, hashes and known limitations")
    info.add_argument("kind", choices=["model", "dataset", "all"], default="all", nargs="?")
    get = sub.add_parser("download", help="Download verified allowlisted files at an immutable Hub revision")
    get.add_argument("kind", choices=["model", "dataset"])
    get.add_argument("--repo")
    get.add_argument("--revision")
    get.add_argument("--manifest", type=Path)
    get.add_argument("--output", type=Path)
    get.add_argument("--component", choices=["adapter", "gguf", "all"], default="adapter")
    get.add_argument("--offline", action="store_true")
    check = sub.add_parser("verify", help="Verify a local approved model or dataset bundle")
    check.add_argument("--directory", type=Path, required=True)
    check.add_argument("--manifest", type=Path, required=True)
    check.add_argument("--component", choices=["adapter", "gguf", "all"], default="all")
    for name in ["infer", "chat", "serve", "benchmark"]:
        q = sub.add_parser(name)
        q.add_argument("--backend", choices=["adapter", "gguf"], default="gguf")
        q.add_argument("--adapter", default=str(home() / "models/resolv-edge-v2-targeted/adapter"))
        q.add_argument("--base-model", default=BASE_MODEL)
        q.add_argument("--model", default=str(home() / "models/resolv-edge-v2-targeted/adapter/gguf/resolv-edge-v2-q8_0.gguf"))
        q.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
        q.add_argument("--offline", action="store_true")
        q.add_argument("--llama-server")
        q.add_argument("--gpu-layers", type=int, default=0)
        if name in ["infer", "chat"]:
            q.add_argument("--context-json", default="{}")
        if name == "infer":
            q.add_argument("--message", required=True)
        if name == "serve":
            q.add_argument("--host", default="127.0.0.1")
            q.add_argument("--port", type=int, default=8100)
        if name == "benchmark":
            data = q.add_mutually_exclusive_group(required=True)
            data.add_argument("--dataset", type=Path)
            data.add_argument("--smoke", action="store_true")
            q.add_argument("--replay", type=Path, help="Score saved predictions without loading a model")
            q.add_argument("--limit", type=int)
            q.add_argument("--output", type=Path, required=True)
    return p


def benchmark(args):
    from .artifacts import sha256
    from .runtime import make_runtime
    from .scoring import read_jsonl, evaluate_sample, summarize
    rows = smoke_rows() if args.smoke else read_jsonl(args.dataset)
    if args.limit is not None:
        if args.limit <= 0:
            raise ValueError("--limit must be positive")
        rows = rows[:args.limit]
    if not rows:
        raise ValueError("Empty dataset")
    cases = [(SupervisorRequest.model_validate_json(x["prompt"][-1]["content"]), SupervisorPrediction.model_validate_json(x["completion"][0]["content"])) for x in rows]
    from .validation import validate_prediction_context
    for request, expected in cases:
        validate_prediction_context(request, expected)
    request_hashes = [hashlib.sha256(json.dumps(req.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()).hexdigest() for req, _ in cases]
    saved = read_jsonl(args.replay) if args.replay else None
    if saved is not None:
        if len(saved) != len(cases) or [x["sample_index"] for x in saved] != list(range(1, len(cases) + 1)):
            raise ValueError("Replay size/index alignment mismatch")
        if any(x["expected"] != exp.model_dump(mode="json") for x, (_, exp) in zip(saved, cases)):
            raise ValueError("Replay gold alignment mismatch")
        if any(x.get("request_sha256", digest) != digest for x, digest in zip(saved, request_hashes)):
            raise ValueError("Replay request hash alignment mismatch")
    if args.output.exists():
        raise FileExistsError("Choose a new output directory; historical outputs are never overwritten")
    runtime = None if saved is not None else make_runtime(args)
    try:
        if runtime:
            runtime.load()
        results = []
        for i, (request, expected) in enumerate(cases, 1):
            generation = saved[i-1] if saved is not None else runtime.generate(request)
            result = evaluate_sample(request, expected, generation)
            result["sample_index"] = i
            result["request_sha256"] = request_hashes[i-1]
            results.append(result)
    finally:
        if runtime:
            runtime.close()
    metrics = summarize(results)
    from .training.audit_operational import audit, continuation_consistent
    operational, _ = audit(results, rows)
    useful = 0
    for (request, expected), result in zip(cases, results):
        if expected.disposition.value != "proceed" or not result["context_valid"]:
            continue
        predicted = SupervisorPrediction.model_validate_json(json.dumps(result["predicted"]))
        if result["route_correct"] and continuation_consistent(request, predicted) and all(result["predicted"][key] == result["expected"][key] for key in ["primary_intent", "context_relation", "request_shape", "disposition"]):
            useful += 1
    gold_proceed = sum(expected.disposition.value == "proceed" for _, expected in cases)
    metrics["operational"] = {**operational, "strict_useful_proceed_count": useful, "gold_proceed_count": gold_proceed, "strict_useful_proceed_coverage": useful / gold_proceed if gold_proceed else None}
    metrics["replay_alignment"] = ("request_hashes_indices_and_gold" if all("request_sha256" in x for x in saved) else "legacy_indices_and_gold_only") if saved is not None else "new_requests_hashed"
    metrics["latency_measurement"] = "saved_generation_timings_not_replay_runtime" if saved is not None else "local_generation_request_seconds"
    metrics.update({"execution": "offline_replay" if saved is not None else "new_local_inference", "suite": "development_smoke_not_research_accuracy" if args.smoke else "supplied_validation", "dataset_sha256": None if args.smoke else sha256(args.dataset), "base_revision": BASE_REVISION, "backend": args.backend, "quantization": "gguf" if args.backend == "gguf" else ("nf4" if args.device == "cuda" else None), "qualified_historical_result": False})
    args.output.mkdir(parents=True)
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    (args.output / "predictions.jsonl").write_text("".join(json.dumps(x) + "\n" for x in results))
    print(json.dumps(metrics, indent=2))


def run(args):
    if args.command == "doctor":
        versions = {}
        for name in ["pydantic", "huggingface_hub", "torch", "transformers", "peft", "bitsandbytes", "fastapi", "uvicorn"]:
            try:
                versions[name] = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                versions[name] = None
        print(json.dumps({"python": sys.version, "platform": platform.platform(), "artifact_home": str(home()), "llama_server": os.environ.get("LLAMA_SERVER") or shutil.which("llama-server"), "packages": versions, "mode": "research_shadow_only", "base_revision": BASE_REVISION}, indent=2))
    elif args.command == "info":
        print((Path(__file__).parent / "release/registry.json").read_text())
    elif args.command == "verify":
        print(json.dumps({"verified_files": verify(args.directory, load_manifest(args.manifest), args.component)}, indent=2))
    elif args.command == "download":
        manifest = args.manifest or Path(__file__).parent / "release" / f"{args.kind}-manifest.json"
        output = args.output or (home() / ("models/resolv-edge-v2-targeted/adapter" if args.kind == "model" else "data"))
        files = download(args.kind, output, manifest, args.repo, args.revision, args.component if args.kind == "model" else "all", args.offline)
        print(json.dumps({"output": str(output), "verified_files": files}, indent=2))
    elif args.command == "benchmark":
        benchmark(args)
    else:
        from .runtime import make_runtime, assess
        runtime = make_runtime(args)
        if args.command == "serve":
            import uvicorn
            from .http_api import create_app
            uvicorn.run(create_app(runtime), host=args.host, port=args.port)
            return
        context = json.loads(args.context_json)
        runtime.load()
        try:
            while True:
                if args.command == "infer":
                    message = args.message
                else:
                    try:
                        message = input("customer> ")
                    except EOFError:
                        break
                    if message.strip() in ["/quit", "/exit"]:
                        break
                request = request_for(message, context)
                result = assess(request, runtime.generate(request))
                print(json.dumps(result, indent=2))
                if args.command == "infer":
                    break
                if result["accepted_prediction"]:
                    predicted = result["prediction"]
                    if predicted["primary_intent"] != "unknown" and predicted["disposition"] == "proceed":
                        context["active_intent"] = predicted["primary_intent"]
                # Session context is illustrative, never authorization or proof of tool execution.
                history = context.setdefault("recent_history", [])
                history.extend([{"role": "customer", "content": message}, {"role": "assistant", "content": json.dumps(result.get("prediction"))}])
                context["recent_history"] = history[-4:]
        finally:
            runtime.close()


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        run(args)
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        print(f"resolv-edge: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0
