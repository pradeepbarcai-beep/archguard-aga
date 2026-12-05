# ArchGuard Improvement Plan Synthesis Prompt

This prompt guides synthesis of a structured, ordered architectural remediation roadmap based on scoring results and ranked recommendations.

> Reference copy for reviewers. The engine builds the prompt in code: `synthesize_improvement_plan` in `scripts/archguard/scoring/recommendations.py` (runs only when a profile sets `synthesize_plan` and `ARCHGUARD_SYNTHESIS_MODEL` is set). If they differ, the code is authoritative.

## System Prompt & Context
```
Write a prioritised improvement plan for this architecture based on the Google Cloud Well-Architected Framework assessment below.

Document: {title}
Overall alignment score: {overall_score}
- Operational Excellence: {score} ({level})
- Security, Privacy, and Compliance: {score} ({level})
- Reliability: {score} ({level})
- Cost Optimization: {score} ({level})
- Performance Optimization: {score} ({level})
- Sustainability: {score} ({level})

Ranked recommendations:
- [high] Define SLOs and SLAs: Establish SLOs for critical user journeys using Cloud Monitoring.
- [medium] Automate database failover: Configure Cloud SQL cross-region read replicas.
```

## Schema
```json
{
  "type": "object",
  "properties": {
    "summary": { "type": "string", "description": "High-level summary of architectural posture and required upgrades" },
    "steps": {
      "type": "array",
      "items": { "type": "string" },
      "description": "Chronological, actionable remediation actions"
    }
  },
  "required": ["summary", "steps"]
}
```
