#!/usr/bin/env python3
"""Skill helper script: Verify evidence citations in an architecture document.

Usage:
    python .apm/skills/waf-assess/scripts/verify_evidence.py --path data/input-documents/samples/gcp-retail-platform-waf-aligned.html --quote "Cloud Armor in front of regional GKE"
"""

import argparse
import sys
from pathlib import Path

# The archguard engine sits next to this script.
_ENGINE_DIR = Path(__file__).resolve().parent
if str(_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_ENGINE_DIR))

from archguard.ingestion.html_document import load_html, parse_html  # noqa: E402
from archguard.scoring.evidence import quote_in_document  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Verify citation evidence in an architecture document")
    parser.add_argument("--path", required=True, help="Path to HTML document")
    parser.add_argument("--quote", required=True, help="Verbatim quote to verify (at least 12 characters after normalisation; shorter quotes never count as evidence)")
    args = parser.parse_args()

    doc = parse_html(load_html(Path(args.path)), source=args.path)
    verified = quote_in_document(doc, args.quote)
    if verified:
        print(f"VERIFIED: Quote was found in document '{args.path}'")
        sys.exit(0)
    else:
        print(f"FAILED: Quote was NOT found in document '{args.path}'")
        sys.exit(1)


if __name__ == "__main__":
    main()
