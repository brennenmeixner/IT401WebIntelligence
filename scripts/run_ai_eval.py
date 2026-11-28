"""Run the A5 evaluation queries through the real AI summary pipeline.

Uses the real database and the real Claude API (costs a few cents), so it
is never part of pytest. Each run is stored as an AiGeneration row like a
click in the app; judge the outputs on /insights/<id>.

    python scripts/run_ai_eval.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from services.ai_service import generate_search_summary  # noqa: E402
from services.breaks_service import load_breaks  # noqa: E402

QUERIES = os.path.join(os.path.dirname(__file__), "..", "docs", "ai_eval_queries.json")


def main():
    app = create_app()
    with app.app_context():
        breaks = load_breaks(app.config["DATA_DIR"])
        with open(QUERIES) as f:
            queries = json.load(f)
        for q in queries:
            result = generate_search_summary(
                q["args"], breaks, app.config.get("ANTHROPIC_API_KEY"), app.config["ANTHROPIC_MODEL"], session_id="eval",
            )
            g = result.generation
            print(f"{q['name']:26} {g.status if g else 'not run':9} id={g.id if g else '-'} "
                  f"records={len(g.input_reading_ids) if g else 0} ms={g.latency_ms if g else '-'} | {result.message}")


if __name__ == "__main__":
    main()
