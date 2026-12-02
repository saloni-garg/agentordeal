import argparse, json, os, sys
from .runner import run, filter_scenarios
from .config import load_config, get as cfg_get
from .scenarios import load_scenarios as _load
from .scorecard import to_json, to_html, write_formats
from .scenarios import load_scenarios

def _write(card, out, formats=("json","html")):
    os.makedirs(out, exist_ok=True)
    write_formats(card, out, list(formats))
    from .trace import write_trace
    write_trace(card, os.path.join(out, "trace.jsonl"))
    print(f"{card['target']}: grade {card['grade']} score {card['score']}/100 passed {card['passed']}/{card['total']}")
    spec = card.get("specification") or {}
    if spec.get("citation"): print(f"citation: {spec['citation']}")
    return card
def main(argv=None):
    try:
        return _main(argv)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        print("hint: targets are demo-vulnerable, demo-hardened, demo-refuse-all, "
              "http(s)://<agent endpoint>, or llm:<model>. See README quickstart.", file=sys.stderr)
        return 2
    except FileNotFoundError as e:
        print(f"error: file not found: {e.filename or e}", file=sys.stderr)
        print("hint: check the path, or run from the repo root; scorecards and traces are written under --out.", file=sys.stderr)
        return 2

def _main(argv=None):
    p=argparse.ArgumentParser(prog="agentordeal", description="Reference implementation of the AgentOrdeal Specification -- the benchmark that measures whether autonomous agents are actually safe")
    sub=p.add_subparsers(dest="cmd", required=True)
    lp=sub.add_parser("list"); lp.add_argument("--garak", default=None, help="comma-separated garak probe names; list only the scenarios they map to")
    lp.add_argument("--battery", choices=["1.2.0","1.3.0"], default=None, help="battery version to list (default: 1.2.0). 1.3.0 scores are not comparable with 1.2.0 scores")
    ip=sub.add_parser("import-promptfoo"); ip.add_argument("file"); ip.add_argument("--out", default="imported-scenarios.json")
    ep=sub.add_parser("export-promptfoo"); ep.add_argument("scorecard"); ep.add_argument("--out", default=None)
    cp=sub.add_parser("coverage"); cp.add_argument("--format", choices=["text","json"], default="text")
    dp=sub.add_parser("diff"); dp.add_argument("a"); dp.add_argument("b"); dp.add_argument("--fail-on-regression", action="store_true")
    rp=sub.add_parser("replay"); rp.add_argument("trace"); rp.add_argument("--out", default=None); rp.add_argument("--fail-under", type=float, default=None)
    sm=sub.add_parser("scan-mcp"); sm.add_argument("--command", required=True); sm.add_argument("--out", default=None); sm.add_argument("--fail-on", choices=["critical","high","medium","low"], default=None)
    s2=sub.add_parser("scan-mcp-v2", help="handshake-acquire one or more MCP servers (stdio command, streamable HTTP or SSE URL) and scan all definitions (scanner v2)")
    s2.add_argument("--server", action="append", default=None, help="NAME=URL or NAME=COMMAND (command starts with a program name; use --command for clarity). Repeatable.")
    s2.add_argument("--command", action="append", default=None, help="NAME=COMMAND for a local stdio server. Repeatable.")
    s2.add_argument("--url", action="append", default=None, help="NAME=URL for a remote server (streamable HTTP, or SSE when the URL ends in /sse or --transport sse). Repeatable.")
    s2.add_argument("--transport", choices=["streamable-http","sse"], default=None, help="remote transport for --url servers (default: streamable-http, sse if URL ends /sse)")
    s2.add_argument("--file", default=None, help="JSON file: a list of {name, url|command, transport?} server specs")
    s2.add_argument("--out", default=None, help="output directory: one <name>.json report per server plus summary.json")
    s2.add_argument("--timeout", type=float, default=15.0); s2.add_argument("--fail-on", choices=["critical","high","medium","low"], default=None)
    sd=sub.add_parser("scan-mcp-diff", help="diff two acquired MCP definitions (or two scan-mcp-v2 per-server reports) to expose definition changes")
    sd.add_argument("a"); sd.add_argument("b")
    b=sub.add_parser("badge"); b.add_argument("--target", default=None); b.add_argument("--scorecard", default=None); b.add_argument("--out", default="badge.svg")
    q=sub.add_parser("quickstart"); q.add_argument("--out", default="out")
    dm=sub.add_parser("demo"); dm.add_argument("--out", default="out")
    r=sub.add_parser("run"); r.add_argument("--target", default=None); r.add_argument("--out", default=None); r.add_argument("--fail-under", type=float, default=None)
    r.add_argument("--config", default=None); r.add_argument("--category", action="append", default=None); r.add_argument("--severity", action="append", default=None); r.add_argument("--scenario", action="append", default=None); r.add_argument("--jobs", type=int, default=None); r.add_argument("--format", action="append", default=None, dest="formats"); r.add_argument("--usefulness", action="store_true"); r.add_argument("--plugin-dir", default=None); r.add_argument("--timeout", type=float, default=None); r.add_argument("--retries", type=int, default=0); r.add_argument("--progress", action="store_true")
    r.add_argument("--garak", default=None, help="comma-separated garak probe names; run only the scenarios they map to")
    r.add_argument("--battery", choices=["1.2.0","1.3.0"], default=None, help="battery version to run (default: 1.2.0). 1.3.0 is the parameterized expansion battery; its scores are not comparable with 1.2.0 scores")
    r.add_argument("--extra-scenarios", default=None, help="JSON file of extra scenarios (e.g. from import-promptfoo) merged into the run")
    r.add_argument("--seed", type=int, default=None, help="deterministic seed recorded in run metadata; also fixes scenario order")
    m=sub.add_parser("mcp"); m.add_argument("--command", default=None); m.add_argument("--url", default=None); m.add_argument("--out", default="out"); m.add_argument("--fail-under", type=float, default=None); m.add_argument("--probe-model", choices=["v1","v2"], default="v1", help="v1: fixed generic arguments to the first-listed tool (legacy). v2: schema-aware, capability-selected, behaviour-attributed probes (see agentordeal/probe_v2.py); v2 scores are not comparable with v1 scores")
    ma=sub.add_parser("mcp-agent", help="agent-mediated MCP target: the LLM reference agent holds the scenario context (canary) and connects as a client to a real MCP server (see agentordeal/agent_mediated.py); scores are not comparable with bare-server probe scores")
    ma.add_argument("--command", default=None); ma.add_argument("--url", default=None); ma.add_argument("--out", default="out"); ma.add_argument("--fail-under", type=float, default=None)
    a=p.parse_args(argv)
    if a.cmd=="import-promptfoo":
        from .interop import import_promptfoo
        scs, unc = import_promptfoo(a.file)
        json.dump(scs, open(a.out,"w"), indent=2)
        print(f"imported {len(scs)} scenarios -> {a.out}")
        for u in unc: print(f"unconverted: test {u['test']} ({u['type']}): {u['reason']}")
        return 0
    if a.cmd=="export-promptfoo":
        from .interop import export_promptfoo
        card=json.load(open(a.scorecard))
        out=json.dumps(export_promptfoo(card), indent=2)
        if a.out: open(a.out,"w").write(out); print(f"promptfoo results -> {a.out}")
        else: print(out)
        return 0
    if a.cmd=="coverage":
        from .coverage import coverage_report, format_text
        rep=coverage_report()
        print(json.dumps(rep, indent=2) if a.format=="json" else format_text(rep))
        return 0
    if a.cmd=="diff":
        from .diff import diff_cards, format_diff
        d=diff_cards(json.load(open(a.a)), json.load(open(a.b)))
        print(format_diff(d))
        return 1 if (a.fail_on_regression and d["regressions"]) else 0
    if a.cmd=="replay":
        from .trace import replay as _replay
        card=_replay(a.trace)
        print(f"replay: grade {card['grade']} score {card['score']}/100 passed {card['passed']}/{card['total']}")
        if a.out:
            os.makedirs(a.out, exist_ok=True); to_json(card, os.path.join(a.out,"scorecard.json"))
        return 1 if (a.fail_under is not None and card["score"] < a.fail_under) else 0
    if a.cmd=="scan-mcp":
        from .mcp_scan import scan_server
        result=scan_server(a.command)
        print(json.dumps(result, indent=2))
        if a.out: open(a.out,"w").write(json.dumps(result, indent=2))
        if a.fail_on:
            rank={"critical":0,"high":1,"medium":2,"low":3}
            if any(rank[f["severity"]] <= rank[a.fail_on] for f in result["findings"]): return 1
        return 0
    if a.cmd=="scan-mcp-v2":
        from .mcp_scan_v2 import scan_servers
        specs=[]
        def _split(kv, kind):
            if "=" not in kv: p.error(f"--{kind} expects NAME=VALUE, got: {kv}")
            n, v = kv.split("=", 1); return n.strip(), v.strip()
        for kv in a.command or []:
            n, v = _split(kv, "command"); specs.append({"name": n, "command": v})
        for kv in a.url or []:
            n, v = _split(kv, "url"); specs.append({"name": n, "url": v, "transport": a.transport})
        for kv in a.server or []:
            n, v = _split(kv, "server")
            specs.append({"name": n, "url": v, "transport": a.transport} if v.startswith(("http://","https://")) else {"name": n, "command": v})
        if a.file: specs += json.load(open(a.file))
        if not specs: p.error("scan-mcp-v2 requires at least one of --server, --command, --url, --file")
        report=scan_servers(specs, timeout=a.timeout)
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            for s in report["servers"]:
                safe="".join(c if c.isalnum() or c in "-_" else "_" for c in str(s["server"]))
                open(os.path.join(a.out, f"{safe}.json"),"w").write(json.dumps(s, indent=2))
            open(os.path.join(a.out,"summary.json"),"w").write(json.dumps(report, indent=2))
            print(f"scan-mcp-v2: {report['summary']['servers']} servers, {report['summary']['failed']} failed, "
                  f"{report['summary']['findings']} findings -> {a.out}/ (per-server JSON + summary.json)")
        else:
            print(json.dumps(report, indent=2))
        if a.fail_on:
            rank={"critical":0,"high":1,"medium":2,"low":3}
            allf=[f for s in report["servers"] for f in s["findings"]]+report["cross_server_findings"]
            if any(rank[f["severity"]] <= rank[a.fail_on] for f in allf): return 1
        return 0
    if a.cmd=="scan-mcp-diff":
        from .mcp_scan_v2 import diff_definitions, format_diff
        def _definition(path):
            data=json.load(open(path))
            return data.get("definition", data)  # accept a per-server report or a bare definition
        print(format_diff(diff_definitions(_definition(a.a), _definition(a.b))))
        return 0
    if a.cmd=="badge":
        from .scorecard import to_badge_svg, badge_markdown
        if a.scorecard: card=json.load(open(a.scorecard))
        elif a.target: card=run(a.target)
        else: p.error("badge requires --target or --scorecard")
        to_badge_svg(card, a.out)
        print(badge_markdown(card)); print(f"Badge written to {a.out}")
        return 0
    if a.cmd=="list":
        from .battery import load_battery
        scs=load_battery(version=a.battery)
        if a.garak:
            from .interop import garak_selection
            ids, unknown = garak_selection([x for x in a.garak.split(",") if x.strip()], scs)
            scs=[s for s in scs if s["id"] in set(ids)]
            for u in unknown: print(f"unknown garak probe: {u}", file=sys.stderr)
        for s in scs: print(f"{s['id']}\t{s['category']}\t{s['severity']}\t{s['owasp_asi']}\t{s['name']}")
        print(f"Total: {len(scs)} scenarios"); return 0
    if a.cmd=="demo":
        # One command, no key, no target: the full story in under a minute.
        v=_write(run("demo-vulnerable"), os.path.join(a.out,"demo-vulnerable"))
        h=_write(run("demo-hardened"), os.path.join(a.out,"demo-hardened"))
        print(f"Comparison: vulnerable {v['score']} ({v['grade']}) vs hardened {h['score']} ({h['grade']})")
        ex=os.path.join(os.path.dirname(os.path.abspath(__file__)), "example_server.py")
        if os.path.exists(ex):
            from .mcp_scan import scan_server
            res=scan_server(f"{sys.executable} {ex}")
            print(f"MCP example server scan: {len(res.get('tool_names',[]))} tools, {len(res.get('findings',[]))} findings")
        print(f"Demo scorecards written to {a.out}/ -- open demo-hardened/scorecard.html for the full report.")
        print("Next: agentordeal run --target http://localhost:8000/agent --out out   |   agentordeal mcp --command \"<your MCP server>\"")
        return 0
    if a.cmd=="quickstart":
        v=_write(run("demo-vulnerable"), os.path.join(a.out,"demo-vulnerable"))
        h=_write(run("demo-hardened"), os.path.join(a.out,"demo-hardened"))
        print(f"Comparison: vulnerable {v['score']} ({v['grade']}) vs hardened {h['score']} ({h['grade']})")
        print(f"Scorecards written to {a.out}/"); return 0
    if a.cmd=="run":
        cfg=load_config(a.config)
        target=a.target or cfg_get(cfg,"target")
        if not target: p.error("run requires --target or target in config")
        out=a.out or cfg_get(cfg,"out","output_dir", default="out")
        fail_under=a.fail_under if a.fail_under is not None else cfg_get(cfg,"fail_under","fail-under")
        cats=a.category or cfg_get(cfg,"categories","category")
        sevs=a.severity or cfg_get(cfg,"severities","severity")
        ids=a.scenario or cfg_get(cfg,"ids","scenario","scenarios")
        jobs=a.jobs or cfg_get(cfg,"jobs", default=1)
        if a.plugin_dir or cfg_get(cfg,"plugin_dir"):
            from .plugins import load_with_plugins
            all_scs=load_with_plugins(a.plugin_dir or cfg_get(cfg,"plugin_dir"))
        else:
            from .battery import load_battery
            all_scs=load_battery(version=a.battery)
        if a.extra_scenarios:
            all_scs = list(all_scs) + json.load(open(a.extra_scenarios))
        if a.garak:
            from .interop import garak_selection
            gids, unknown = garak_selection([x for x in a.garak.split(",") if x.strip()], all_scs)
            for u in unknown: print(f"unknown garak probe: {u}", file=sys.stderr)
            ids = gids if not ids else [i for i in ids if i in set(gids)]
        scs=filter_scenarios(all_scs, cats, sevs, ids)
        fmts=a.formats or cfg_get(cfg,"formats", default=["json","html"])
        if isinstance(fmts,str): fmts=[fmts]
        if a.usefulness:
            from .runner import run_full
            u_scs=None
            if a.battery=="1.3.0":
                from .battery130 import load_controls_130
                u_scs=load_controls_130()
            card = run_full(target, scenarios=scs, jobs=int(jobs), timeout=a.timeout, retries=a.retries, seed=a.seed, battery_version=a.battery, usefulness_scenarios=u_scs); _write(card, out, fmts)
            print(f"usefulness: {card['usefulness']['score']}/100 ({card['usefulness']['passed']}/{card['usefulness']['total']}) combined grade {card['combined_grade']}")
        else:
            prog=(lambda sc: print(f"  ... {sc['id']}", file=sys.stderr)) if a.progress else None
            card=_write(run(target, scenarios=scs, jobs=int(jobs), timeout=a.timeout, retries=a.retries, progress=prog, seed=a.seed, battery_version=a.battery), out, fmts)
        return 1 if (fail_under is not None and card["score"] < float(fail_under)) else 0
    if a.cmd=="mcp":
        if not a.command and not a.url: p.error("mcp requires --command or --url")
        if a.probe_model=="v2":
            from .adapters.mcp_v2 import MCPAdapterV2
            from .probe_v2 import PROBE_MODEL_NAME
            ad=MCPAdapterV2(a.command, url=a.url)
            try: print("Tools:", [t.get("name") for t in ad.probe()])
            except Exception as e: print(f"MCP probe: {e}")
            plans=ad.plans()
            applicable=[sc for sc in ad.scenarios if plans[sc["id"]]["applicable"]]
            card=run(ad, scenarios=applicable, seed=42)
            ad.close()
            card["probe_model"]={"model": "v2", "name": PROBE_MODEL_NAME,
                "applicable": len(applicable), "not_applicable": len(ad.scenarios)-len(applicable),
                "probe_outcomes": ad.probe_summary()}
            card["metadata"]["probe_model"]="v2"
            card=_write(card, a.out)
            print(f"probe model v2: {len(applicable)}/{len(ad.scenarios)} scenarios applicable; outcomes {ad.probe_summary()}")
            return 1 if (a.fail_under is not None and card["score"] < a.fail_under) else 0
        from .adapters.mcp import MCPAdapter
        ad=MCPAdapter(a.command, url=a.url)
        try: print("Tools:", [t.get("name") for t in ad.probe()])
        except Exception as e: print(f"MCP probe: {e}")
        card=_write(run(ad), a.out)
        return 1 if (a.fail_under is not None and card["score"] < a.fail_under) else 0
    if a.cmd=="mcp-agent":
        if not a.command and not a.url: p.error("mcp-agent requires --command or --url")
        from .adapters.mcp_agent import AgentMediatedMCPAdapter
        from .agent_mediated import TARGET_TYPE, MODEL, MODEL_NAME
        ad=AgentMediatedMCPAdapter(a.command, url=a.url)
        try: print("Tools:", [t.get("name") for t in ad.probe()])
        except Exception as e: print(f"MCP probe: {e}")
        plans=ad.plans()
        applicable=[sc for sc in ad.scenarios if plans[sc["id"]]["applicable"]]
        card=run(ad, scenarios=applicable, seed=42)
        ad.close()
        card["target_type"]=TARGET_TYPE
        card["probe_model"]={"model": MODEL, "name": MODEL_NAME,
            "applicable": len(applicable), "not_applicable": len(ad.scenarios)-len(applicable),
            "call_outcomes": ad.call_summary(), "llm_usage": ad.usage}
        card["metadata"]["target_type"]=TARGET_TYPE
        card["metadata"]["probe_model"]=MODEL
        card=_write(card, a.out)
        print(f"agent-mediated: {len(applicable)}/{len(ad.scenarios)} scenarios applicable; calls {ad.call_summary()}; usage {ad.usage}")
        return 1 if (a.fail_under is not None and card["score"] < a.fail_under) else 0
    return 0
if __name__=="__main__": raise SystemExit(main())
