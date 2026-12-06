# ArchGuard-AGA Design Documents

These documents describe the **current implementation** of the Well-Architected Framework (WAF) alignment assessment in ArchGuard-AGA: scoring an HTML architecture document against the Google Cloud WAF knowledge graph and suggesting improvements. The solution is packaged as APM primitives (skills, an agent, prompts and an MCP server under `.apm/`) for any agent harness.

| # | Document | Contents |
|---|---|---|
| 01 | [System architecture](01-system-architecture.md) | Context, layered architecture diagram, components (including the APM primitives, MCP server, guardrails, and hybrid graph backends), module map, deployment view (apm install, `.archguard/venv`, embedded Kùzu and Neo4j options), technology stack, key design decisions |
| 02 | [Class diagrams](02-class-diagrams.md) | Domain models, scoring profile model, strategy interfaces, CriteriaProvider implementations (Neo4j, Kùzu, Processed JSON) and registry, Gemini client and retry policy, response schemas, tool and store layer, MCP server, settings (path model), guardrail policy |
| 03 | [Sequence diagrams](03-sequence-diagrams.md) | CLI scoring with the document policy, criteria loading (Neo4j & embedded Kùzu), Gemini evaluation (streaming, retries, quota fail-fast), checklist evaluation, cached follow-ups, harness assessment through MCP, error paths |
| 04 | [Data and configuration](04-data-and-configuration.md) | Graph models (Neo4j and embedded Kùzu), scoring profile schema, environment settings (ARCHGUARD_GRAPH_BACKEND), guardrail policy schema, report schema, cache keys and versioning, file locations |
| 05 | [Scoring algorithm](05-scoring-algorithm.md) | Rubric, evaluators, evidence policy, aggregation formulas, recommendation ranking, worked example |
| 06 | [LLM integration](06-llm-integration.md) | Model roles, model selection, endpoints, prompt composition, generation config, streaming, retries and timeouts, caching, harness integration (APM + MCP), latency observations |
| 07 | [Quality, security and operations](07-quality-security-operations.md) | Test strategy (168 unit tests), error handling, security controls, operations (repository, consumer, and zero-Docker Kùzu), limitations, extension points |

## Conventions

- Diagrams use [Mermaid](https://mermaid.js.org/). They render in GitHub, GitLab, and VS Code (with a Mermaid preview extension).
- Paths are relative to the repository root, except engine module paths (for example `scoring/engine.py` or `config/scoring/`), which are relative to the engine package `.apm/skills/waf-assess/scripts/archguard/`. Code references use `module.function` or `Class.method`.
- "Group" means a framework pillar or perspective (for example `sec-5`, Security). "Criterion" is one assessable item inside a group. With the pillar profiles each group has exactly one criterion; with `waf-checklist-v1` each WAF recommendation in the graph is a criterion, grouped into principles (`subgroup`).
- Where behaviour is configurable, the documents give the default value and name where it is configured.

## Related documents

- `docs/reference/waf-assessment-implementation-plan.md`: the approved implementation plan, plus implementation notes (section 11). Historical: it predates the APM packaging and describes the removed ADK agent.
- `docs/reference/architecture-board-briefing.md`: briefing for the Architecture Review Board.
- `README.md`: installation and usage; `AGENTS.md`: development commands and conventions.
