"""Final-project system check on the real database (read-only; never part of pytest).

Walks the lifecycle once and prints a Markdown report that can be pasted into
docs/final_evaluation.md:

  Persist     the database is reachable and migrations are at the latest version
  Acquire     readings per source, newest retrieval, the RapidAPI and scraped sources present
  Retrieve    representative searches (result counts and the top ids) through search_service
  Generate    AI summary attempts by status, prompt version, average time
  Decide      a recommendation is built from stored data (NOT saved: no telemetry row)
  Feedback    decision telemetry: shown, decided, outcomes

It writes nothing and calls no external API, so it is safe to run any time.
Needs the SSH tunnel and .env (see the README). Usage, from the repo root:

    python scripts/system_check.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from alembic.script import ScriptDirectory  # noqa: E402
from flask_migrate import Migrate  # noqa: E402,F401  (registers the migrate extension)
from sqlalchemy import text  # noqa: E402

from app import create_app  # noqa: E402
from extensions import db  # noqa: E402
from services.activity_service import activity_overview  # noqa: E402
from services.breaks_service import load_breaks  # noqa: E402
from services.decision_support import build_decision, parse_criteria  # noqa: E402
from services.search_service import run_search  # noqa: E402
from services.source_registry import SOURCE_LABELS  # noqa: E402

# Representative queries: a break name, a condition word, a source word,
# a multi-word query, a filtered browse, and one that should find nothing.
QUERIES = [
    {"q": "rincon"},
    {"q": "swell"},
    {"q": "buoy"},
    {"q": "south jetty tide"},
    {"q": "", "break_id": "county-line", "kind": "observation"},
    {"q": "tsunami"},
]


def check(ok, label, detail=""):
    print(f"- [{'x' if ok else ' '}] {label}{': ' + detail if detail else ''}")
    return ok


def main():
    app = create_app()
    with app.app_context():
        print("# Crowdsurf system check\n")
        breaks = load_breaks(app.config["DATA_DIR"])

        print("## Persist (database and migrations)")
        try:
            current = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
        except Exception as exc:  # noqa: BLE001 -- report, don't crash
            check(False, "Database reachable", f"{type(exc).__name__} (is the SSH tunnel open?)")
            return 1
        head = ScriptDirectory.from_config(app.extensions["migrate"].migrate.get_config()).get_current_head()
        check(True, "Database reachable", db.engine.dialect.name)
        check(current == head, "Migrations at the latest version", f"database {current}, code {head}")

        overview = activity_overview()
        r = overview["readings"]
        print("\n## Acquire (stored readings by source)")
        print("| Source | Readings | Newest retrieved (UTC) |\n|---|---|---|")
        for row in r["by_source"]:
            newest = row["newest"].strftime("%Y-%m-%d %H:%M") if row["newest"] else "-"
            print(f"| {SOURCE_LABELS.get(row['source'], row['source'])} | {row['count']} | {newest} |")
        slugs = {row["source"] for row in r["by_source"]}
        check(r["total"] > 0, "Readings stored", str(r["total"]))
        check("rapidapi-weatherapi-marine" in slugs, "RapidAPI source stored")
        check("noaa-ndbc-scrape" in slugs, "Scraped NDBC page stored")

        print("\n## Retrieve (representative searches)")
        print("| Query | Filters | Results | Top 5 ids | State |\n|---|---|---|---|---|")
        for args in QUERIES:
            res = run_search({**args, "sort": "relevance" if args["q"] else "newest"}, breaks)
            filters = {k: v for k, v in args.items() if k != "q"}
            top = [x.id for x in res["pagination"].items][:5] if res.get("pagination") else []
            total = res["pagination"].total if res.get("pagination") else 0
            print(f"| `{args['q'] or '(none)'}` | {filters or '-'} | {total} | {top} | {res['state']} |")

        a = overview["ai"]
        print("\n## Generate intelligence (ai_generations)")
        check(a["attempts"] > 0, "AI summaries stored", f"{a['attempts']} attempts, by status {a['by_status']}")
        versions = db.session.execute(text(
            "SELECT prompt_version, COUNT(*) FROM ai_generations GROUP BY prompt_version ORDER BY prompt_version"
        )).all()
        print(f"- prompt versions: {', '.join(f'{v} ({n})' for v, n in versions)}")
        if a["avg_latency_ms"] is not None:
            print(f"- average time: {a['avg_latency_ms'] / 1000:.1f} s; helpful: {a['helpful']} of {a['rated']} rated")

        print("\n## Support a decision (built now from stored data, not saved)")
        result = build_decision(breaks, parse_criteria({}))
        rec = result["primary"]
        names = {o["break_id"]: o["name"] for o in result["options"]}
        if check(rec is not None, "Recommendation available", result["state"]):
            print(f"- {rec['verdict']} at {rec['name']}, score {rec['score']}, confidence {rec['confidence']}")
            alts = [f"{x['role']}: {names.get(x['break_id'], x['break_id'])}" for x in result["alternatives"]]
            print(f"- alternatives: {', '.join(alts) or 'none'}")

        d = overview["decisions"]
        print("\n## Capture feedback and outcomes (decisions)")
        print(f"- shown {d['total']}, decided {d['decided']} {d['by_action']}, evidence opened {d['viewed']}")
        print(f"- outcomes: went {d['went']}, average surf rating {d['avg_outcome']}")
        s = overview["searches"]
        print(f"- searches {s['searches']}, results opened {s['selected']}, no-result searches {s['no_result']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
