---
name: waf-knowledge-graph
description: Maintainer workflow for the ArchGuard Well-Architected Framework knowledge graph - extract the graph from the Google Cloud WAF HTML document with Gemini and load the JSON files into Neo4j. Use when the user wants to rebuild, refresh, re-extract, validate or reload the WAF knowledge graph used by ArchGuard assessments.
---

# WAF knowledge graph maintenance

The assessments read the Google Cloud Well-Architected Framework from a Neo4j graph. This skill
rebuilds it in two steps. Run the commands from the root of a clone of the ArchGuard repository (it
holds `data/architecture-documents/` and `data/processed/`) with the ArchGuard environment
(`.archguard/venv/bin/python`, see archguard-setup, or the repository's `.venv`). In the repository itself, `<skills-dir>` is `.apm/skills`.

## 1. Extract (Gemini)

```bash
python <skills-dir>/waf-knowledge-graph/scripts/extract_graph.py --all --dry-run
python <skills-dir>/waf-knowledge-graph/scripts/extract_graph.py --sections 4 10 --dry-run
```

- Always start with `--dry-run`, which lists the planned Gemini calls without making them.
- Run without `--dry-run` only when the user explicitly asks: a full run makes about 33 large Gemini
  calls. Each top-level Table of Contents section is written to its own file in `data/processed/`.
- Completed parts are saved in `data/processed/.partial/` and reused when the same command runs
  again; `--no-resume` ignores them.
- Inputs: `--html` (default `data/architecture-documents/gcp_well_architected_framework.html`), and
  from this skill `references/gcp_waf_toc.txt` (`--toc`) and `references/kg-extraction-prompt.md`
  (`--prompt`). Output: `--output-dir` (default `data/processed`).

## 2. Load (Neo4j)

```bash
python <skills-dir>/waf-knowledge-graph/scripts/load_graph.py --dry-run
python <skills-dir>/waf-knowledge-graph/scripts/load_graph.py
python <skills-dir>/waf-knowledge-graph/scripts/load_graph.py --sections 4 10
```

- `--dry-run` validates the files without Neo4j.
- Loading is idempotent (MERGE). `--clean` deletes **all** data in the database first: never use it
  without the user's explicit confirmation (`--yes` skips the prompt).
- After loading, optionally refresh the committed dump with `scripts/neo4j_dump.sh` in the
  repository.

Both scripts accept `--help` and pass all arguments to `archguard.ingestion.kg_extraction` and
`archguard.ingestion.neo4j_loader` in the waf-assess skill.
