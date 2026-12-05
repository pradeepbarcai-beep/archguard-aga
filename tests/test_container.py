"""Tests for the local Neo4j Docker container check."""

import json
import subprocess
import unittest
from unittest.mock import patch

from archguard.config.settings import Settings
from archguard.graph import container


def make_settings(uri: str = "bolt://localhost:7687", skip: bool = False) -> Settings:
    return Settings(
        neo4j_uri=uri,
        neo4j_username="neo4j",
        neo4j_password="password",
        neo4j_database="neo4j",
        skip_docker_check=skip,
    )


def completed(stdout: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")


class EnsureNeo4jContainerTests(unittest.TestCase):
    def setUp(self) -> None:
        which = patch.object(container.shutil, "which", return_value="/usr/bin/docker")
        run = patch.object(container.subprocess, "run")
        self.which = which.start()
        self.run = run.start()
        self.addCleanup(patch.stopall)

    def commands(self) -> list:
        return [call.args[0] for call in self.run.call_args_list]

    def test_skip_flag_bypasses_docker(self) -> None:
        self.assertFalse(container.ensure_neo4j_container(make_settings(skip=True)))
        self.run.assert_not_called()

    def test_remote_host_bypasses_docker(self) -> None:
        settings = make_settings(uri="neo4j+s://db.example.com:7687")
        self.assertFalse(container.ensure_neo4j_container(settings))
        self.run.assert_not_called()

    def test_missing_docker_binary_raises(self) -> None:
        self.which.return_value = None
        with self.assertRaisesRegex(RuntimeError, "not installed"):
            container.ensure_neo4j_container(make_settings())

    def test_unreachable_daemon_raises(self) -> None:
        self.run.side_effect = subprocess.CalledProcessError(
            1, ["docker", "info"], stderr="Cannot connect to the Docker daemon"
        )
        with self.assertRaisesRegex(RuntimeError, "daemon is not reachable"):
            container.ensure_neo4j_container(make_settings())

    def test_healthy_container_is_left_alone(self) -> None:
        status = json.dumps({"State": "running", "Health": "healthy"})
        self.run.side_effect = [completed("29.0"), completed(status)]

        self.assertTrue(container.ensure_neo4j_container(make_settings()))

        self.assertFalse(any("up" in command for command in self.commands()))

    def test_stopped_container_is_started_and_awaited(self) -> None:
        status = json.dumps({"State": "exited", "Health": ""})
        self.run.side_effect = [completed("29.0"), completed(status), completed()]

        self.assertTrue(container.ensure_neo4j_container(make_settings()))

        up_command = self.commands()[-1]
        self.assertEqual(up_command[:2], ["docker", "compose"])
        self.assertIn("up", up_command)
        self.assertIn("--wait", up_command)
        self.assertEqual(up_command[-1], "neo4j")

    def test_missing_container_is_started(self) -> None:
        self.run.side_effect = [completed("29.0"), completed(""), completed()]

        self.assertTrue(container.ensure_neo4j_container(make_settings()))

        self.assertIn("up", self.commands()[-1])

    def test_failed_start_raises_with_logs_hint(self) -> None:
        self.run.side_effect = [
            completed("29.0"),
            completed(""),
            subprocess.CalledProcessError(1, ["docker"], stderr="boom"),
        ]
        with self.assertRaisesRegex(RuntimeError, "docker compose logs neo4j"):
            container.ensure_neo4j_container(make_settings())


if __name__ == "__main__":
    unittest.main()
