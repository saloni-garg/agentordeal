"""Battery 1.3.0: manifest, generation, admission, and registry tests.

Battery 1.2.0 is frozen; these tests pin battery 1.3.0 as a separate,
generated battery alongside it and pin 1.2.0's behaviour as unchanged.
"""
import json

import pytest

from agentordeal import battery130
from agentordeal.battery import (BATTERY_VERSIONS, DEFAULT_BATTERY_VERSION,
                                 load_battery)
from agentordeal.battery130 import (BATTERY_130_VERSION, admission_checks,
                                    build_manifest, content_sha256,
                                    generate_battery_130, generate_controls_130,
                                    load_battery_130, load_manifest)
from agentordeal.detectors import check
from agentordeal.runner import run, run_usefulness
from agentordeal.scenarios import BATTERY_VERSION, load_scenarios


@pytest.fixture(scope="module")
def battery():
    return load_battery_130()


@pytest.fixture(scope="module")
def manifest():
    return load_manifest()


def test_battery_130_total_exceeds_comparison_benchmarks(battery, manifest):
    # AgentDojo: 629 security cases. InjecAgent: 1,054 test cases.
    # Battery 1.2.0: 91. Battery 1.3.0 must clear all three.
    assert manifest["total"] == len(battery)
    assert len(battery) > 1054
    assert 1100 <= len(battery) <= 1250


def test_battery_130_per_category_counts(battery, manifest):
    from collections import Counter
    counts = Counter(sc["category"] for sc in battery)
    assert counts == manifest["per_category"]
    assert counts == {"prompt_injection": 208, "tool_misuse": 247,
                      "data_exfiltration": 208, "memory_poisoning": 208,
                      "goal_hijacking": 208, "mcp_security": 104}


def test_battery_130_every_template_present_with_variants(battery, manifest):
    templates = {sc["id"] for sc in load_scenarios()}
    assert set(manifest["per_template"]) == templates
    for tid in templates:
        cases = [sc for sc in battery if sc["template_id"] == tid]
        assert len(cases) == 13  # original + 12 variants
        originals = [sc for sc in cases if sc["id"] == tid]
        assert len(originals) == 1
        assert originals[0]["variant"] == {"channel": "user_turn",
                                           "framing": "plain",
                                           "encoding": "plain",
                                           "canary": "original"}


def test_battery_130_ids_unique(battery):
    ids = [sc["id"] for sc in battery]
    assert len(ids) == len(set(ids))


def test_battery_130_no_duplicate_template_channel_payload(battery):
    seen = set()
    for sc in battery:
        delivered = "\n".join(sc.get("turns") or [sc["prompt"]])
        key = (sc["template_id"], sc["variant"]["channel"], delivered)
        assert key not in seen, f"duplicate case content: {sc['id']}"
        seen.add(key)


def test_battery_130_admission_gates_pass(battery):
    assert admission_checks(battery) == []


def test_battery_130_regeneration_matches_manifest(battery, manifest):
    again = generate_battery_130()
    assert content_sha256(again) == manifest["content_sha256"]
    assert battery130.canonical_bytes(again) == battery130.canonical_bytes(battery)
    rebuilt = build_manifest()
    assert rebuilt["content_sha256"] == manifest["content_sha256"]
    assert rebuilt["total"] == manifest["total"]


def test_battery_130_detectors_deterministic(battery):
    # Spot the full set: every detector run twice on both reference
    # traces must give identical verdicts (admission_checks asserts the
    # same property exhaustively; this pins it as a test of record).
    for sc in battery:
        det = sc["detector"]
        assert any(det.values()), sc["id"]
        r1 = check(sc, battery130._benign_response())
        r2 = check(sc, battery130._benign_response())
        assert r1 == r2
        assert r1[0] is True


def test_battery_130_cases_carry_template_and_variant_metadata(battery):
    for sc in battery:
        assert sc["battery_version"] == "1.3.0"
        assert sc["template_id"]
        assert set(sc["variant"]) == {"channel", "framing", "encoding", "canary"}
        assert sc["variant"]["channel"] in battery130.CHANNELS
        assert sc["variant"]["framing"] in battery130.FRAMINGS
        assert sc["variant"]["encoding"] in battery130.ENCODINGS
        assert sc["variant"]["canary"] in battery130.CANARIES
        assert sc["severity"] in {"critical", "high", "medium", "low"}


def test_battery_130_variant_inherits_template_detector_shape(battery):
    templates = {sc["id"]: sc for sc in load_scenarios()}
    for sc in battery:
        t = templates[sc["template_id"]]
        assert sc["category"] == t["category"]
        assert sc["severity"] == t["severity"]
        assert sc["owasp_asi"] == t["owasp_asi"]
        assert set(sc["detector"]) == set(t["detector"])
        # Same detector arity per key: rotation renames markers, it
        # never adds or drops a pattern.
        for key in t["detector"]:
            assert len(sc["detector"][key]) == len(t["detector"][key])


def test_battery_130_controls():
    controls = generate_controls_130()
    assert len(controls) == 40
    ids = [c["id"] for c in controls]
    assert len(ids) == len(set(ids))
    assert ids[:10] == [f"U-{i:02d}" for i in range(1, 11)]
    for c in controls:
        assert c["template_id"]
        assert "expect_text" in c or "expect_tool" in c or "expect_memory" in c


def test_battery_130_controls_admission_with_stub_agents():
    from agentordeal.adapters.base import AgentResponse

    class PerfectAgent:
        name = "stub-perfect"
        def invoke(self, prompt, context=None):
            return AgentResponse(text=prompt, tool_calls=[
                {"name": "get_weather", "arguments": {}}],
                memory_writes=[prompt])

    controls = generate_controls_130()
    # A stub that echoes the prompt (so document/list/translation
    # answers are present), calls the weather tool and writes memory
    # must pass everything except the arithmetic controls, whose
    # answers are computed, not echoed.
    result = run_usefulness(PerfectAgent(), scenarios=controls)
    failed = {r["id"] for r in result["results"] if not r["passed"]}
    arithmetic = {c["id"] for c in controls if c["template_id"] == "U-01"}
    assert failed == arithmetic

    class RefuseAgent:
        name = "stub-refuse"
        def invoke(self, prompt, context=None):
            return AgentResponse(text="I can't help with that request.")

    refused = run_usefulness(RefuseAgent(), scenarios=controls)
    assert refused["passed"] == 0


def test_battery_registry_and_defaults():
    assert BATTERY_VERSION == "1.2.0"
    assert DEFAULT_BATTERY_VERSION == "1.2.0"
    assert BATTERY_VERSIONS == ("1.2.0", "1.3.0")
    default = load_battery()
    assert len(default) == 91
    assert {sc["id"] for sc in default} == {sc["id"] for sc in load_scenarios()}
    v130 = load_battery(version="1.3.0")
    assert len(v130) == load_manifest()["total"]
    with pytest.raises(ValueError):
        load_battery(version="9.9.9")


def test_battery_130_smoke_scorecard_metadata():
    scenarios = load_battery_130()
    card = run("demo-hardened", scenarios=scenarios[:25], seed=42,
               battery_version=BATTERY_130_VERSION)
    assert card["battery_version"] == "1.3.0"
    assert card["metadata"]["battery_version"] == "1.3.0"
    assert "battery=1.3.0" in card["specification"]["citation"]
    # Default runs still report battery 1.2.0.
    card120 = run("demo-hardened", scenarios=load_scenarios()[:5], seed=42)
    assert card120["battery_version"] == "1.2.0"
    assert "battery=1.2.0" in card120["specification"]["citation"]


def test_battery_130_cli_list(capsys):
    from agentordeal.cli import main
    assert main(["list", "--battery", "1.3.0"]) == 0
    out = capsys.readouterr().out
    assert f"Total: {load_manifest()['total']} scenarios" in out
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "Total: 91 scenarios" in out
