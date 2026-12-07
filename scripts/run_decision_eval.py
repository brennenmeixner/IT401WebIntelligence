"""A6 evaluation on real data (needs the SSH tunnel; never part of pytest).

1. With --summarize: makes one fresh A5 summary per break (the same flow as the
   break page button, prompt v4). Costs about $0.02-0.03 per break.
2. Builds the recommendation for each criteria set and stores it as a Decision
   with session_id "eval", so every run can be opened at /decide/<id>.
Brennen judges the results (see docs/decision_eval.md); this script only runs them.

    python scripts/run_decision_eval.py [--summarize]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from services.ai_service import generate_search_summary  # noqa: E402
from services.breaks_service import load_breaks  # noqa: E402
from services.decision_support import build_decision, log_decision  # noqa: E402

CRITERIA = [
    {"size": "medium", "ignore_wind": False},
    {"size": "small", "ignore_wind": False},
    {"size": "big", "ignore_wind": False},
    {"size": "medium", "ignore_wind": True},
]


def main():
    app = create_app()
    with app.app_context():
        breaks = load_breaks(app.config["DATA_DIR"])
        if "--summarize" in sys.argv:
            for b in breaks:
                r = generate_search_summary({"break_id": b["id"], "sort": "newest"}, breaks,
                                            app.config.get("ANTHROPIC_API_KEY"), app.config["ANTHROPIC_MODEL"], "eval")
                g = r.generation
                print(f"summary {b['name']:14} {g.status if g else '-':8} #{g.id if g else '-'} "
                      f"{(g.output_json or {}).get('forecast_check', '-'):16} {g.latency_ms if g else '-'} ms  {r.message}")
        for criteria in CRITERIA:
            result = build_decision(breaks, criteria)
            row = log_decision(result, "eval")
            p = result["primary"]
            print(f"\ndecision #{row.id if row else '-'} {criteria}: state {result['state']}")
            for o in result["options"]:
                print(f"  {o.get('rank') or '-'} {o['name']:14} {o['verdict'] or '-':5} score {o['score']}  {o['confidence']:7} "
                      f"{'; '.join(o['confidence_reasons'])}")
            if p:
                print("  why:", p["explanation"])
            for a in result["alternatives"]:
                print(f"  {a['role']}: {a['break_id']}  better: {a['pros']}  worse: {a['cons']}")


if __name__ == "__main__":
    main()
