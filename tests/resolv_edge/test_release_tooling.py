import json
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from resolv_edge import artifacts
from resolv_edge.cli import main, smoke_rows
from resolv_edge.http_api import create_app
from resolv_edge.runtime import assess
from resolv_edge.contracts import SupervisorRequest


PRED = {"primary_intent": "return", "secondary_intents": [], "dialogue_act": "request", "context_relation": "new", "request_shape": "single", "disposition": "proceed", "risk_flags": [], "reason_code": "clear_request"}


def generation(pred=PRED):
    return {"raw_output": json.dumps(pred), "input_tokens": 350, "output_tokens": 44, "latency_seconds": .1}


def spec(tmp_path, value=b"model"):
    source = tmp_path / "source.bin"
    source.write_bytes(value)
    manifest = tmp_path / "trusted.json"
    manifest.write_text(json.dumps({"schema_version": 1, "kind": "model", "files": [{"path": "adapter.bin", "bytes": len(value), "sha256": artifacts.sha256(source)}]}))
    return source, manifest


@pytest.mark.parametrize("name", ["../escape", "/absolute", "folder\\escape", ""])
def test_manifest_rejects_unsafe_paths(tmp_path, name):
    _, manifest = spec(tmp_path)
    data = json.loads(manifest.read_text()); data["files"][0]["path"] = name
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        artifacts.load_manifest(manifest)


def test_download_checks_pinned_identity_and_preserves_conflicts(tmp_path, monkeypatch):
    source, manifest = spec(tmp_path)
    hub = types.ModuleType("huggingface_hub")
    hub.hf_hub_download = lambda **kw: str(source)
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    output = tmp_path / "out"
    with pytest.raises(ValueError, match="immutable"):
        artifacts.download("model", output, manifest, "owner/model", "main")
    assert artifacts.download("model", output, manifest, "owner/model", "a" * 40) == ["adapter.bin"]
    (output / "adapter.bin").write_bytes(b"owner changed file")
    with pytest.raises(FileExistsError):
        artifacts.download("model", output, manifest, "owner/model", "a" * 40)
    assert (output / "adapter.bin").read_bytes() == b"owner changed file"


def test_download_does_not_remove_owner_partial(tmp_path, monkeypatch):
    source, manifest = spec(tmp_path)
    hub = types.ModuleType("huggingface_hub");hub.hf_hub_download = lambda **kw: str(source)
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    output = tmp_path / "out";output.mkdir()
    partial = output / "adapter.bin.partial";partial.write_bytes(b"owner partial")
    with pytest.raises(FileExistsError):
        artifacts.download("model", output, manifest, "owner/model", "a" * 40)
    assert partial.read_bytes() == b"owner partial"


def test_checksum_detects_changed_bytes(tmp_path):
    source, manifest = spec(tmp_path);root = tmp_path / "bundle";root.mkdir()
    (root / "adapter.bin").write_bytes(source.read_bytes())
    assert artifacts.verify(root, artifacts.load_manifest(manifest)) == ["adapter.bin"]
    (root / "adapter.bin").write_bytes(b"wrong")
    with pytest.raises(ValueError):
        artifacts.verify(root, artifacts.load_manifest(manifest))


def test_shadow_generation_never_authorizes_action():
    request = SupervisorRequest.model_validate_json('{"message":"Return the shoes.","context":{}}')
    result = assess(request, generation())
    assert result["accepted_prediction"] and result["advisory_route"] == "identity_gate"
    assert result["authoritative"] is False
    invalid = {**PRED, "context_relation": "continue"}
    assert assess(request, generation(invalid))["validation_error"] == "context_validation_failed"


def test_http_real_boundary_and_fatal_error_handling():
    class Runtime:
        failed = False
        def load(self): pass
        def close(self): pass
        def generate(self, request):
            if self.failed: raise RuntimeError("fatal")
            return generation()
    runtime = Runtime()
    with TestClient(create_app(runtime)) as client:
        assert client.get("/ready").status_code == 200
        assert client.post("/v1/supervisor/predict", json={"message": "Return the shoes.", "context": {}}).json()["authoritative"] is False
        assert client.post("/v1/supervisor/predict", json={"message": ""}).status_code == 422
        assert client.post("/v1/supervisor/predict", content="x" * 32769).status_code == 413
        runtime.failed = True
        assert client.post("/v1/supervisor/predict", json={"message": "Return it.", "context": {}}).status_code == 503
        assert client.get("/ready").status_code == 503


def test_smoke_replay_cli_does_not_load_models(tmp_path):
    from resolv_edge.scoring import evaluate_sample
    from resolv_edge.contracts import SupervisorPrediction
    rows = []
    for i, sample in enumerate(smoke_rows(), 1):
        req = SupervisorRequest.model_validate_json(sample["prompt"][-1]["content"])
        expected = SupervisorPrediction.model_validate_json(sample["completion"][0]["content"])
        result = evaluate_sample(req, expected, generation(expected.model_dump(mode="json")))
        rows.append({**result, "sample_index": i})
    saved = tmp_path / "predictions.jsonl"; saved.write_text("".join(json.dumps(x) + "\n" for x in rows))
    assert main(["benchmark", "--smoke", "--replay", str(saved), "--output", str(tmp_path / "results")]) == 0
    metrics = json.loads((tmp_path / "results/metrics.json").read_text())
    assert metrics["execution"] == "offline_replay" and metrics["samples"] == 3
    assert metrics["qualified_historical_result"] is False
    assert metrics["operational"]["strict_useful_proceed_count"] == 3
    assert metrics["operational"]["gold_proceed_count"] == 3
    assert metrics["replay_alignment"] == "legacy_indices_and_gold_only"
    rows[0]["request_sha256"] = "0" * 64
    saved.write_text("".join(json.dumps(x) + "\n" for x in rows))
    assert main(["benchmark", "--smoke", "--replay", str(saved), "--output", str(tmp_path / "bad-alignment")]) == 2
    assert not (tmp_path / "bad-alignment").exists()
