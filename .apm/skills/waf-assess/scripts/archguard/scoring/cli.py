"""Assess an HTML architecture document against the Well-Architected Framework."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from neo4j.exceptions import Neo4jError, ServiceUnavailable

from ..tools import assessment_tools


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_path", type=Path, help="Path to the HTML architecture document.")
    parser.add_argument(
        "--profile",
        help="Scoring profile ID (see --list-profiles); defaults to ARCHGUARD_SCORING_PROFILE.",
    )
    parser.add_argument(
        "--groups",
        help="Comma-separated group IDs to assess, e.g. sec-5,sec-6 (default: all required pillars).",
    )
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON.")
    parser.add_argument("--out", type=Path, help="Directory to write the JSON report to, e.g. data/reports.")
    parser.add_argument("--list-profiles", action="store_true", help="List scoring profiles and exit.")
    # Allow `--list-profiles` without a document path.
    if argv is None:
        argv = sys.argv[1:]
    if "--list-profiles" in argv:
        for profile in assessment_tools.list_scoring_profiles():
            marker = " (default)" if profile["is_default"] else ""
            print(f"{profile['profile_id']}{marker}: {profile['description']}")
        return 0
    arguments = parser.parse_args(argv)

    groups = [item.strip() for item in arguments.groups.split(",") if item.strip()] if arguments.groups else None
    try:
        # The CLI is run locally, so it may read files outside the document root;
        # the content is passed to the same tool the agent uses.
        html = arguments.html_path.read_text(encoding="utf-8")
        document = assessment_tools.ingest_document(html=html, source=arguments.html_path.name)
        report = assessment_tools.score_document(
            document["document_id"], groups=groups, profile_id=arguments.profile, include_details=True
        )
    except (OSError, ValueError, RuntimeError, ServiceUnavailable, Neo4jError) as error:
        print(f"Assessment failed: {error}", file=sys.stderr)
        return 1

    if arguments.out:
        arguments.out.mkdir(parents=True, exist_ok=True)
        report_path = arguments.out / f"{arguments.html_path.stem}.{report['profile_id']}.json"
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Report written to {report_path}", file=sys.stderr)

    print(json.dumps(report, indent=2) if arguments.json else format_report(report))
    return 0


def format_report(report: Dict[str, Any]) -> str:
    """Render a report as a readable text summary."""
    lines = [
        f"{report['title']}",
        f"Profile: {report['profile_id']} (evaluator: {report['evaluator']}, "
        f"model: {report['model'] or 'n/a'}, graph: {report['graph_version']})",
        "",
        f"Overall alignment score: {report['overall_score']} / 100",
        "",
        f"{'Group':<40} {'Score':>6}  {'Evidenced':>9}  Level",
        f"{'-' * 40} {'-' * 6}  {'-' * 9}  {'-' * 20}",
    ]
    evidenced: Dict[str, int] = {}
    for result in report.get("criterion_results", []):
        if result["level"] > 0 and result["evidence"]:
            evidenced[result["group_id"]] = evidenced.get(result["group_id"], 0) + 1
    for group in report["group_scores"]:
        marker = "" if group["included_in_overall"] else " *"
        coverage = f"{evidenced.get(group['group_id'], 0)}/{group['criteria_count']}"
        lines.append(
            f"{group['name'][:40]:<40} {group['score']:>6}  {coverage:>9}  {group['level_label']}{marker}"
        )
    if any(not group["included_in_overall"] for group in report["group_scores"]):
        lines.append("* not included in the overall score")

    if report["recommendations"]:
        lines += ["", "Top recommendations:"]
        for index, item in enumerate(report["recommendations"], start=1):
            reference = "" if item["criterion_id"] == item["group_id"] else f" [{item['criterion_id']}]"
            lines.append(f"{index:>2}. [{item['priority']}] ({item['group_id']}){reference} {item['title']}")
            lines.append(f"    {item['detail']}")
    if report.get("improvement_plan"):
        lines += ["", "Improvement plan:", report["improvement_plan"]]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["format_report", "main"]
