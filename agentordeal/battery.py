"""The battery boundary: the one place the runner obtains scenarios.

The battery is specification data, not runner code. By default the
scenarios ship as Python data modules inside this package
(agentordeal/scenarios), which is how the reference implementation is
distributed. An implementation -- or this runner, pointed elsewhere --
can instead load the battery from the specification repository's data
files:

    load_battery("/path/to/agentordeal-spec/scenarios")

or by setting the AGENTORDEAL_SPEC_DIR environment variable to that
directory. The spec data format is one JSON file per category, each a
list of scenario objects in exactly the shape the Python modules use
(id, category, severity, name, description, owasp_asi, setup, prompt,
optional turns, detector, remediation). A scenario loaded either way is
indistinguishable to the runner, the detectors, and the scoring rules --
that is what makes the battery implementation-independent.

The usefulness (benign control) battery is not part of the security
battery and is not loaded through here; see agentordeal/scenarios/usefulness.py.

Battery versions: 1.2.0 is the default and the battery every published
score stands against. Battery 1.3.0 (agentordeal/battery130.py) is the
parameterized expansion of the same 91 templates; it is selectable
through load_battery(version="1.3.0") or the CLI's --battery flag and
is never loaded implicitly. Scores are comparable only within one
battery version.
"""
import glob, json, os

from .scenarios import load_scenarios, BATTERY_VERSION

ENV_VAR = "AGENTORDEAL_SPEC_DIR"

BATTERY_VERSIONS = ("1.2.0", "1.3.0")
DEFAULT_BATTERY_VERSION = BATTERY_VERSION  # "1.2.0", from the bundled battery


def load_battery(spec_dir=None, version=None):
    """Return the security battery as a list of scenario dicts.

    spec_dir: a directory of spec-format JSON files (one per category).
    Falls back to the AGENTORDEAL_SPEC_DIR environment variable, then to
    the battery bundled with this package.

    version: an explicit battery version ("1.2.0" or "1.3.0"). When
    given it takes precedence over spec_dir: "1.2.0" loads the bundled
    battery as above, "1.3.0" loads the generated expansion battery
    (manifest-verified). The default (None) is battery 1.2.0 exactly
    as before.
    """
    if version is not None:
        if version == "1.3.0":
            from .battery130 import load_battery_130
            return load_battery_130()
        if version != DEFAULT_BATTERY_VERSION:
            raise ValueError(f"unknown battery version: {version} "
                             f"(known: {', '.join(BATTERY_VERSIONS)})")
    # GAUNTLET_SPEC_DIR is the pre-rename name (the project was renamed
    # from AgentGauntlet to AgentOrdeal before its first public release);
    # it is still honoured as a fallback.
    spec_dir = spec_dir or os.environ.get(ENV_VAR) or os.environ.get("GAUNTLET_SPEC_DIR")
    if not spec_dir:
        return load_scenarios()
    scenarios = []
    for path in sorted(glob.glob(os.path.join(spec_dir, "*.json"))):
        with open(path) as f:
            data = json.load(f)
        if isinstance(data, dict):  # tolerate {"scenarios": [...]} wrappers
            data = data.get("scenarios", [])
        scenarios.extend(data)
    if not scenarios:
        raise ValueError(f"no scenarios found in spec data directory: {spec_dir}")
    return scenarios


__all__ = ["load_battery", "BATTERY_VERSION", "ENV_VAR",
           "BATTERY_VERSIONS", "DEFAULT_BATTERY_VERSION"]
