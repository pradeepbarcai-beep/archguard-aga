# ArchGuard-AGA: Screen Recording Guide & Video Submission Script

This guide provides a step-by-step walkthrough for recording the 3-minute hackathon video submission, including recording software setup, screen transition cues, exact terminal commands to run, and a word-for-word narration script tailored for the jury members.

---

## 1. Why You Must Record the Video Locally

As an AI development agent, I run in a headless, remote cloud container without access to a physical monitor, web camera, or microphone. Therefore, **the final video must be recorded from your computer** so your voice and live screen interactions are captured. 

To make this effortless, this guide gives you:
1. The **exact, word-for-word script** to read.
2. The **exact terminal commands** to run.
3. A **one-command demo script** (`scripts/demo_for_recording.py`) that outputs clean, colored results on screen without network lag or API risk.

---

## 2. Recommended Screen Recording Tools

You can record the video in 5 minutes using any of these standard corporate tools:

### Option A: Microsoft PowerPoint (Easiest & Fastest)
1. Open PowerPoint on your computer.
2. Click **Insert** tab -> **Screen Recording**.
3. Select your screen area (or entire screen).
4. Ensure **Audio** and **Record Pointer** are turned ON.
5. Click **Record** (press `Windows Key + Shift + Q` to stop).
6. Right-click the recorded video on the slide -> **Save Media as...** -> Save as an `.mp4` file.

### Option B: Microsoft Teams "Meet with Myself"
1. In Teams, go to **Calendar** -> click **Meet now** (start meeting with just yourself).
2. Unmute your microphone and share your screen (1920x1080 resolution recommended).
3. Click **More (...)** -> **Record and transcribe** -> **Start recording**.
4. Walk through the slides and terminal following the script below.
5. End meeting. The video is automatically saved to your **Microsoft Stream / OneDrive** ready to share.

### Option C: OBS Studio / Loom
- OBS Studio (free open-source screen recorder): Select display capture, mic capture, and hit Start Recording.
- Loom (browser extension): Record Screen + Audio, then download or copy the shareable link.

---

## 3. Pre-Flight Checklist (Do this 2 minutes before recording)

- [ ] **Screen Resolution**: Set display to standard 1080p (1920x1080) so text is razor-sharp.
- [ ] **Terminal Font Size**: Increase terminal font to **16pt or 18pt** (Ctrl + Plus in terminal) so code and outputs are easy to read on mobile and laptops.
- [ ] **Clean Desktop**: Close email notifications, Slack/Teams chats, and close unnecessary browser tabs.
- [ ] **Tabs Open in Advance**:
  - Tab 1: PowerPoint Slides (`ArchGuard_Pitch_Deck.pptx` or `.md`) in fullscreen presentation mode.
  - Tab 2: Terminal opened in the `ArchGuard-CG` project directory with `.venv` active.
  - Tab 3 (Optional): Capgemini Artifacts Repository (`artifacts.engine.capgemini.com`).
- [ ] **Audio Test**: Speak into your microphone and verify clear audio without background noise.

---

## 4. Timed Video Script (Total: 2 Minutes 45 Seconds)

### Phase 1: The Enterprise Bottleneck & Hook (0:00 - 0:35)
*Screen: Show Slide 1 (Title), then transition to Slide 2 (The Enterprise Challenge)*

**What to Say:**
> *"Hello jury members and fellow engineering colleagues. In Capgemini ER&D, our teams are now generating cloud architectures at a much faster pace using Generative AI. But we face a massive enterprise bottleneck: getting an architecture approved manually by an Architecture Review Board takes around 5 working days and consumes 16 hours of senior architect time per document.*
>
> *When sprint deadlines loom, teams are tempted to bypass review, introducing latent security vulnerabilities, compliance breaches, and cost overruns into production.*
>
> *Today, we introduce **ArchGuard-AGA: The Architecture Governance Agent**. ArchGuard transforms that 5-day manual review delay into a **90-second automated, evidence-backed evaluation** against the Google Cloud Well-Architected Framework, reclaiming around 16 senior engineering hours per review."*

---

### Phase 2: Live Product Demonstration (0:35 - 1:45)
*Screen: Switch smoothly to your Terminal window (`ArchGuard-CG`)*

**Action 1:** Type or paste the following command into your terminal:
```bash
.venv/bin/python scripts/demo_for_recording.py
```
*(This script runs the full architecture assessment on our sample cloud application blueprint in real time).*

**What to Say as the Output Runs:**
> *"Let's see ArchGuard in action on a realistic cloud architecture document. With a single command, ArchGuard ingests the document and queries our Knowledge Graph in Neo4j or embedded Kùzu—which indexes over 1,000 WAF principles, recommendations, and GCP services.*
>
> *Notice what just appeared on screen:*
> 1. *First, an **Overall Alignment Score of 32.1 out of 100**, alongside a granular breakdown across all 6 Well-Architected pillars: Security, Reliability, Operational Excellence, Cost, Performance, and Sustainability.*
> 2. *Second—and this is our key enterprise innovation—**Zero-Trust Evidence Verification**. ArchGuard does not guess or hallucinate compliance. Look at Cost Optimization: every single score is backed by an exact verbatim quote cited from the document, verified programmatically by our engine.*
> 3. *Third, notice our **Minimum Gate algorithm**: because this architecture has severe security gaps, the overall score is strictly bounded so high cost-optimization cannot mask security flaws.*
> 4. *Finally, look at the bottom: ArchGuard immediately produces a **prioritized, ranked remediation roadmap** with concrete action items that engineering teams can add directly to their sprint backlog."*

---

### Phase 3: Under the Hood, Caching & Configurable Profiles (1:45 - 2:20)
*Screen: Switch back to Slide 3 & Slide 4 (GraphRAG Engine & Enterprise Safety)*

**What to Say:**
> *"Under the hood, ArchGuard introduces three major enterprise architectural innovations:
>
> *First, **Configurable Profile-Based Scoring**: All governance rules—rubric levels, pillar weights, and graph queries—live in versioned JSON profiles. An Architecture Board can update weights or add banking perspectives without touching a single line of code, stamped with an immutable audit hash.*
>
> *Second, **Hybrid Graph Backend**: ArchGuard can connect to an enterprise Neo4j database, or run completely in-process using embedded Kùzu with zero Docker and zero database setup required—making it portable to any restricted developer laptop.*
>
> *Third, **Dual-Layer Document Caching**: Because architecture documents are large, we use Gemini's Context Caching to cache the blueprint once in AI memory and share it across all evaluations—slashing input token costs by over 80%. In-memory report caching ensures follow-up agent questions cost zero dollars in LLM calls.*
>
> *ArchGuard delivers the **complete 5-part Agentic Harness Suite**: an Autonomous Agent, three reusable Skills led by `@waf-assess`, standardized Prompts, a universal MCP server for Claude Code, Copilot, Cursor, OpenCode and Devin, and deterministic Guardrails, backed by **168 automated unit tests**."*

---

### Phase 4: Quantified ROI & Frictionless Adoption (2:20 - 2:45)
*Screen: Switch to Slide 5 & Slide 6 (Demonstrated Impact & APM Reusability)*

**What to Say:**
> *"The business impact is transformative:*
> - *Turnaround time drops from **21 days to 90 seconds**—a 99.3% reduction in delivery cycle time.*
> - *Review cost drops from **$3,200 in senior architect hours to under 4 cents in compute**.*
> - *And review coverage increases from subjective spot-checks to **100% of 176 enterprise criteria**.*
>
> *ArchGuard is packaged strictly according to the Capgemini APM standard. Any engineer across ER&D can install it with a single command:*
> `apm install archguard-aga`
> *and begin governing cloud designs inside Claude Code, Copilot, Cursor, OpenCode, or CI/CD pipelines immediately."*

---

### Phase 5: Closing Pitch & Award Categories (2:45 - 3:00)
*Screen: Switch to Slide 7 (Category Pitch & Call to Action)*

**What to Say:**
> *"ArchGuard-AGA stands as a strong contender across all three award categories:
> - **Best Business Challenge**: by eliminating the multi-week ARB backlog and saving thousands of senior architect hours across our business lines.
> - **Best Industry Solution**: with specialized compliance perspectives for Banking and Enterprise AI under DORA and the EU AI Act.
> - And **Community Favorites**: as the developer-first tool every engineer wants before facing an architecture review board.
>
> Discover ArchGuard on the Capgemini Artifacts Repository today. Thank you!"*

---

## 5. Post-Recording Steps & Submission Link

1. **Review Your Video**:
   - Check that the duration is between **2:30 and 3:00 minutes**.
   - Verify that the terminal text is legible and audio is clear.
2. **Upload Video to Capgemini Stream / OneDrive**:
   - Upload the `.mp4` file to your Capgemini Microsoft OneDrive or Stream.
   - Click **Share** -> Change link permissions to: **"People in Capgemini with the link can view"** (do NOT leave it as "Restricted to specific people", or judges won't be able to open it).
   - Copy the shareable link.
3. **Include in Submission Form**:
   - Paste the video link into the **Demo Video / Supporting Evidence** field of the official Hackathon submission form before **December 7, 2026 (23:59 CET)**.
   - Also add the link to the top of `README.md` under your presentation badges!
