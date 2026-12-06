"""Structure of the APM package: apm.yml, skills, agent, prompts and the MCP server."""

import importlib
import io
import json
import re
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import yaml

from tests.helpers import APM_DIR, PROJECT_ROOT

SKILLS = ("waf-assess", "archguard-setup", "waf-knowledge-graph")
MCP_TOOLS = {
    "ingest_document",
    "list_scoring_profiles",
    "list_criteria_groups",
    "get_criteria",
    "score_document",
    "assess_group",
    "suggest_improvements",
}
_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*\Z")


def frontmatter(path):
    """Return the YAML frontmatter of a Markdown primitive."""
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise AssertionError(f"{path} has no YAML frontmatter")
    return yaml.safe_load(match.group(1))


class ApmArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = yaml.safe_load((PROJECT_ROOT / "apm.yml").read_text(encoding="utf-8"))

    def test_manifest(self) -> None:
        self.assertEqual(self.manifest["name"], "archguard-aga")
        self.assertRegex(str(self.manifest["version"]), r"^\d+\.\d+\.\d+$")
        for key in ("description", "author"):
            self.assertTrue(self.manifest.get(key), key)
        self.assertNotIn("adk", self.manifest.get("targets", []))

    def test_manifest_declares_the_mcp_server(self) -> None:
        servers = {server["name"]: server for server in self.manifest["dependencies"]["mcp"]}
        server = servers["archguard-aga"]
        self.assertEqual((server["registry"], server["transport"]), (False, "stdio"))
        self.assertEqual(server["args"], ["-m", "archguard.mcp_server"])
        # Secrets are passed as references, never as values.
        for name in ("NEO4J_PASSWORD", "GOOGLE_API_KEY"):
            self.assertEqual(server["env"][name], "${%s}" % name)
        reference = json.loads((APM_DIR / "mcp" / "mcp.json").read_text(encoding="utf-8"))
        manual = reference["mcpServers"]["archguard-aga"]
        self.assertEqual((manual["command"], manual["args"]), (server["command"], server["args"]))

    def test_skills_follow_the_skill_format(self) -> None:
        found = sorted(path.name for path in (APM_DIR / "skills").iterdir() if path.is_dir())
        self.assertEqual(found, sorted(SKILLS))
        for name in SKILLS:
            with self.subTest(skill=name):
                meta = frontmatter(APM_DIR / "skills" / name / "SKILL.md")
                self.assertEqual(meta["name"], name)
                self.assertRegex(meta["name"], _NAME)
                self.assertIn("Use when", meta["description"])

    def test_skill_files_referenced_by_the_skills_exist(self) -> None:
        skills = APM_DIR / "skills"
        for path in (
            "waf-assess/scripts/archguard/mcp_server.py",
            "waf-assess/scripts/archguard/config/guardrails.json",
            "waf-assess/scripts/archguard/config/scoring/waf_checklist_v1.json",
            "waf-assess/scripts/requirements.txt",
            "waf-assess/scripts/mcp_server.py",
            "waf-assess/scripts/run_assessment.py",
            "waf-assess/scripts/verify_evidence.py",
            "waf-assess/references/scoring-profiles.md",
            "waf-assess/references/report-format.md",
            "waf-assess/references/guardrails.md",
            "archguard-setup/scripts/setup_env.py",
            "archguard-setup/scripts/verify_setup.py",
            "archguard-setup/scripts/check_connection.py",
            "waf-knowledge-graph/scripts/extract_graph.py",
            "waf-knowledge-graph/scripts/load_graph.py",
            "waf-knowledge-graph/references/gcp_waf_toc.txt",
            "waf-knowledge-graph/references/kg-extraction-prompt.md",
        ):
            with self.subTest(path=path):
                self.assertTrue((skills / path).is_file())

    def test_agent_and_prompts_have_frontmatter(self) -> None:
        agent = frontmatter(APM_DIR / "agents" / "waf-assessor.agent.md")
        self.assertEqual(agent["name"], "waf-assessor")
        self.assertTrue(agent["description"])
        prompts = sorted((APM_DIR / "prompts").glob("*.prompt.md"))
        self.assertEqual([path.name for path in prompts],
                         ["assess-architecture.prompt.md", "waf-improvements.prompt.md"])
        for path in prompts:
            with self.subTest(prompt=path.name):
                self.assertTrue(frontmatter(path)["description"])

    def test_agent_refusal_matches_the_guardrail_policy(self) -> None:
        from tests.helpers import CONFIG_DIR

        refusal = json.loads((CONFIG_DIR / "guardrails.json").read_text(encoding="utf-8"))["topic_guard"]["refusal"]
        agent_text = " ".join((APM_DIR / "agents" / "waf-assessor.agent.md").read_text(encoding="utf-8").split())
        self.assertIn(refusal, agent_text)

    def test_mcp_server_protocol_handlers(self) -> None:
        server = importlib.import_module("archguard.mcp_server")
        init = server.handle_initialize(1, {})
        self.assertEqual(init["result"]["serverInfo"]["name"], "archguard-aga")
        tools = {tool["name"] for tool in server.handle_tools_list(2, {})["result"]["tools"]}
        self.assertEqual(tools, MCP_TOOLS)
        unknown = server.handle_tools_call(3, {"name": "nope", "arguments": {}})
        self.assertEqual(unknown["error"]["code"], -32601)

    def test_mcp_server_main_answers_json_rpc_lines(self) -> None:
        server = importlib.import_module("archguard.mcp_server")
        requests = "\n".join(json.dumps(message) for message in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ))
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(requests + "\n")), redirect_stdout(output):
            server.main()
        responses = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([response["id"] for response in responses], [1, 2])


if __name__ == "__main__":
    unittest.main()
