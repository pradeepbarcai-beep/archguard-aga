#!/usr/bin/env python3
"""Create the ArchGuard runtime environment in the current project.

Run it from the project root (the folder where the harness runs the MCP
server). It uses only the standard library:

    python3 <skills-dir>/archguard-setup/scripts/setup_env.py

It creates ``.archguard/venv``, installs the engine requirements of the
sibling waf-assess skill, and writes ``archguard.pth`` into the virtual
environment so that ``python -m archguard.mcp_server`` finds the engine in
whichever skills folder the harness uses (``.claude/skills``,
``.agents/skills``, ...). Re-running it is safe.
"""

import argparse
import shutil
import subprocess
import sys
import venv
from pathlib import Path

_ENGINE_DIR = Path(__file__).resolve().parents[2] / "waf-assess" / "scripts"
_REQUIREMENTS = _ENGINE_DIR / "requirements.txt"
_MIN_PYTHON = (3, 11)


def _copy_env_example(project_dir: Path) -> None:
    """Copy .env.example to .env in project_dir if .env does not already exist."""
    env_file = project_dir / ".env"
    if env_file.exists():
        return

    candidates = [
        project_dir / ".env.example",
        _ENGINE_DIR.parents[4] / ".env.example",
    ]
    apm_modules = project_dir / "apm_modules"
    if apm_modules.is_dir():
        candidates.extend(apm_modules.glob("**/.env.example"))

    for candidate in candidates:
        if candidate.is_file():
            shutil.copy(candidate, env_file)
            print(f"Created .env from {candidate} (convenience template).")
            return


def venv_python(venv_dir: Path) -> Path:
    """Path of the interpreter inside a virtual environment."""
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def site_packages(python: Path) -> Path:
    """The purelib (site-packages) folder of an interpreter."""
    output = subprocess.run(
        [str(python), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    return Path(output)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Create the ArchGuard runtime environment.")
    parser.add_argument("--project-dir", type=Path, default=Path.cwd(),
                        help="Project root that gets the .archguard folder (default: current directory).")
    parser.add_argument("--no-install", action="store_true",
                        help="Create the environment and engine link without installing the requirements.")
    arguments = parser.parse_args(argv)

    if sys.version_info < _MIN_PYTHON:
        print(f"Python {'.'.join(map(str, _MIN_PYTHON))} or later is required "
              f"(running {sys.version.split()[0]}).", file=sys.stderr)
        return 1
    if not (_ENGINE_DIR / "archguard").is_dir():
        print(f"The archguard engine was not found next to this skill: {_ENGINE_DIR}", file=sys.stderr)
        return 1

    archguard_dir = arguments.project_dir.resolve() / ".archguard"
    venv_dir = archguard_dir / "venv"
    python = venv_python(venv_dir)
    if not python.exists():
        print(f"Creating virtual environment {venv_dir}")
        venv.EnvBuilder(with_pip=True).create(venv_dir)
    (archguard_dir / ".gitignore").write_text("*\n", encoding="utf-8")

    if not arguments.no_install:
        print(f"Installing {_REQUIREMENTS}")
        subprocess.run([str(python), "-m", "pip", "install", "--quiet", "-r", str(_REQUIREMENTS)], check=True)

    pth = site_packages(python) / "archguard.pth"
    pth.write_text(f"{_ENGINE_DIR}\n", encoding="utf-8")
    print(f"Linked the engine {_ENGINE_DIR} via {pth}")

    _copy_env_example(arguments.project_dir.resolve())

    print("\nNext steps:")
    print("  1. Configure .env in the project root: set GOOGLE_API_KEY (and optionally")
    print("     ARCHGUARD_GRAPH_BACKEND=kuzu for zero-Docker embedded graph, or Neo4j settings).")
    print("  2. If using Neo4j: start Neo4j (docker compose up -d --wait in a clone of the ArchGuard repo).")
    print(f"  3. Verify setup / initialize graph: {python} {Path(__file__).resolve().parent / 'verify_setup.py'}")
    print("  4. Restart the harness so it starts the archguard-aga MCP server.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
