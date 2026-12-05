"""Shared test helpers: paths, sample documents, and profile loading."""

from pathlib import Path

from archguard.ingestion.html_document import ParsedDocument, parse_html
from archguard.scoring.profile import ScoringProfile, load_profile
from tests import ENGINE_DIR


PROJECT_ROOT = Path(__file__).resolve().parents[1]
APM_DIR = PROJECT_ROOT / ".apm"
# Bundled engine configuration: scoring profiles and the guardrail policy.
CONFIG_DIR = ENGINE_DIR / "archguard" / "config"
KG_REFERENCES = APM_DIR / "skills" / "waf-knowledge-graph" / "references"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLES = PROJECT_ROOT / "data" / "input-documents" / "samples"
TEST_PROFILE = FIXTURES / "test_profile.json"

SIMPLE_HTML = """
<html><head><title>Sample Architecture</title><script>var x = 1;</script></head>
<body>
  <nav>Home | About</nav>
  <h1 id="top">Sample Architecture</h1>
  <p>Intro paragraph. The system runs on Google Cloud.</p>
  <h2>Security</h2>
  <p>All data uses encryption with CMEK keys. Access follows least privilege.</p>
  <table><tr><th>Service</th><th>Use</th></tr><tr><td>Cloud KMS</td><td>Keys</td></tr></table>
  <h2>Reliability</h2>
  <img src="x.png" alt="Multi-region deployment diagram">
  <p>We run in a multi-region setup with automatic failover.</p>
</body></html>
"""


def load_test_profile() -> ScoringProfile:
    return load_profile(TEST_PROFILE)


def sample_document(name: str) -> ParsedDocument:
    path = SAMPLES / name
    return parse_html(path.read_text(encoding="utf-8"), source=name)


def simple_document() -> ParsedDocument:
    return parse_html(SIMPLE_HTML, source="simple.html")
