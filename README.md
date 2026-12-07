# ArchGuard-AGA: Architecture Governance Agent

[![Capgemini ER&D](https://img.shields.io/badge/Capgemini-ER%26D-blue.svg)](https://assets.engine.capgemini.com)
[![Artifact Name](https://img.shields.io/badge/package-archguard--aga-teal.svg)](apm.yml)
[![Artifact Version](https://img.shields.io/badge/version-1.0.0-green.svg)](apm.yml)
[![Artifact Type](https://img.shields.io/badge/APM-Skill%20%7C%20Agent%20%7C%20Prompt%20%7C%20MCP-orange.svg)](apm.yml)
[![Capability](https://img.shields.io/badge/capability-PSE-purple.svg)](#what-it-does)

> **"Ensuring every architecture, human-authored or AI-generated, meets enterprise standards before implementation."**

**ArchGuard: Architecture Governance Agent (ArchGuard-AGA)** is an enterprise AI artifact published to the **Capgemini Agentic AI Artifacts Repository**. It provides automated, evidence-backed assessment of cloud solution architecture documents (human-authored or AI-generated) against the Google Cloud Well-Architected Framework (WAF) using a GraphRAG knowledge graph stored in Neo4j or the embedded Kùzu graph database.

### [View the Solution Overview](docs/presentation/ArchGuard_Pitch_Deck.pdf) • [Watch the Demo Video](data/output/archguard-aga-demo.mp4)

<a id="what-it-does"></a>
## 🎯 What It Does

- Assesses Google Cloud designs against the six WAF pillars, with optional AI/ML and Financial Services perspectives.
- Grounds findings in document evidence, with quotes verified against the source architecture.
- Produces reproducible scores and prioritized remediation recommendations.
- Runs as harness-neutral APM skills, an agent, prompts, and an MCP server for Claude Code, GitHub Copilot, and OpenCode.
- Uses Neo4j or embedded Kùzu; Kùzu runs locally without Docker or a separate database service.

## 🛠 Quick Start

```bash
# macOS / Linux: install APM CLI and deploy ArchGuard to Claude Code
curl -sSL https://aka.ms/apm-unix | sh
apm install https://assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git --target claude

# Create the runtime
SKILLS_DIR=.claude/skills
python3 "$SKILLS_DIR/archguard-setup/scripts/setup_env.py"

# Configure graph backend and Gemini access in .env, then verify setup
.archguard/venv/bin/python "$SKILLS_DIR/archguard-setup/scripts/verify_setup.py"

# Restart your harness to connect the MCP server
```

```powershell
# Windows: install APM CLI and deploy ArchGuard to Claude Code
irm https://aka.ms/apm-windows | iex
apm install https://assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git --target claude

# Create the runtime
$skillsDir = ".claude\skills"
python "$skillsDir\archguard-setup\scripts\setup_env.py"

# Configure graph backend and Gemini access in .env, then verify setup
.\.archguard\venv\Scripts\python.exe "$skillsDir\archguard-setup\scripts\verify_setup.py"

# Restart your harness to connect the MCP server
```

See the [ArchGuard setup skill](.apm/skills/archguard-setup/SKILL.md) for harness-specific commands, configuration details, and troubleshooting.

## 🗂️ Project Structure

```text
.
├── apm.yml                  # APM manifest
├── .apm/                    # Skills, agents, prompts, and MCP configuration
├── docs/                    # Design and reference documentation
├── tests/                   # Unit tests
├── data/                    # Framework data, samples, and outputs
├── scripts/                 # Repository utilities
└── docker/                  # Neo4j container resources
```

`apm.yml` and `.apm/` define the installable package; the other directories support repository development.

## 📐 Design & Development

- **Architecture & diagrams:** [System architecture](docs/design/01-system-architecture.md) · [Class diagrams](docs/design/02-class-diagrams.md) · [Sequence diagrams](docs/design/03-sequence-diagrams.md)
- **Implementation details:** [Data & configuration](docs/design/04-data-and-configuration.md) · [Scoring algorithm](docs/design/05-scoring-algorithm.md) · [LLM integration](docs/design/06-llm-integration.md) · [Quality, security & operations](docs/design/07-quality-security-operations.md)
- **Assessment workflow:** [WAF assessment skill](.apm/skills/waf-assess/SKILL.md) · [Full design-document index](docs/design/README.md)
- **Tests:** Run unit tests; no graph database or LLM model is required:

  ```powershell
  .\.venv\Scripts\python.exe -m unittest discover -s tests -t .
  ```

## 👤 Project Maintainer

**Pradeep Kumar**  
*Architect & Developer · Capgemini ER&D*  
[pradeep.o.kumar@capgemini.com](mailto:pradeep.o.kumar@capgemini.com)
