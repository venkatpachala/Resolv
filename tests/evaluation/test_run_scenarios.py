"""The refund scenarios print what happened step by step, fail loudly, and the API checklist stays complete."""
from pathlib import Path

from evaluation import run_scenarios
from evaluation.simulators.workflow_sim import ScenarioResult, run_platform_scenarios

ROOT = Path(__file__).resolve().parents[2]


def test_the_three_money_scenarios_pass_and_print_every_check(capsys):
    code = run_scenarios.main([])
    out = capsys.readouterr().out
    assert code == 0
    assert "3 of 3 scenarios passed" in out
    for scenario in ("S006", "S010", "S009"):
        assert scenario in out
    assert "PASS  after start the run is waiting_approval" in out
    assert "PASS  refund calls before approval = 0" in out
    assert "PASS  refund calls in total = 1" in out
    assert "PASS  second approve is refused with HTTP 409" in out
    assert "PASS  final status is cancelled" in out
    assert "FAIL" not in out


def test_results_record_the_steps_and_the_outside_calls():
    approve = run_platform_scenarios(["S006"])[0]
    reject = run_platform_scenarios(["S010"])[0]
    names = [name for name, _status in approve.steps]
    assert names[:5] == ["assert_auth", "fetch_order", "evaluate_policy", "collect_inputs", "require_approval"]
    assert "execute_refund" in names
    assert [call.split()[0] for call in approve.calls] == ["shopify_get_order", "stripe_refund"]
    assert "idem=yes" in approve.calls[1]
    assert [call.split()[0] for call in reject.calls] == ["shopify_get_order"]
    assert "execute_refund" not in [name for name, _status in reject.steps]


def test_a_failed_expectation_exits_nonzero_and_says_which(monkeypatch, capsys):
    bad = ScenarioResult(id="S006", passed=False, status="failed", stripe=2,
                         status_after_start="waiting_approval", failures=["stripe expected 1 got 2"])
    monkeypatch.setattr(run_scenarios, "run_platform_scenarios", lambda ids=None: [bad])
    assert run_scenarios.main(["--ids", "S006"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  refund calls in total = 1 (got 2)" in out
    assert "FAIL  final status is succeeded (got failed)" in out
    assert "0 of 1 scenarios passed" in out


def test_an_unknown_scenario_id_is_refused(capsys):
    assert run_scenarios.main(["--ids", "S999"]) == 2
    assert "S999" in capsys.readouterr().out


def test_every_registered_tool_and_outside_service_is_in_the_api_checklist():
    from tools.bootstrap import register_default_tools
    from tools.registry import TOOL_REGISTRY

    register_default_tools()
    text = (ROOT / "docs" / "api-calls.md").read_text(encoding="utf-8")
    assert [name for name in TOOL_REGISTRY.list_tools() if f"`{name}`" not in text] == []
    for service in ("OpenAI chat", "OpenAI embeddings", "Gmail sign-in", "Brand webhook", "Alert webhook", "Sentry", "Pinecone"):
        assert service in text, service
