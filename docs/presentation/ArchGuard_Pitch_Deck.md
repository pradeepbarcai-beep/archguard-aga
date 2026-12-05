# ArchGuard-AGA: Architecture Governance Agent
## Pitch Deck — Global Agentic Engineering Hackathon 2026

*Capgemini ER&D | Capability: PSE (Products & Systems Engineering) | Package: `archguard-aga`*

---

<!-- SLIDE 1 -->
# Slide 1: Title & Hook

```
┌────────────────────────────────────────────────────────────────────────┐
│  CAPGEMINI ER&D  |  GLOBAL AGENTIC ENGINEERING HACKATHON 2026          │
│                                                                        │
│   █████╗ ██████╗  ██████╗██╗  ██╗ ██████╗ ██╗   ██╗ █████╗ ██████╗     │
│  ██╔══██╗██╔══██╗██╔════╝██║  ██║██╔════╝ ██║   ██║██╔══██╗██╔══██╗    │
│  ███████║██████╔╝██║     ███████║██║  ███╗██║   ██║███████║██████╔╝    │
│  ██╔══██║██╔══██╗██║     ██╔══██║██║   ██║██║   ██║██╔══██║██╔══██╗    │
│  ██║  ██║██║  ██║╚██████╗██║  ██║╚██████╔╝╚██████╔╝██║  ██║██║  ██║    │
│                                                                        │
│                 Architecture Governance Agent (AGA)                    │
│                                                                        │
│  "Ensuring every architecture—human-authored or AI-generated—         │
│   meets enterprise standards before implementation."                  │
│                                                                        │
│  APM Package: archguard-aga  |  Targets: Claude, Copilot, OpenCode, ...│
│  Neo4j GraphRAG (1,083 nodes)  |  Dual-Layer Caching (80%+ Savings)   │
│  Zero-Trust Fact Verification  |  Configurable Profile-Based Governance│
└────────────────────────────────────────────────────────────────────────┘
```

### Speaker Notes (Slide 1):
> *"Good morning, members of the jury and fellow engineers. Today, our teams are building software at unprecedented speeds using Generative AI. But how do we ensure that every architecture design—whether created by a human architect or an AI assistant—actually meets enterprise security, reliability, and cost standards before code is deployed to production?*
> 
> *Introducing **ArchGuard-AGA: The Architecture Governance Agent**. Published as a production-grade APM Package for Capgemini ER&D, ArchGuard transforms manual, slow architecture governance into an automated, evidence-backed GraphRAG engine."*

---

<!-- SLIDE 2 -->
# Slide 2: The Enterprise Challenge

### The Problem: AI Code Acceleration vs. The 3-Week Manual Review Wall

```
   ┌───────────────────────────┐         ┌───────────────────────────┐         ┌───────────────────────────┐
   │  10x Architecture Gen     │         │  The 3-Week ARB Wall      │         │  Regulatory Penalty       │
   ├───────────────────────────┤         ├───────────────────────────┤         ├───────────────────────────┤
   │ • Copilot, Claude & Kiro  │         │ • Architecture Review     │         │ • FSI / DORA resilience   │
   │   produce designs in mins │   VS    │   Boards meet bi-weekly   │   ==>   │   and audit mandates      │
   │ • Creates massive review  │         │ • 15-20 senior hours per  │         │ • High risk of production │
   │   backlog across teams    │         │   manual document review  │         │   outages & security breaches
   │ • Latent architectural    │         │ • Reviewer fatigue leads  │         │ • Teams bypass ARB to hit │
   │   drift goes unnoticed    │         │   to subjective spot-checks│        │   sprint deadlines ($$$)  │
   └───────────────────────────┘         └───────────────────────────┘         └───────────────────────────┘
```

### Key Business Pain Points:
1. **The GenAI Acceleration Paradox**: Generative AI has made designing architectures 10x faster, but the governance mechanism remains entirely human and manual.
2. **Review Bottleneck**: Manual Architecture Review Boards (ARBs) take 2 to 3 weeks of scheduling and 15–20 hours of expensive architect time per document.
3. **Severe Downstream Risks**: Teams under deadline pressure often bypass review, leading to critical security flaws, unbudgeted cloud waste, or regulatory non-compliance in banking and healthcare.

### Speaker Notes (Slide 2):
> *"Across our enterprise accounts, we face a paradox: Generative AI allows developers to draft cloud architectures in minutes, but getting them approved by an Architecture Review Board still takes up to three weeks. In regulated industries like Banking and Healthcare, an unvetted design can lead to millions in regulatory fines under DORA or the EU AI Act. When projects stall waiting for ARB sign-off, or worse, bypass governance to meet deadlines, the risk of architectural drift and critical outages explodes."*

---

<!-- SLIDE 3 -->
# Slide 3: ArchGuard-AGA Solution: GraphRAG & Configurable Profiles

### Automated, Evidence-Backed Alignment with Zero-Code Policy Flexibility

```
                       ┌────────────────────────────────────────────────────────┐
                       │                   Architecture Document                │
                       │           (HTML / Cloud Architecture Blueprint)        │
                       └───────────────────────────┬────────────────────────────┘
                                                   │
                                                   ▼
                       ┌────────────────────────────────────────────────────────┐
                       │          ArchGuard Scoring & Governance Engine         │
                       └─────────────┬────────────────────────────┬─────────────┘
                                     │                            │
                                     ▼                            ▼
                 ┌─────────────────────────────────┐   ┌────────────────────────────────┐
                 │       Neo4j Knowledge Graph     │   │      Gemini 2.5 Reasoner       │
                 │   1,083 Nodes | 1,713 Relations │   │   Checklist Evaluation         │
                 │   6 Pillars + FSI & AI-ML       │   │   Structured Evidence Output   │
                 └─────────────────────────────────┘   └────────────────────────────────┘
                                     │                            │
                                     └─────────────┬──────────────┘
                                                   ▼
                       ┌────────────────────────────────────────────────────────┐
                       │      Zero-Trust Verbatim Quote Fact Verification       │
                       │     (Unsupported findings dropped | Level capped)      │
                       └───────────────────────────┬────────────────────────────┘
                                                   │
                                                   ▼
                       ┌────────────────────────────────────────────────────────┐
                       │      Deterministic Scoring & 'Minimum Gate' Algorithm  │
                       │   Weakest pillar caps score | Prevents compensatory bias│
                       └────────────────────────────────────────────────────────┘
```

### Key Architectural Capabilities:
- **Extensible Enterprise Knowledge Graph**: 1,000+ nodes & relationships dynamically mapping hierarchical WAF pillars, principles, actionable recommendations, and GCP services.
- **Comprehensive WAF Coverage & Pluggable Perspectives**: Full evaluation across all 6 core Google Cloud Well-Architected Framework pillars, with modular domain subgraphs for **Financial Services (FSI)**, **Enterprise AI/ML**, and extensible to future industry verticals.
- **Multimodal Blueprint Ingestion**: Preserves structured tabular specifications and visual architecture diagram metadata (captions & alt-text) for comprehensive, multi-format design audits.
- **★ Configurable Profile-Based Assessment (Zero Code Changes)**:
  - All scoring logic lives in versioned JSON profiles (`archguard/config/scoring/`, shipped with the waf-assess skill).
  - Teams can inherit baseline profiles (`"extends"`) and customize weights, rubrics, or Cypher queries in 5 lines of JSON.
  - Every assessment stamps `profile_id`, `profile_hash`, `graph_version`, and `model` for immutable auditability.
- **★ "Minimum Gate" Scoring Algorithm**:
  - Eliminates "compensatory bias": if a critical pillar fails (e.g. Security score < 40), the overall score is strictly capped—preventing high Sustainability or Cost scores from hiding critical vulnerabilities.

### Speaker Notes (Slide 3):
> *"ArchGuard-AGA solves this by automating the review against the Google Cloud Well-Architected Framework using GraphRAG. We ingested the entire WAF into Neo4j, creating an interconnected graph of over 1,000 nodes—linking pillars, principles, concrete recommendations, and GCP services.*
> 
> *Crucially, ArchGuard is built for governance agility through **Configurable Profile-Based Scoring**. Everything—rubric levels, pillar weights, and Neo4j Cypher queries—lives in versioned JSON profiles. An Architecture Board can update weights or add banking perspectives without touching a single line of code.*
> 
> *We also introduced our **Minimum Gate algorithm**: if an architecture fails Security, its overall score is capped, ensuring teams cannot game the system by having high scores in Cost or Sustainability."*

---

<!-- SLIDE 4 -->
# Slide 4: Enterprise Safety, Dual-Layer Caching & The Agentic Harness

### Zero-Trust Verification Paired with 80%+ Token Cost Savings

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   THE COMPLETE AGENTIC HARNESS SUITE                                    │
├────────────────────┬────────────────────┬────────────────────┬────────────────────┬─────────────────────┤
│      1. AGENT      │      2. SKILL      │     3. PROMPTS     │   4. MCP SERVER    │   5. GUARDRAILS     │
├────────────────────┼────────────────────┼────────────────────┼────────────────────┼─────────────────────┤
│ .apm/agents/       │ .apm/skills/       │ .apm/prompts/      │ apm.yml (mcp) +    │ archguard/config/   │
│ waf-assessor       │ waf-assess, setup, │ /assess-           │ archguard.         │ guardrails.json     │
│ Autonomous review, │ knowledge-graph    │ architecture,      │ mcp_server         │ Deterministic GCP   │
│ interactive Q&A,   │ (engine inside     │ /waf-improvements  │ Zero-dependency    │ service validation  │
│ roadmap synthesis  │ waf-assess/scripts)│                    │ stdio JSON-RPC     │ & topic scope       │
└────────────────────┴────────────────────┴────────────────────┴────────────────────┴─────────────────────┘
```

### High-Value Safety & Cost Innovations:
1. **Zero-Trust Verbatim Quote Verification**:
   - The model must cite exact verbatim text from the architecture document.
   - Python code verifies every quote against the source HTML; unsupported claims are discarded and ratings capped at "Mentioned" (Level 1).
2. **★ Dual-Layer Document Caching (FinOps Optimization)**:
   - **Layer 1: Gemini Context Caching (`caches.create`)**: Large architecture blueprints (10k–50k tokens) are cached once in Gemini and shared across all 6 parallel pillar evaluations. This slashes input token costs by **75% to 85%**.
   - **Layer 2: In-Memory Handle & Report Caching (`store.py`)**: Documents are referenced by lightweight 16-character content hashes (`document_id`). Evaluated reports are cached by `(document_id, profile_hash, graph_version)`. Follow-up conversational agent turns and remediation Q&A cost **$0 in LLM calls and return with 0ms latency**.
3. **2-Tier Deterministic Guardrails**:
   - Fast deterministic string checks reject foreign cloud blueprints (AWS) without LLM calls.
   - `gemini-3.1-flash-lite` (0 thinking budget) immediately rejects out-of-scope chat.
4. **164 Automated Unit Tests**: Complete mocked test suite running in under 0.5s guarantees production stability.

### Speaker Notes (Slide 4):
> *"Why can enterprise architects and FinOps teams trust ArchGuard?
> First, our **Zero-Trust Evidence Verification**: Every finding requires an exact verbatim quote from the document. If an LLM hallucinates compliance, our code drops the finding and caps the score.*
> 
> *Second, our **Dual-Layer Document Caching**: In enterprise architectures, documents are massive. Using Gemini's Context Caching, we cache the architecture once and reuse it across all 6 parallel pillar evaluations—slashing input token costs by over 80%. When an architect asks follow-up questions in the agent, our in-memory report store answers instantly at zero LLM cost.*
> 
> *Backed by deterministic guardrails and 164 unit tests, ArchGuard delivers enterprise-grade robustness."*

---

<!-- SLIDE 5 -->
# Slide 5: Demonstrated Business & Engineering Impact (ROI)

### Hard, Quantifiable ROI Across Velocity, Cost, and Quality

| Metric | Manual ARB Review | With ArchGuard-AGA | Quantified Impact |
|---|---|---|---|
| **Review Velocity** | 14 – 21 Days (Scheduling + Meeting) | **90 Seconds** | **> 99.3% Reduction** in cycle time |
| **Architect Billable Hours** | 16 Senior Hours (~$3,200) | **Zero Manual Hours** ($0.04 API) | **> 99.9% Direct Cost Savings** |
| **Token Efficiency** | Repeated un-cached inputs | **Gemini Context Caching** | **80%+ Token Cost Reduction** |
| **Review Coverage** | Subjective spot-checks (10–15 items) | **100% Comprehensive** (176 criteria) | **10x Deeper Review Depth** |
| **Hallucination Rate** | High risk with generic LLM chat | **0% Ungrounded Findings** | **Verbatim Evidence Verification** |
| **Scoring Reproducibility** | Varies by reviewer & mood | **100% Deterministic** | **Standardized Enterprise Benchmark** |
| **Remediation Speed** | 3-page email drafted over 2 days | **Instant Ranked Roadmap** | **Immediate sprint backlog items** |

### What this means across Capgemini ER&D:
- **Velocity**: Releases that were blocked for 3 weeks waiting for architecture sign-off can now achieve pre-approval in their first sprint.
- **Scale**: A single architect can oversee 50 projects instead of 5, shifting their focus from tedious checklist verification to strategic innovation.
- **Cost**: Dual-layer caching ensures automated governance costs pennies per review, making enterprise-wide rollout cost-neutral.

### Speaker Notes (Slide 5):
> *"Let's examine the hard numbers. Today, an Architecture Review costs approximately 16 hours of senior architect time—around $3,200 per review—and delays sprints by 2 to 3 weeks. ArchGuard runs in 90 seconds for less than 5 cents in API compute.*
> 
> *With our context caching, token consumption drops by over 80%. Instead of subjective spot-checks, ArchGuard systematically evaluates 176 Google Cloud criteria across all 6 pillars. That is a 99.3% reduction in turnaround time, giving engineering teams immediate feedback and a prioritized remediation roadmap."*

---

<!-- SLIDE 6 -->
# Slide 6: Frictionless Adoption & Multi-Target Reusability

### Packaged as an APM Standard — Ready for Any Developer Harness

```
                               ┌────────────────────────────────────────────────────────┐
                               │       apm install archguard-aga                        │
                               │       Published to Capgemini Artifacts Repository      │
                               └───────────────────────────┬────────────────────────────┘
                                                           │
               ┌───────────────────────────┬───────────────┴───────────────┬───────────────────────────┐
               ▼                           ▼                               ▼                           ▼
  ┌─────────────────────────┐ ┌─────────────────────────┐     ┌─────────────────────────┐ ┌─────────────────────────┐
  │   OpenCode / Claude     │ │     GitHub Copilot      │     │  Cursor / Codex / Devin │ │     CI/CD CLI         │
  ├─────────────────────────┤ ├─────────────────────────┤     ├─────────────────────────┤ ├─────────────────────────┤
  │ Run @waf-assess or      │ │ Connect as MCP tool;    │     │ Same skills and MCP     │ │ python -m scoring.cli   │
  │ converse directly with  │ │ audit architecture docs │     │ server, written by      │ │ runs in pipelines for   │
  │ agent in CLI terminal   │ │ in VS Code / IDE        │     │ apm install --target    │ │ zero-LLM gate checks    │
  └─────────────────────────┘ └─────────────────────────┘     └─────────────────────────┘ └─────────────────────────┘
```

### Reusability Highlights:
- **Published to Capgemini Catalog**: Fully aligned with the APM specification (`apm.yml`, semantic tag `v1.0.0`).
- **Target Harness Versatility**: `apm install --target` deploys the same skills, agent, prompts and MCP server to Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Windsurf and Devin.
- **Offline / Zero-Cost Mode**: Supports offline keyword-based assessment for air-gapped environments or build pipeline execution without LLM costs.

### Speaker Notes (Slide 6):
> *"ArchGuard was built for immediate adoption. It is packaged according to Capgemini's APM standard and can be installed with a single command: `apm install archguard-aga`.*
> 
> *Because we built a standard MCP server, engineers can invoke the `@waf-assess` skill inside OpenCode or Claude, query it from GitHub Copilot inside VS Code or any other harness APM supports, or run it headlessly in CI/CD pipelines."*

---

<!-- SLIDE 7 -->
# Slide 7: Pitch Summary & Why ArchGuard Wins

### Strongest Contender Across All Three Award Categories

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 🏆 BEST BUSINESS CHALLENGE                                                                              │
│    Transforms the #1 enterprise bottleneck—Architecture Review Boards—saving 16 senior hours ($3,200)   │
│    per review, reducing cycle times from 21 days to 90 seconds, and eliminating unreviewed AI drift.    │
├─────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ 🏆 BEST INDUSTRY CHALLENGE                                                                              │
│    Pluggable domain perspectives for Banking & FSI compliance (DORA, PCI-DSS) and Enterprise AI         │
│    Governance (EU AI Act). Enforces regulatory constraints and resilience that generic LLMs fail.       │
├─────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ 🏆 COMMUNITY FAVORITES                                                                                  │
│    The developer companion every engineer wishes they had before facing an ARB: 1-click install,       │
│    zero hallucination via verbatim quote verification, and actionable 1-2-3 remediation roadmaps.       │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### Call to Action:
- **Discover the Artifact**: `https://artifacts.engine.capgemini.com`
- **Source Repository**: `https://assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git`
- **Install Today**: `apm install archguard-aga`

### Speaker Notes (Slide 7):
> *"To summarize: ArchGuard-AGA represents the pinnacle of agentic engineering.
> - For the **Best Business Challenge**, it saves thousands of engineering hours and removes the single largest blocker in software release cycles.
> - For the **Best Industry Challenge**, it provides domain-specific governance for Banking, Financial Services, and Mission-Critical AI.
> - And for the **Community Favorite**, it is a developer-first tool that helps every engineer pass their architecture review on the first try.
> 
> Thank you, and we welcome your questions!"*
