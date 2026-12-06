"""
Generator script for ArchGuard-AGA Hackathon Pitch Deck PowerPoint (.pptx).
Creates an executive 16:9 widescreen presentation with Capgemini ER&D branding.
Includes high-value features: Dual-Layer Caching, Configurable Profiles, Minimum Gate,
Hybrid Graph Backend (Neo4j + Zero-Docker Embedded Kùzu), and 168 Unit Tests.
Designed with clear, evaluator-friendly language demystifying technical terms.
"""

import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE

def create_deck(output_path="docs/presentation/ArchGuard_Pitch_Deck.pptx"):
    prs = Presentation()
    # Set 16:9 widescreen dimensions
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Color Palette
    C_NAVY = RGBColor(0, 45, 98)       # Capgemini Deep Blue
    C_BLUE = RGBColor(0, 112, 173)     # Capgemini Vibrant Blue
    C_CYAN = RGBColor(0, 163, 224)     # Capgemini Cyan
    C_SLATE = RGBColor(30, 41, 59)     # Dark Slate
    C_MUTED = RGBColor(100, 116, 139)  # Muted Grey
    C_WHITE = RGBColor(255, 255, 255)  # White
    C_CARD_BG = RGBColor(241, 245, 249)# Card Background
    C_GREEN = RGBColor(16, 185, 129)   # Emerald Green
    C_BORDER = RGBColor(203, 213, 225) # Border grey

    def add_header(slide, title_text, category_badge="GLOBAL AGENTIC ENGINEERING HACKATHON 2026"):
        txbox = slide.shapes.add_textbox(Inches(0.8), Inches(0.35), Inches(11.733), Inches(0.35))
        tf = txbox.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.text = category_badge.upper()
        p.font.size = Pt(11)
        p.font.bold = True
        p.font.color.rgb = C_BLUE

        txbox_t = slide.shapes.add_textbox(Inches(0.8), Inches(0.68), Inches(11.733), Inches(0.75))
        tf_t = txbox_t.text_frame
        tf_t.word_wrap = True
        tf_t.margin_left = tf_t.margin_top = tf_t.margin_right = tf_t.margin_bottom = 0
        p_t = tf_t.paragraphs[0]
        p_t.text = title_text
        p_t.font.size = Pt(23)
        p_t.font.bold = True
        p_t.font.color.rgb = C_NAVY

    def add_card(slide, left, top, width, height, bg_color=C_CARD_BG, border_color=C_BORDER):
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
        shape.fill.solid()
        shape.fill.fore_color.rgb = bg_color
        if border_color:
            shape.line.color.rgb = border_color
            shape.line.width = Pt(1)
        else:
            shape.line.fill.background()
        return shape

    # ==========================================
    # SLIDE 1: TITLE SLIDE
    # ==========================================
    s1 = prs.slides.add_slide(blank_layout)
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = C_NAVY
    bg.line.fill.background()

    tbox = s1.shapes.add_textbox(Inches(1.0), Inches(1.8), Inches(11.333), Inches(3.8))
    tf1 = tbox.text_frame
    tf1.word_wrap = True

    p0 = tf1.paragraphs[0]
    p0.text = "CAPGEMINI ER&D  |  GLOBAL AGENTIC ENGINEERING HACKATHON 2026"
    p0.font.size = Pt(14)
    p0.font.bold = True
    p0.font.color.rgb = C_CYAN
    p0.space_after = Pt(14)

    p1 = tf1.add_paragraph()
    p1.text = "ArchGuard-AGA"
    p1.font.size = Pt(44)
    p1.font.bold = True
    p1.font.color.rgb = C_WHITE
    p1.space_after = Pt(8)

    p2 = tf1.add_paragraph()
    p2.text = "Architecture Governance Agent"
    p2.font.size = Pt(28)
    p2.font.color.rgb = C_CYAN
    p2.space_after = Pt(20)

    p3 = tf1.add_paragraph()
    p3.text = "\"Ensuring every architecture—human-authored or AI-generated—meets enterprise standards before implementation.\""
    p3.font.size = Pt(16)
    p3.font.italic = True
    p3.font.color.rgb = RGBColor(226, 232, 240)
    p3.space_after = Pt(30)

    p4 = tf1.add_paragraph()
    p4.text = "Package: archguard-aga (APM)  |  Capability: PSE  |  Hybrid Knowledge Graph RAG (Neo4j + embedded Kuzu) | Dual Caching"
    p4.font.size = Pt(13)
    p4.font.bold = True
    p4.font.color.rgb = C_CYAN

    # ==========================================
    # SLIDE 2: THE PROBLEM & BUSINESS CHALLENGE
    # ==========================================
    s2 = prs.slides.add_slide(blank_layout)
    add_header(s2, "Why We Built ArchGuard: AI Acceleration vs. The Manual Review Bottleneck", category_badge="HOW WE BUILD ARCHGUARD")

    add_card(s2, Inches(0.8), Inches(1.7), Inches(3.6), Inches(5.3))
    tb = s2.shapes.add_textbox(Inches(1.0), Inches(1.85), Inches(3.2), Inches(4.9))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Accelerated Architecture Output"
    p.font.size = Pt(17)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(10)

    bullets1 = [
        ("Faster AI Drafting", "Developers and engineering teams use AI assistants to generate complex cloud architectures at a much faster pace."),
        ("Volume Surge Across Teams", "More architecture documents are being created than ever before, multiplying demand for design reviews across projects."),
        ("Hidden Architectural Drift", "Rapidly generated designs often introduce unvetted security vulnerabilities, runaway cloud costs, and reliability flaws.")
    ]
    for title, desc in bullets1:
        p = tf.add_paragraph()
        p.text = f"• {title}: "
        p.font.size = Pt(12)
        p.font.bold = True
        p.font.color.rgb = C_SLATE
        p.space_after = Pt(2)
        p_desc = tf.add_paragraph()
        p_desc.text = f"  {desc}"
        p_desc.font.size = Pt(11)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(8)

    add_card(s2, Inches(4.8), Inches(1.7), Inches(3.6), Inches(5.3))
    tb = s2.shapes.add_textbox(Inches(5.0), Inches(1.85), Inches(3.2), Inches(4.9))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Manual Review Process Delays"
    p.font.size = Pt(17)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(10)

    bullets2 = [
        ("~5 Days Review Latency", "Manual review processes through Architecture Review Boards (ARBs) delay project releases by around 5 working days per cycle."),
        ("16 Hours of Manual Work", "Auditing a single architecture blueprint requires around 16 hours of senior architect time to cross-reference best practices."),
        ("~16 Hours Reclaimed", "Automating compliance evaluations cuts review time from 16 senior hours to under 2 minutes, reclaiming critical engineering capacity."),
        ("Inconsistent Spot-Checks", "Reviewer fatigue under deadline pressure leads to subjective spot-checks, allowing defects into production.")
    ]
    for title, desc in bullets2:
        p = tf.add_paragraph()
        p.text = f"• {title}: "
        p.font.size = Pt(12)
        p.font.bold = True
        p.font.color.rgb = C_SLATE
        p.space_after = Pt(2)
        p_desc = tf.add_paragraph()
        p_desc.text = f"  {desc}"
        p_desc.font.size = Pt(11)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(8)

    add_card(s2, Inches(8.8), Inches(1.7), Inches(3.7), Inches(5.3))
    tb = s2.shapes.add_textbox(Inches(9.0), Inches(1.85), Inches(3.3), Inches(4.9))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Regulatory & Operational Risks"
    p.font.size = Pt(17)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(10)

    bullets3 = [
        ("Strict Operational Laws", "Financial and enterprise regulations require organizations to prove that their cloud systems are resilient and well-governed before launch."),
        ("Mandatory AI Transparency", "Emerging AI safety rules demand verifiable, documented audit trails for all artificial intelligence and data systems."),
        ("Skipping Review = Outages", "Under sprint deadlines, teams skip slow manual reviews, leading to costly security breaches, data leaks, and production downtime."),
        ("Compounding Technical Debt", "Unchecked shortcuts in initial architecture blueprints compound into massive rewrite and remediation costs later.")
    ]
    for title, desc in bullets3:
        p = tf.add_paragraph()
        p.text = f"• {title}: "
        p.font.size = Pt(12)
        p.font.bold = True
        p.font.color.rgb = C_SLATE
        p.space_after = Pt(2)
        p_desc = tf.add_paragraph()
        p_desc.text = f"  {desc}"
        p_desc.font.size = Pt(11)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(8)

    # ==========================================
    # SLIDE 3: THE SOLUTION - HYBRID GRAPHRAG & CONFIGURABLE PROFILES
    # ==========================================
    s3 = prs.slides.add_slide(blank_layout)
    add_header(s3, "ArchGuard-AGA: Hybrid Knowledge Graph & Smart Governance Engine")

    # Column Left: Core Capabilities (Cards)
    add_card(s3, Inches(0.8), Inches(1.6), Inches(5.6), Inches(2.6))
    tb = s3.shapes.add_textbox(Inches(1.0), Inches(1.75), Inches(5.2), Inches(2.3))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Hybrid Graph Backend (Neo4j + Zero-Docker Kùzu)"
    p.font.size = Pt(15.5)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(4)
    p2 = tf.add_paragraph()
    p2.text = (
        "• Knowledge Graph AI (1,083 nodes & 1,713 relationships) dynamically mapping WAF pillars, principles, concrete recommendations, and GCP services.\n"
        "• ★ Zero-Docker Flexibility: Connects to enterprise Neo4j, or runs completely in-process using embedded Kùzu (like SQLite) with zero Docker or server setup.\n"
        "• Multimodal Blueprint Ingestion: Understands written design specs as well as architecture diagram metadata (captions, tables, and alt-text)."
    )
    p2.font.size = Pt(10.5)
    p2.font.color.rgb = C_SLATE

    # Card Left-Bottom: Configurable Profiles (FEATURE TO HIGHLIGHT)
    add_card(s3, Inches(0.8), Inches(4.35), Inches(5.6), Inches(2.75))
    tb = s3.shapes.add_textbox(Inches(1.0), Inches(4.5), Inches(5.2), Inches(2.5))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "★ Configurable Policy Profiles (Zero Code Changes)"
    p.font.size = Pt(15.5)
    p.font.bold = True
    p.font.color.rgb = C_BLUE
    p.space_after = Pt(4)

    profile_points = [
        ("Business Policy in JSON", "Scoring profiles in archguard/config/scoring/ define criteria queries, rubric levels, and weights without programming."),
        ("Profile Inheritance ('extends')", "Teams inherit baseline profiles and customize rules for Banking, Retail, or Healthcare in 5 lines."),
        ("Auditable Fingerprints", "Every assessment stamps profile_id, profile_hash, graph_version, and model for strict regulatory audit compliance.")
    ]
    for title, desc in profile_points:
        p = tf.add_paragraph()
        p.text = f"✔ {title}: "
        p.font.size = Pt(11)
        p.font.bold = True
        p.font.color.rgb = C_SLATE
        p_desc = tf.add_paragraph()
        p_desc.text = f"   {desc}"
        p_desc.font.size = Pt(10.5)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(3)

    # Column Right: Architecture Pipeline & Minimum Gate Scoring
    add_card(s3, Inches(6.8), Inches(1.6), Inches(5.7), Inches(5.5))
    tb = s3.shapes.add_textbox(Inches(7.0), Inches(1.75), Inches(5.3), Inches(5.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Automated Evaluation Pipeline & Safety Gates"
    p.font.size = Pt(16.5)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(10)

    pipeline_steps = [
        ("1. Blueprint Ingestion & Graph Mapping", "Architecture document is hashed and parsed; criteria are dynamically extracted from Neo4j or embedded Kùzu."),
        ("2. Checklist Evaluation via Gemini 2.5", "Evaluates design against 176+ checklist items; structured JSON output eliminates unreliable LLM responses."),
        ("3. Zero-Trust Evidence Verification", "Every positive finding must cite an exact verbatim quote; ungrounded claims are automatically dropped in code."),
        ("4. ★ 'Minimum Gate' Algorithm (No Grade Averaging)", "Solves compensatory bias: if a critical pillar (e.g. Security) fails, the overall score is strictly capped—preventing high Cost or Sustainability scores from hiding security vulnerabilities."),
        ("5. Prioritized Remediation Roadmap", "Missing areas are mathematically ranked by severity and business impact for immediate engineering sprint action.")
    ]
    for step, desc in pipeline_steps:
        p = tf.add_paragraph()
        p.text = f"{step}"
        p.font.size = Pt(11.5)
        p.font.bold = True
        p.font.color.rgb = C_BLUE
        p.space_after = Pt(1)
        p_desc = tf.add_paragraph()
        p_desc.text = f"{desc}"
        p_desc.font.size = Pt(10.5)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(5)

    # ==========================================
    # SLIDE 4: ZERO-TRUST SAFETY, CACHING & THE AGENTIC HARNESS
    # ==========================================
    s4 = prs.slides.add_slide(blank_layout)
    add_header(s4, "Enterprise Safety: Zero-Trust Evidence & Dual-Layer Cost Caching")

    # Card 1: Zero-Trust Evidence & Guardrails
    add_card(s4, Inches(0.8), Inches(1.6), Inches(5.6), Inches(5.5))
    tb = s4.shapes.add_textbox(Inches(1.0), Inches(1.75), Inches(5.2), Inches(5.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Zero-Trust Evidence & Deterministic Guardrails"
    p.font.size = Pt(16)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(8)

    zt_points = [
        ("Verbatim Quote Fact-Check", "AI cannot guess compliance. Every finding must cite an exact word-for-word quote from the architecture document, verified by code."),
        ("Anti-Hallucination Cap", "If claimed evidence does not exist in the source document, the finding is discarded and the rating capped at 'Mentioned' (Level 1)."),
        ("Deterministic Python Math", "Scores, weights (Security = 1.5x), and minimum gates are computed in Python code, never by the LLM."),
        ("Fast Platform Guardrails", "Fast pattern checks reject non-Google Cloud blueprints (AWS) in 0ms without wasting expensive LLM calls."),
        ("168 Automated Unit Tests", "Comprehensive test suite runs in 1.5s with zero external database dependencies, ensuring enterprise production stability.")
    ]
    for title, desc in zt_points:
        p = tf.add_paragraph()
        p.text = f"✔ {title}: "
        p.font.size = Pt(11.5)
        p.font.bold = True
        p.font.color.rgb = C_SLATE
        p.space_after = Pt(1)
        p_desc = tf.add_paragraph()
        p_desc.text = f"   {desc}"
        p_desc.font.size = Pt(10.5)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(5)

    # Card 2: Dual-Layer Caching & The 5-Part Harness (FEATURE TO HIGHLIGHT)
    add_card(s4, Inches(6.8), Inches(1.6), Inches(5.7), Inches(5.5))
    tb = s4.shapes.add_textbox(Inches(7.0), Inches(1.75), Inches(5.3), Inches(5.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "★ Dual-Layer Smart Caching & The Agentic Suite"
    p.font.size = Pt(16)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(8)

    caching_points = [
        ("Gemini Context Caching (Smart AI Memory)", "Large architecture blueprints (10k-50k tokens) are cached once in Gemini memory and shared across all parallel evaluations—slashing token costs by 80%+."),
        ("In-Memory Report Caching (store.py)", "Reports are cached by document ID and profile hash. Follow-up conversational agent turns and Q&A cost $0 in LLM calls and return with 0ms latency."),
        ("Primary Reusable Skill (@waf-assess)", "Encapsulates procedural review knowledge for Claude Code, OpenCode, and CLI."),
        ("Universal MCP Server", "Native Model Context Protocol stdio server exposes 7 governance tools to any AI assistant (Claude, Copilot, Cursor)."),
        ("Zero-Docker Embedded Execution", "Built-in Kùzu graph database runs completely in-process for locked-down laptops or air-gapped CI/CD build checks.")
    ]
    for title, desc in caching_points:
        p = tf.add_paragraph()
        p.text = f"★ {title}:"
        p.font.size = Pt(11.5)
        p.font.bold = True
        p.font.color.rgb = C_BLUE
        p.space_after = Pt(1)
        p_desc = tf.add_paragraph()
        p_desc.text = f"   {desc}"
        p_desc.font.size = Pt(10.5)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(5)

    # ==========================================
    # SLIDE 5: DEMONSTRATED BUSINESS & ROI IMPACT
    # ==========================================
    s5 = prs.slides.add_slide(blank_layout)
    add_header(s5, "Demonstrated Impact: Quantifiable Velocity, Cost & Quality Gains")

    metrics = [
        ("Review Velocity", "14 - 21 Days", "90 Seconds", "> 99% Faster", C_GREEN),
        ("Engineering Cost", "$3,200 (16 hrs)", "$0.04 (API Cost)", "> 99.9% Savings", C_GREEN),
        ("Token Efficiency", "Uncached Repeated Input", "Context Caching", "80%+ Cost Saved", C_GREEN),
        ("Review Coverage", "Spot-Checks", "100% (176 items)", "Complete Audit", C_BLUE),
    ]

    left_start = Inches(0.8)
    col_width = Inches(2.7)
    gap = Inches(0.3)

    for i, (metric, before, after, gain, badge_color) in enumerate(metrics):
        cur_left = left_start + i * (col_width + gap)
        add_card(s5, cur_left, Inches(1.7), col_width, Inches(3.4))

        tb = s5.shapes.add_textbox(cur_left + Inches(0.15), Inches(1.85), col_width - Inches(0.3), Inches(3.1))
        tf = tb.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = metric.upper()
        p.font.size = Pt(11.5)
        p.font.bold = True
        p.font.color.rgb = C_MUTED
        p.space_after = Pt(6)

        p_gain = tf.add_paragraph()
        p_gain.text = gain
        p_gain.font.size = Pt(20)
        p_gain.font.bold = True
        p_gain.font.color.rgb = badge_color
        p_gain.space_after = Pt(12)

        p_b = tf.add_paragraph()
        p_b.text = f"Before: {before}"
        p_b.font.size = Pt(10.5)
        p_b.font.color.rgb = C_SLATE
        p_b.space_after = Pt(4)

        p_a = tf.add_paragraph()
        p_a.text = f"ArchGuard: {after}"
        p_a.font.size = Pt(10.5)
        p_a.font.bold = True
        p_a.font.color.rgb = C_NAVY

    # Bottom Banner: Enterprise Value
    add_card(s5, Inches(0.8), Inches(5.35), Inches(11.733), Inches(1.65), bg_color=C_NAVY, border_color=None)
    tb = s5.shapes.add_textbox(Inches(1.1), Inches(5.48), Inches(11.133), Inches(1.4))
    tf = tb.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = "Enterprise Business Value Delivered:"
    p.font.size = Pt(14.5)
    p.font.bold = True
    p.font.color.rgb = C_CYAN
    p.space_after = Pt(4)

    p2 = tf.add_paragraph()
    p2.text = (
        "• Unblocks software delivery by shifting architecture governance directly into developer sprint cycles.\n"
        "• Eliminates unvetted AI architectural drift before production, avoiding multimillion-dollar outages.\n"
        "• Dual-layer caching slashes token consumption by 80%+, making enterprise-wide deployment cost-neutral."
    )
    p2.font.size = Pt(11.5)
    p2.font.color.rgb = C_WHITE

    # ==========================================
    # SLIDE 6: CONSUMPTION & REUSABILITY
    # ==========================================
    s6 = prs.slides.add_slide(blank_layout)
    add_header(s6, "Frictionless Adoption: Reusable Across Developer Assistants")

    add_card(s6, Inches(0.8), Inches(1.7), Inches(5.6), Inches(5.2))
    tb = s6.shapes.add_textbox(Inches(1.0), Inches(1.9), Inches(5.2), Inches(4.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Published APM Package Standard"
    p.font.size = Pt(17.5)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(12)

    apm_points = [
        ("Capgemini Artifacts Repository", "Published under PSE capability (Products & Systems Engineering) as an enterprise-grade AI package."),
        ("One-Line 1-Click Install", "apm install https://assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git (like an App Store for AI tools)."),
        ("Semantic Versioning", "Strict v1.0.0 git tag alignment with apm.yml package manifest for deterministic CI/CD."),
        ("Universal MCP Standard", "Native Model Context Protocol stdio server connects to Claude, Copilot, Cursor, and OpenCode without extra plugins.")
    ]
    for title, desc in apm_points:
        p = tf.add_paragraph()
        p.text = f"★ {title}"
        p.font.size = Pt(12.5)
        p.font.bold = True
        p.font.color.rgb = C_BLUE
        p.space_after = Pt(2)
        p_desc = tf.add_paragraph()
        p_desc.text = f"{desc}"
        p_desc.font.size = Pt(11)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(8)

    add_card(s6, Inches(6.8), Inches(1.7), Inches(5.7), Inches(5.2))
    tb = s6.shapes.add_textbox(Inches(7.0), Inches(1.9), Inches(5.3), Inches(4.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Where Developers Use ArchGuard"
    p.font.size = Pt(17.5)
    p.font.bold = True
    p.font.color.rgb = C_NAVY
    p.space_after = Pt(12)

    targets = [
        ("Claude Code & OpenCode", "Invoke @waf-assess or converse directly with the architecture agent in the developer terminal."),
        ("GitHub Copilot & Cursor", "Connect as an MCP service to review architecture documents directly inside VS Code / JetBrains."),
        ("★ Restricted Workstations", "Zero-Docker embedded Kùzu backend runs completely in-process on locked-down developer laptops."),
        ("Automated CI/CD Quality Gates", "Run .venv/bin/python -m archguard.scoring.cli <doc.html> in build pipelines for automatic pass/fail checks.")
    ]
    for target, desc in targets:
        p = tf.add_paragraph()
        p.text = f"✔ {target}"
        p.font.size = Pt(12.5)
        p.font.bold = True
        p.font.color.rgb = C_SLATE
        p.space_after = Pt(2)
        p_desc = tf.add_paragraph()
        p_desc.text = f"{desc}"
        p_desc.font.size = Pt(11)
        p_desc.font.color.rgb = C_MUTED
        p_desc.space_after = Pt(8)

    # ==========================================
    # SLIDE 7: CATEGORY PITCH & CONCLUSION
    # ==========================================
    s7 = prs.slides.add_slide(blank_layout)
    add_header(s7, "Why ArchGuard-AGA Wins Across Hackathon Categories")

    cat_cards = [
        ("BEST BUSINESS CHALLENGE", "Solves the #1 enterprise software delivery bottleneck—Architecture Review Boards. Replaces 16 manual review hours ($3,200) with a 90-second automated gate ($0.04), saving thousands of architect hours annually across accounts.", C_NAVY),
        ("BEST INDUSTRY SOLUTION", "Pluggable domain perspectives for Banking & FSI compliance (DORA, PCI-DSS) and Enterprise AI Governance (EU AI Act). Enforces regulatory resilience that generic LLMs fail to evaluate.", C_BLUE),
        ("COMMUNITY FAVORITES", "The companion every engineer wants before facing an architecture review: 1-click install, zero hallucination via verbatim quote verification, zero-Docker portability, and 1-2-3 remediation roadmaps.", C_CYAN)
    ]

    top_pos = Inches(1.7)
    card_h = Inches(1.5)
    gap_y = Inches(0.2)

    for i, (cat_title, cat_desc, bar_color) in enumerate(cat_cards):
        y = top_pos + i * (card_h + gap_y)
        add_card(s7, Inches(0.8), y, Inches(11.733), card_h)

        stripe = s7.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), y, Inches(0.2), card_h)
        stripe.fill.solid()
        stripe.fill.fore_color.rgb = bar_color
        stripe.line.fill.background()

        tb = s7.shapes.add_textbox(Inches(1.2), y + Inches(0.12), Inches(11.1), card_h - Inches(0.24))
        tf = tb.text_frame
        tf.word_wrap = True

        p = tf.paragraphs[0]
        p.text = f"🏆 {cat_title}"
        p.font.size = Pt(14)
        p.font.bold = True
        p.font.color.rgb = C_NAVY
        p.space_after = Pt(4)

        p2 = tf.add_paragraph()
        p2.text = cat_desc
        p2.font.size = Pt(11.5)
        p2.font.color.rgb = C_SLATE

    add_card(s7, Inches(0.8), Inches(5.6), Inches(11.733), Inches(1.35), bg_color=C_NAVY, border_color=None)
    tb = s7.shapes.add_textbox(Inches(1.1), Inches(5.72), Inches(11.133), Inches(1.1))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Try ArchGuard-AGA Today in the Capgemini Artifacts Repository"
    p.font.size = Pt(15.5)
    p.font.bold = True
    p.font.color.rgb = C_CYAN
    p.space_after = Pt(4)
    p2 = tf.add_paragraph()
    p2.text = "Repository: assets.engine.capgemini.com/engine_pkuma125/archguard-aga.git  |  apm install archguard-aga\nTransforming enterprise architecture governance from a bottleneck into an agile engineering accelerator."
    p2.font.size = Pt(11.5)
    p2.font.color.rgb = C_WHITE

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    prs.save(output_path)
    print(f"Successfully generated PowerPoint presentation at: {output_path}")

    # Generate PDF version in the same directory
    import subprocess
    import shutil
    libreoffice_cmd = shutil.which("soffice") or shutil.which("libreoffice")
    if libreoffice_cmd:
        out_dir = os.path.dirname(output_path)
        try:
            subprocess.run([libreoffice_cmd, "--headless", "--convert-to", "pdf", "--outdir", out_dir, output_path], check=True)
            pdf_path = os.path.splitext(output_path)[0] + ".pdf"
            print(f"Successfully generated PDF presentation at: {pdf_path}")
        except Exception as e:
            print(f"Warning: Could not convert PPTX to PDF: {e}")
    else:
        print("Note: LibreOffice not found, skipping PDF generation.")

if __name__ == "__main__":
    create_deck()
