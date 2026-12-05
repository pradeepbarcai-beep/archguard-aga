#!/usr/bin/env python3
"""Skill helper script: Run ArchGuard WAF assessment headlessly.

Usage:
    python .apm/skills/waf-assess/scripts/run_assessment.py --path data/input-documents/samples/gcp-retail-platform-waf-aligned.html --profile waf-checklist-v1
"""

import argparse
import json
import os
import sys
from pathlib import Path

# The archguard engine sits next to this script.
_ENGINE_DIR = Path(__file__).resolve().parent
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

# Settings come from the environment or the .env file in the current directory.
os.environ.setdefault("ARCHGUARD_SKIP_DOCKER_CHECK", "1")

from archguard.tools import assessment_tools


def format_markdown(report: dict) -> str:
    lines = [
        f"# Architecture Assessment Report: {report.get('title', 'Document')}",
        "",
        f"**Profile:** `{report.get('profile_id')}` | **Evaluator:** `{report.get('evaluator')}` "
        f"| **Model:** `{report.get('model') or 'none'}`",
        f"**Overall Score:** **{report.get('overall_score')}/100**",
        "",
        "## Pillar Scores",
        "",
        "| Pillar | Score | Level | Evidenced Items |",
        "|---|---|---|---|",
    ]
    for g in report.get("group_scores", []):
        sub = g.get("subgroups", [])
        evidenced_str = f"{sum(s.get('evidenced', 0) for s in sub)}/{sum(s.get('total', 0) for s in sub)}" if sub else "-"
        lines.append(f"| {g.get('name')} (`{g.get('group_id')}`) | {g.get('score')} | {g.get('level_label')} | {evidenced_str} |")

    lines.append("")
    lines.append("## Top Recommendations")
    lines.append("")
    recommendations = report.get("recommendations", [])[:5]
    if not recommendations:
        lines.append("No recommendations.")
    for i, rec in enumerate(recommendations, start=1):
        lines.append(f"{i}. **{rec.get('title', 'Recommendation')}** "
                     f"(pillar `{rec.get('group_id')}`, ref `{rec.get('criterion_id')}`, priority {rec.get('priority')})")
        if rec.get("detail"):
            lines.append(f"   {rec.get('detail')}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Run ArchGuard assessment for APM skill")
    parser.add_argument("--path", required=True, help="Path to the HTML document, relative to ARCHGUARD_DOCUMENT_ROOT (default: the current directory)")
    parser.add_argument("--profile", default="waf-checklist-v1", help="Scoring profile ID")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown", help="Output format")
    args = parser.parse_args()

    try:
        ingest_res = assessment_tools.ingest_document(path=args.path)
        report = assessment_tools.score_document(document_id=ingest_res["document_id"], profile_id=args.profile)
    except (ValueError, RuntimeError) as error:
        print(f"Assessment failed: {error}", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
