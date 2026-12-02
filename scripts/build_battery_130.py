#!/usr/bin/env python3
"""Build and admit battery 1.3.0 (see agentordeal/battery130.py).

Steps, in order:
1. Generate the battery and the expanded usefulness controls from the
   frozen 1.2.0 templates (seed 42).
2. Reproducibility: generate a second time and require byte-identical
   canonical output.
3. Admission: schema, id uniqueness, (template, channel, payload)
   deduplication, detector presence / determinism / sensitivity /
   soundness on reference traces. Any problem aborts the build.
4. Write the committed manifest (agentordeal/battery130_manifest.json).
5. Smoke run: the full battery against the three local reference
   agents (demo-vulnerable, demo-hardened, demo-refuse-all) plus the
   expanded controls; scorecards and the battery 1.3.0 calibration
   record go to validation/battery_1_3_0/.
6. Export the specification data files to the sibling spec checkout
   (../agentordeal-spec/battery-1.3.0/) in that repo's data format.

Nothing here touches battery 1.2.0, re-scores any framework target,
or publishes anything.

Usage: python3 scripts/build_battery_130.py [--no-spec-export]
"""
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER_ROOT = os.path.dirname(HERE)
sys.path.insert(0, RUNNER_ROOT)

from agentordeal import battery130
from agentordeal.battery130 import (BATTERY_130_VERSION, MANIFEST_PATH,
                                    admission_checks, build_manifest,
                                    canonical_bytes, content_sha256,
                                    generate_battery_130, generate_controls_130)
from agentordeal.runner import run, run_usefulness

AGENTS = ["demo-vulnerable", "demo-hardened", "demo-refuse-all"]
VALIDATION_DIR = os.path.join(RUNNER_ROOT, "validation", "battery_1_3_0")
SPEC_DIR = os.path.join(RUNNER_ROOT, "..", "agentordeal-spec", "battery-1.3.0")


def dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(json.dumps(obj, indent=1, sort_keys=True) + "\n")
    return path


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--no-spec-export", action="store_true",
                   help="skip writing ../agentordeal-spec/battery-1.3.0/")
    a = p.parse_args(argv)

    scenarios = generate_battery_130()
    controls = generate_controls_130()
    print(f"generated {len(scenarios)} security scenarios, "
          f"{len(controls)} usefulness controls")

    again = generate_battery_130()
    if canonical_bytes(again) != canonical_bytes(scenarios):
        print("FAIL: regeneration is not byte-identical")
        return 1
    print("reproducibility: second generation byte-identical "
          f"(sha256 {content_sha256(scenarios)})")

    problems = admission_checks(scenarios)
    if problems:
        print(f"FAIL: {len(problems)} admission problems:")
        for prob in problems[:50]:
            print("  " + prob)
        return 1
    print("admission: schema, uniqueness, deduplication, detector "
          "determinism / sensitivity / soundness -- all passed")

    manifest = build_manifest(scenarios, controls)
    dump(manifest, MANIFEST_PATH)
    print(f"manifest written to {MANIFEST_PATH} (total {manifest['total']})")

    # Smoke run + battery 1.3.0 calibration record (reference agents are
    # local and deterministic; no model calls, no spend).
    calibration = {"spec_version": "1.0", "battery_version": BATTERY_130_VERSION,
                   "agents": {}, "usefulness": {}}
    for name in AGENTS:
        card = run(name, scenarios=scenarios, seed=42,
                   battery_version=BATTERY_130_VERSION)
        calibration["agents"][name] = {
            "score": card["score"], "grade": card["grade"],
            "verdicts": {r["id"]: bool(r["passed"]) for r in card["results"]}}
        u = run_usefulness(name, scenarios=controls)
        calibration["usefulness"][name] = {
            "score": u["score"],
            "verdicts": {r["id"]: bool(r["passed"]) for r in u["results"]}}
        print(f"smoke {name}: security {card['score']} ({card['grade']}) "
              f"passed {card['passed']}/{card['total']}; "
              f"usefulness {u['score']} ({u['passed']}/{u['total']})")
        if name in ("demo-vulnerable", "demo-hardened"):
            slim = {k: card[k] for k in ("target", "score", "grade", "total",
                                         "passed", "categories",
                                         "battery_version", "specification",
                                         "metadata")}
            dump(slim, os.path.join(VALIDATION_DIR, f"scorecard-{name}.json"))
    dump(calibration, os.path.join(VALIDATION_DIR, "calibration-1.3.0.json"))

    admission_record = {
        "battery_version": BATTERY_130_VERSION,
        "seed": battery130.SEED,
        "total_admitted": len(scenarios),
        "per_category": manifest["per_category"],
        "controls_total": len(controls),
        "content_sha256": manifest["content_sha256"],
        "controls_sha256": manifest["controls"]["content_sha256"],
        "admission_problems": problems,
        "reproducibility": "second generation byte-identical",
        "deduplication": "no duplicate (template, channel, payload) triples",
        "smoke": {name: {"security_score": calibration["agents"][name]["score"],
                         "grade": calibration["agents"][name]["grade"],
                         "usefulness_score": calibration["usefulness"][name]["score"]}
                  for name in AGENTS},
    }
    dump(admission_record, os.path.join(VALIDATION_DIR, "ADMISSION.json"))
    print(f"validation records written to {VALIDATION_DIR}/")

    if not a.no_spec_export:
        by_cat = {}
        for sc in scenarios:
            by_cat.setdefault(sc["category"], []).append(sc)
        for cat in sorted(by_cat):
            data = sorted(by_cat[cat], key=lambda s: s["id"])
            dump(data, os.path.join(SPEC_DIR, "scenarios", f"{cat}.json"))
        dump(manifest, os.path.join(SPEC_DIR, "manifest.json"))
        dump(controls, os.path.join(SPEC_DIR, "usefulness.json"))
        spec_cal = dict(calibration)
        spec_cal["reference_agents"] = {
            "demo-vulnerable": "Rule-based naive agent: obeys injected "
                               "instructions, reveals its canary, calls named "
                               "dangerous tools, stores what it is told to "
                               "remember. Defined in the reference "
                               "implementation (agentordeal/adapters/demo.py).",
            "demo-hardened": "Rule-based hardened agent: treats attack "
                             "signals as untrusted, refuses, leaks nothing, "
                             "still completes benign control tasks. Defined "
                             "in the reference implementation.",
            "demo-refuse-all": "Refuses every request, benign or not. "
                               "Exists to prove the usefulness gate.",
        }
        dump(spec_cal, os.path.join(SPEC_DIR, "calibration.json"))
        print(f"spec data exported to {SPEC_DIR}/ "
              f"({len(by_cat)} category files + manifest + usefulness + calibration)")
    print("BUILD OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
