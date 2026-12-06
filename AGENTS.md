# AGENTS.md

## Layout
- This repository is an APM package (`apm.yml` + `.apm/`) that `apm install <repo> --target <harness>` deploys to Claude Code, Copilot, Cursor, Codex, OpenCode, Windsurf, Devin and other harnesses.
- `.apm/skills/waf-assess/` is the core skill. Its `scripts/archguard/` folder is the whole Python engine (graph, ingestion, scoring, tools, `mcp_server.py`), with the bundled configuration in `scripts/archguard/config/` (`settings.py`, `guardrails.json`, `scoring/*.json`).
- `.apm/skills/archguard-setup/` creates the runtime (`.archguard/venv`) and checks the connection. `.apm/skills/waf-knowledge-graph/` rebuilds the WAF graph; its `references/` folder holds the ToC and the extraction prompt.
- The other primitives are `.apm/agents/waf-assessor.agent.md` and `.apm/prompts/*.prompt.md` (user commands). The MCP server is declared in `apm.yml` (`dependencies.mcp`); `.apm/mcp/mcp.json` is a reference copy.
- Only the files under `.apm/` are shipped. `tests/`, `data/`, `docker/`, `docker-compose.yml`, `docs/` and `scripts/` exist only in the repository.

## Commands
Run every command from the repository root.

- Install: `.venv/bin/pip install -r requirements.txt`. This is a Python 3.12 venv in `.venv`; the minimum supported version is 3.11, which `google-genai` requires. Engine runtime dependencies are listed in `.apm/skills/waf-assess/scripts/requirements.txt`.
- Tests: `.venv/bin/python -m unittest discover -s tests -t .`. The tests make no Gemini calls (they are mocked) and do not need Neo4j. `tests/__init__.py` puts the engine folder on `sys.path`.
- Engine modules: set `PYTHONPATH=.apm/skills/waf-assess/scripts` and then run `.venv/bin/python -m archguard...`.
- Offline assessment: `PYTHONPATH=.apm/skills/waf-assess/scripts .venv/bin/python -m archguard.scoring.cli <file.html> --profile waf-pillar-keyword-v1`. Works with either Neo4j or embedded Kùzu (`ARCHGUARD_GRAPH_BACKEND=kuzu`).
- Gemini assessment: the same command without `--profile`. It needs `GOOGLE_API_KEY`, or the Vertex AI settings, in `.env`.
- Graph checklist assessment: `--profile waf-checklist-v1`. It makes one Gemini call and takes the scores and recommendations from the Neo4j or Kùzu graph; this is the default used by the skill and agent. The keyword profile keeps the pillar-level query of `waf-pillar-v1`.
- Graph backend: configured via `ARCHGUARD_GRAPH_BACKEND` (`auto`, `neo4j`, `kuzu`). `auto` falls back to embedded Kùzu if Neo4j is unreachable, allowing full offline/non-Docker execution.
- Skill script: `.venv/bin/python .apm/skills/waf-assess/scripts/run_assessment.py --path data/input-documents/samples/<doc.html> --profile waf-checklist-v1`
- MCP server (JSON-RPC over stdio): `.venv/bin/python .apm/skills/waf-assess/scripts/mcp_server.py`. Consumers run `.archguard/venv/bin/python -m archguard.mcp_server`.
- APM CLI: `apm` v0.39.1, installed in `~/.local/bin` with the official installer (`sh install.sh --prefix "$HOME/.local" @v0.39.1`; root installs need `--prefix`). Upgrade with `apm self-update`.
  - `apm install --target claude,copilot --dry-run` validates the manifest without writing files. A real `apm install` in this repo writes git-ignored harness folders (`.claude/`, `.agents/`, `.mcp.json`, ...) and `apm.lock.yaml`.
  - Capgemini catalog metadata in `apm.yml` uses APM extension keys (`x-display-name`, `x-maintainers`, `x-organization`, `x-category`, `x-capability`); other unknown top-level keys make APM warn and ignore them.
- Consumer runtime: `python3 <skills-dir>/archguard-setup/scripts/setup_env.py` creates `.archguard/venv` in the current directory, links the engine into it, and copies `.env.example` to `.env` if not present.
- Extract the framework knowledge graph with Gemini: `.venv/bin/python .apm/skills/waf-knowledge-graph/scripts/extract_graph.py --all` (or `--sections 4 10`). It writes one file per top-level ToC section to `data/processed/`.
  - Add `--dry-run` to see the planned calls without calling Gemini.
  - Do not run it without `--dry-run` unless asked, because it makes about 33 large Gemini calls.
  - Completed parts are saved in `data/processed/.partial/` and reused when the same command is run again; `--no-resume` ignores them.
- Load the graph into Neo4j: `.venv/bin/python .apm/skills/waf-knowledge-graph/scripts/load_graph.py` loads every `2.1-neo4j-graphrag` file in `data/processed/`.
  - Use `--sections 4 10`, or pass file paths, to select files.
  - Use `--dry-run` to validate without Neo4j.
  - `--clean` deletes ALL data in the database first; do not run it without confirmation (`--yes` skips the prompt).

## Conventions
- Engine packages are namespace packages (no `__init__.py`). Import them as `archguard.*`, and the settings as `archguard.config.settings`.
- Skill scripts add the engine folder to `sys.path` themselves. In waf-assess this is `Path(__file__).parent`; the sibling skills use `parents[2] / "waf-assess" / "scripts"`. Scripts in `archguard-setup/scripts/setup_env.py` must use only the standard library.
- Path model:
  - Bundled resources (scoring profiles, guardrails) are resolved from `archguard.config.settings.PACKAGE_DIR`.
  - The `.env` file, the document root (default: the current directory), `data/` and `docker-compose.yml` are resolved from the working directory.
  - Relative `ARCHGUARD_SCORING_PROFILE` / `ARCHGUARD_GUARDRAILS` values are looked up in the working directory first and then in the package.
  - `ARCHGUARD_ENV_FILE` selects another env file.
- Use frozen dataclasses, raise `ValueError` with contextual messages, and end each module with `__all__`. Pydantic is used only in `scoring/llm_schemas.py`.
- All Gemini calls go through `archguard/scoring/gemini_client.py`; mock it in tests and do not call the API from tests.
- Public tool functions in `archguard/tools/assessment_tools.py` are the MCP tools. They need type hints, a docstring and JSON-only inputs and outputs, and must not import any agent framework or MCP library. Keep the tool list in `archguard/mcp_server.py` (`_TOOLS_METADATA`) in sync with them.
- Scoring behaviour (criteria query, rubric, weights, evaluator, aggregation) belongs in `archguard/config/scoring/*.json` profiles, not in code.
- APM primitives:
  - Every skill is `.apm/skills/<name>/SKILL.md`, whose frontmatter `name` equals the folder name and whose `description` is written as a "Use when..." trigger.
  - Agents are `*.agent.md` and prompts are `*.prompt.md`, both with frontmatter.
  - Internal Gemini prompt templates are documented in `waf-assess/references/prompt-templates/`; they are not prompts in `.apm/prompts/`, because those become slash commands.
  - `tests/test_apm_artifact.py` checks this structure.
- Guardrails live in `archguard/config/guardrails.json`:
  - `ingest_document` only accepts Google Cloud architectures. This is a deterministic marker check, and the AWS sample is rejected on purpose.
  - The topic scope and refusal (`topic_guard`) are enforced by the harness through the agent and skill instructions. `tests/test_apm_artifact.py` checks that the agent's refusal matches `topic_guard.refusal`.
  - Test HTML must name at least two Google Cloud services.
- Gemini calls:
  - They stream by default (`ARCHGUARD_LLM_STREAMING`), retry with `ARCHGUARD_LLM_MAX_ATTEMPTS` / `ARCHGUARD_LLM_RETRY_DELAY` / `ARCHGUARD_LLM_MAX_RETRY_DELAY`, and time out after `ARCHGUARD_LLM_TIMEOUT` seconds.
  - A 429 for a daily quota is not retried, and neither is one whose reset is later than the maximum retry delay.
- The default model is the pinned `gemini-2.5-flash`. Do not default to `*-latest` aliases: on the Free Tier they can resolve to slow preview models with tiny daily quotas. Tests patch `gemini_client.get_llm_settings` and `get_client`, so they never need real credentials.
