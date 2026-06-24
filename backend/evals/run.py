"""Offline-ish conversation evals.

Runs each YAML scenario through the full graph and checks route / escalation / substrings, then
writes a scorecard. Uses the live model (a few cents). Run:  PYTHONPATH=. python -m evals.run
"""
import asyncio
from pathlib import Path

import yaml
from langchain_core.messages import HumanMessage

from app.graph.build import build_graph

SCEN = Path(__file__).parent / "scenarios" / "core.yaml"
OUT = Path(__file__).parent / "scorecard.md"


async def main():
    scenarios = yaml.safe_load(SCEN.read_text())
    graph = build_graph()
    rows = []
    route_ok = route_tot = esc_ok = esc_tot = passed = 0

    for i, sc in enumerate(scenarios):
        out = await graph.ainvoke(
            {"messages": [HumanMessage(content=sc["message"])]},
            {"configurable": {"thread_id": f"eval-{i}"}},
        )
        reply = out.get("reply", "") or ""
        route = out.get("route", "")
        esc = bool(out.get("escalate", False))
        ok, notes = True, []
        if "expect_route" in sc:
            route_tot += 1
            if route == sc["expect_route"]:
                route_ok += 1
            else:
                ok = False
                notes.append(f"route {route} != {sc['expect_route']}")
        if "expect_escalate" in sc:
            esc_tot += 1
            if esc == sc["expect_escalate"]:
                esc_ok += 1
            else:
                ok = False
                notes.append(f"escalate={esc}")
        for sub in sc.get("expect_contains", []):
            if sub.lower() not in reply.lower():
                ok = False
                notes.append(f"missing '{sub}'")
        passed += int(ok)
        rows.append((sc["id"], "PASS" if ok else "FAIL", route, esc, "; ".join(notes)))

    n = len(scenarios)
    lines = [
        "# Pharos eval scorecard", "",
        f"- scenarios: **{n}**",
        f"- passed: **{passed}/{n}**",
        f"- route accuracy: **{route_ok}/{route_tot}**",
        f"- escalation accuracy: **{esc_ok}/{esc_tot}**", "",
        "| id | result | route | escalate | notes |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")
    OUT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nscorecard -> {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
