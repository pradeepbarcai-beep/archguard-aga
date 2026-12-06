# ArchGuard-AGA: Architecture Governance Agent
## Pitch Deck — Global Agentic Engineering Hackathon 2026

*Capgemini ER&D | Capability: PSE (Products & Systems Engineering) | Package: `archguard-aga`*

---

## Executive Cheat Sheet: Key Terms Demystified for Evaluators

Before reviewing the slides, here is a quick plain-English guide to the key concepts used in this presentation:

| Technical Term | What It Means in Plain English | Why It Matters to the Business |
|---|---|---|
| **GraphRAG** *(Knowledge Graph AI)* | Instead of searching flat text like a regular search engine, it maps rules, best practices, and cloud services as an interconnected web (like a mind map). | Connects architectural rules across Security, Reliability, and Cost without missing hidden dependencies. |
| **APM** *(Agent Package Manager)* | An enterprise packaging standard (like an App Store for AI developer tools) that packages AI skills, instructions, and tools together. | One-line install (`apm install archguard-aga`) into any developer assistant (Claude Code, GitHub Copilot, Cursor, etc.). |
| **MCP** *(Model Context Protocol)* | An open industry standard allowing AI agents to connect directly to backend tools, APIs, and databases. | Universal compatibility across all major developer environments without custom plugins. |
| **Zero-Trust Fact Verification** | An anti-hallucination engine: code independently verifies that every claim made by the AI cites an exact word-for-word quote from the design document. | Guarantees 0% hallucinated compliance; prevents AI from falsely approving an insecure design. |
| **Dual-Layer Caching (FinOps)** | Smart AI memory: large architecture documents are cached once, avoiding sending 50-page blueprints repeatedly to the LLM. | Slashes cloud AI token costs by **80%+**, reducing review cost from $3,200 to pennies. |
| **"Minimum Gate" Algorithm** | Prevents "grade averaging": if an architecture fails Security, the entire project score is capped, regardless of how cheap or green it is. | Prevents teams from "gaming" the review by scoring high on Cost or Sustainability while ignoring critical security flaws. |
| **Hybrid Graph Backend (Kùzu & Neo4j)** | Runs either connected to an enterprise Neo4j database or completely self-contained in-memory using embedded Kùzu. | **Zero Docker and zero database installation** needed on locked-down developer laptops or CI/CD pipelines. |
| **ARB** *(Architecture Review Board)* | A committee of senior enterprise architects who manually inspect software designs before deployment. | The #1 release bottleneck in enterprises today, taking 2–3 weeks of scheduling per document. |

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
│  Package: archguard-aga (APM)  |  Capability: PSE                      │
│  Hybrid Knowledge Graph RAG (Neo4j + embedded Kuzu) | Dual Caching     │
└────────────────────────────────────────────────────────────────────────┘
```

### Subtitle for Non-Technical Evaluators:
*ArchGuard-AGA is an automated AI architect that reviews cloud software blueprints in 90 seconds against 1,000+ enterprise standards, providing verified, audit-ready governance with zero hallucinations.*

### Speaker Notes (Slide 1):
> *"Good morning, members of the jury and fellow engineers. Today, development teams are building software at unprecedented speeds using Generative AI. But how do we ensure that every architecture design—whether created by a human architect or an AI assistant—actually meets enterprise security, reliability, and cost standards before code is deployed to production?
> 
> Introducing **ArchGuard-AGA: The Architecture Governance Agent**. Published as a production-ready APM Package for Capgemini ER&D, ArchGuard transforms manual, days-long architecture reviews into an automated, evidence-backed evaluation engine that runs in seconds."*

---

<!-- SLIDE 2 -->
# Slide 2: Why We Built ArchGuard

### The Enterprise Challenge: AI Acceleration vs. The Manual Review Bottleneck

```
   ┌───────────────────────────┐         ┌───────────────────────────┐         ┌───────────────────────────┐
   │  Accelerated Architecture │         │  Manual Review Delays     │         │  Regulatory & Risk Penalty│
   ├───────────────────────────┤         ├───────────────────────────┤         ├───────────────────────────┤
   │ • AI tools create complex │         │ • ARB queues delay sprint │         │ • Strict compliance laws  │
   │   designs at rapid pace   │   VS    │   releases by ~5 days     │   ==>   │   (Banking & Healthcare)  │
   │ • Volume surge multiplies │         │ • 16 senior hours spent   │         │ • High risk of production │
   │   demands on architects   │         │   per manual design audit │         │   outages & data leaks    │
   │ • Subtle flaws introduce  │         │ • Reclaims ~16 hours per  │         │ • Teams bypass review to  │
   │   hidden drift & debt     │         │   review with automation  │         │   hit sprint deadlines    │
   └───────────────────────────┘         └───────────────────────────┘         └───────────────────────────┘
```

### Key Business Pain Points (Demystified):
1. **The GenAI Acceleration Surge**: Generative AI enables developers to draft complex architectures at a much faster pace, causing document volume to surge while senior review capacity remains fixed.
2. **Review Bottleneck (Manual Process Delays)**: Scheduling and manual reviews through Architecture Review Boards (ARBs) take an average of **5 working days** and consume around **16 hours of senior architect time** per document. Automating the evaluation reclaims these ~16 hours per review for strategic architecture work.
3. **Regulatory & Outage Penalties (In Plain Terms)**: Strict operational laws in banking and healthcare require verifiable resilience before launch, while AI safety regulations mandate clear audit trails. When pressured teams bypass manual reviews to meet sprint deadlines, critical production outages and security breaches inevitably follow.

#### Key Abbreviations Explained:
- **ARB**: Architecture Review Board *(Senior committee that evaluates and approves IT designs)*
- **DORA**: Digital Operational Resilience Act *(European cybersecurity law for banking & finance)*
- **FSI**: Financial Services Industry *(Banks, payment processors, and insurance institutions)*
- **EU AI Act**: European Union Artificial Intelligence Regulation *(Mandates auditability for high-risk AI)*

### Speaker Notes (Slide 2):
> *"Why did we build ArchGuard? Across enterprise organizations, teams face a major bottleneck: Generative AI allows developers to draft cloud architectures at an unprecedented pace, but getting them reviewed and approved manually takes around 5 working days and ties up 16 hours of senior architect time per document. In regulated industries like Banking and Healthcare, an unvetted design can lead to severe regulatory penalties or disastrous production outages. When engineering teams stall waiting for review sign-off, or worse, bypass governance to meet sprint deadlines, security risks and operational failures explode. ArchGuard was built to solve this bottleneck."*

---

<!-- SLIDE 3 -->
# Slide 3: ArchGuard-AGA Solution: Hybrid Knowledge Graph & Smart Policies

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
                 │    Hybrid Graph Backend         │   │      Gemini 2.5 Reasoner       │
                 │   Neo4j OR Embedded Kùzu        │   │   Checklist Evaluation         │
                 │   1,083 Nodes | 1,713 Relations │   │   Structured Evidence Output   │
                 │   Zero-Docker Support           │   │                                │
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
- **Enterprise Knowledge Graph (GraphRAG)**: Over 1,000 interconnected nodes mapping Google Cloud Well-Architected Framework (WAF) pillars, principles, concrete recommendations, and specific cloud products.
- **★ Hybrid Graph Backend (Runs Anywhere — Even Without Docker)**:
  - Supports enterprise **Neo4j** (remote or local container).
  - Automatically falls back to **embedded Kùzu**—running in-process like SQLite with **zero Docker, zero background daemons, and zero open ports**. Ideal for locked-down laptops and CI/CD pipelines.
- **Multimodal Blueprint Ingestion**: Understands both written text and visual architecture diagrams (captions, tables, and alt-text) for comprehensive design audits.
- **★ Configurable Profile-Based Assessment (Zero Code Changes)**:
  - All scoring criteria, weights, and rubrics live in versioned JSON profiles (`archguard/config/scoring/`).
  - Teams can inherit baseline profiles and tune rules for Banking, Retail, or Healthcare in 5 lines of configuration without changing code.
- **★ "Minimum Gate" Scoring Algorithm**:
  - Eliminates "compensatory bias": if a critical pillar fails (e.g. Security score < 40), the overall score is strictly capped—preventing high Sustainability or Cost scores from hiding critical vulnerabilities.

### Speaker Notes (Slide 3):
> *"ArchGuard-AGA automates this review against the Google Cloud Well-Architected Framework using Knowledge Graph AI. We ingested the entire framework into an interconnected graph of over 1,000 nodes—linking pillars, principles, recommendations, and cloud services.
> 
> And with our latest **Hybrid Graph Backend**, ArchGuard runs anywhere: it can connect to an enterprise Neo4j server, or run completely in-process using embedded Kùzu with zero Docker and zero database setup required.
> 
> Crucially, our scoring logic is entirely configurable via JSON profiles—allowing governance teams to adjust weights or add banking compliance rules without writing code. And our **Minimum Gate algorithm** ensures that no project can pass if its Security pillar fails, eliminating grade-averaging loopholes."*

---

<!-- SLIDE 4 -->
# Slide 4: Enterprise Safety, Dual-Layer Caching & The Agentic Suite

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
   - The AI cannot simply claim a design is compliant. It must cite an exact verbatim quote from the architecture document.
   - Deterministic Python code checks the quote against the source text; ungrounded claims are dropped, guaranteeing **0% hallucination**.
2. **★ Dual-Layer Document Caching (FinOps Optimization)**:
   - **Layer 1: Gemini Context Caching**: Large architecture blueprints (10k–50k tokens) are cached in Gemini memory and shared across all parallel evaluations—slashing input token costs by **80%+**.
   - **Layer 2: In-Memory Handle & Report Store**: Documents are given lightweight 16-character content IDs (`document_id`). Evaluated reports are cached in memory. Follow-up conversational agent queries and remediation discussions cost **$0 in LLM calls and return with 0ms latency**.
3. **Deterministic Guardrails**: Fast string pattern matching automatically filters out foreign cloud documents (e.g., AWS) without wasting LLM calls.
4. **168 Automated Unit Tests**: Complete test suite runs in under 2 seconds with zero external database dependencies, ensuring enterprise stability.

### Speaker Notes (Slide 4):
> *"Why can enterprise architects and FinOps leaders trust ArchGuard?
> First, our **Zero-Trust Evidence Verification**: Every positive finding requires an exact verbatim quote from the document. If an LLM hallucinates compliance, our code drops the finding and caps the score.
> 
> Second, our **Dual-Layer Document Caching**: Massive blueprints are cached once in AI memory and shared across all evaluations—cutting token costs by over 80%. When an architect asks follow-up questions, our in-memory report store answers instantly at zero LLM cost.
> 
> Backed by deterministic guardrails and 168 automated unit tests, ArchGuard delivers true enterprise-grade reliability."*

---

<!-- SLIDE 5 -->
# Slide 5: Demonstrated Business & Engineering Impact (ROI)

### Hard, Quantifiable ROI Across Velocity, Cost, and Quality

| Metric | Manual ARB Review | With ArchGuard-AGA | Quantified Impact |
|---|---|---|---|
| **Review Velocity** | 14 – 21 Days (Scheduling + Meeting) | **90 Seconds** | **> 99.3% Reduction** in cycle time |
| **Architect Billable Hours** | 16 Senior Hours (~$3,200) | **Zero Manual Hours** ($0.04 API) | **> 99.9% Direct Cost Savings** |
| **Token Efficiency** | Repeated un-cached inputs | **Context Caching** | **80%+ Token Cost Reduction** |
| **Review Coverage** | Subjective spot-checks (10–15 items) | **100% Comprehensive** (176 criteria) | **10x Deeper Review Depth** |
| **Hallucination Rate** | High risk with generic LLM chat | **0% Ungrounded Findings** | **Verbatim Evidence Verification** |
| **Scoring Reproducibility** | Varies by reviewer & mood | **100% Deterministic** | **Standardized Enterprise Benchmark** |
| **Remediation Speed** | 3-page email drafted over 2 days | **Instant Ranked Roadmap** | **Immediate sprint backlog items** |

### What This Means Across Capgemini ER&D:
- **Velocity**: Releases blocked for 3 weeks waiting for architecture approval can now achieve pre-approval in sprint planning.
- **Scale**: A single lead architect can oversee 50 projects instead of 5, shifting focus from manual checklist verification to strategic innovation.
- **Cost**: Dual-layer caching ensures automated governance costs pennies per review, making enterprise-wide rollout cost-neutral.

### Speaker Notes (Slide 5):
> *"Let's look at the hard numbers. Today, an Architecture Review Board requires approximately 16 hours of senior architect time—around $3,200 per review—and delays sprints by 2 to 3 weeks. ArchGuard completes the entire audit in 90 seconds for less than 5 cents in API compute.
> 
> With context caching, token consumption drops by over 80%. Instead of subjective spot-checks, ArchGuard systematically evaluates 176 Google Cloud criteria across all 6 pillars. That is a 99.3% reduction in turnaround time, giving engineering teams immediate feedback and a prioritized remediation roadmap."*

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
  │   OpenCode / Claude     │ │     GitHub Copilot      │     │  Cursor / Codex / Devin │ │  Restricted Workstation │
  ├─────────────────────────┤ ├─────────────────────────┤     ├─────────────────────────┤ ├─────────────────────────┤
  │ Run @waf-assess or      │ │ Connect as MCP tool;    │     │ Same skills and MCP     │ │ Zero-Docker Kùzu mode   │
  │ converse directly with  │ │ audit architecture docs │     │ server, written by      │ │ runs in-process without │
  │ agent in CLI terminal   │ │ in VS Code / IDE        │     │ apm install --target    │ │ admin or database setup │
  └─────────────────────────┘ └─────────────────────────┘     └─────────────────────────┘ └─────────────────────────┘
```

### Reusability Highlights:
- **Published to Capgemini Catalog**: Fully aligned with the APM specification (`apm.yml`, semantic tag `v1.0.0`) under the PSE capability.
- **Target Harness Versatility**: `apm install --target` deploys the same skills, agent, prompts, and MCP server to Claude Code, GitHub Copilot, OpenCode, Cursor, Codex, Windsurf, and Devin.
- **★ Zero-Docker Flexibility**: In restricted environments where Docker and database daemons are prohibited by policy, ArchGuard runs 100% in-process via embedded Kùzu.
- **Offline / Zero-Cost Mode**: Supports offline keyword-based assessment for air-gapped environments or CI/CD pre-commit hooks with zero LLM costs.

### Speaker Notes (Slide 6):
> *"ArchGuard was built for immediate adoption. It is packaged according to Capgemini's APM standard and installs with a single command: `apm install archguard-aga`.
> 
> Because we built a standard MCP server, engineers can invoke the `@waf-assess` skill inside OpenCode or Claude, query it from GitHub Copilot inside VS Code, or run it headlessly in CI/CD pipelines. And on locked-down laptops where Docker is prohibited, our embedded Kùzu backend runs self-contained without needing any local database setup."*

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
│    zero hallucination via verbatim quote verification, zero-Docker portability, and 1-2-3 roadmaps.     │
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
> - And for the **Community Favorite**, it is a developer-first tool with zero-Docker portability that helps every engineer pass their architecture review on the first try.
> 
> Thank you, and we welcome your questions!"*
