"""Ensure the local Neo4j Docker container is running before connecting."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional, Sequence
from urllib.parse import urlsplit

from archguard.config.settings import Settings, settings, workspace_dir, workspace_path


COMPOSE_FILE_VARIABLE = "ARCHGUARD_COMPOSE_FILE"
SERVICE_NAME = "neo4j"
SKIP_ENV_VARIABLE = "ARCHGUARD_SKIP_DOCKER_CHECK"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_STARTUP_TIMEOUT_SECONDS = 300


def ensure_neo4j_container(active_settings: Settings = settings) -> bool:
    """Start the compose Neo4j service if needed; return True if Docker was checked."""
    if active_settings.skip_docker_check:
        return False
    if urlsplit(active_settings.neo4j_uri).hostname not in _LOCAL_HOSTS:
        return False

    if shutil.which("docker") is None:
        raise RuntimeError(
            "Docker is not installed or not on PATH. Install Docker, or set "
            f"{SKIP_ENV_VARIABLE}=1 to use an externally managed Neo4j."
        )
    try:
        _run(["docker", "info", "--format", "{{.ServerVersion}}"])
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            "The Docker daemon is not reachable. Start Docker and check that "
            f"this user may access it.\n{error.stderr.strip()}"
        ) from error

    if _service_is_healthy():
        return True

    try:
        _run(
            _compose("up", "--detach", "--build", "--wait", SERVICE_NAME),
            timeout=_STARTUP_TIMEOUT_SECONDS,
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            "Failed to start the Neo4j container. Inspect it with "
            f"'docker compose logs {SERVICE_NAME}'.\n{error.stderr.strip()}"
        ) from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            f"Neo4j container did not become healthy within "
            f"{_STARTUP_TIMEOUT_SECONDS} seconds."
        ) from error
    return True


def _service_is_healthy() -> bool:
    output = _run(_compose("ps", "--format", "json", SERVICE_NAME)).stdout.strip()
    containers = []
    for line in output.splitlines():
        parsed = json.loads(line)
        containers.extend(parsed if isinstance(parsed, list) else [parsed])
    return any(
        container.get("State") == "running"
        and container.get("Health") in ("healthy", "")
        for container in containers
    )


def _compose(*arguments: str) -> List[str]:
    return ["docker", "compose", "--file", str(compose_file()), *arguments]


def compose_file() -> Path:
    """``ARCHGUARD_COMPOSE_FILE`` if set, otherwise ``docker-compose.yml`` in the workspace."""
    configured = os.environ.get(COMPOSE_FILE_VARIABLE, "").strip()
    return workspace_path(configured) if configured else workspace_dir() / "docker-compose.yml"


def _run(
    command: Sequence[str], timeout: Optional[float] = 30
) -> subprocess.CompletedProcess:
    return subprocess.run(
        list(command),
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=compose_file().parent,
    )


__all__ = ["compose_file", "ensure_neo4j_container"]
