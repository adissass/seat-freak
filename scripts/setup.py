"""Dependency-free setup helpers used by the Makefile. Never print credentials."""
import argparse
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
PLACEHOLDERS = {"change-me", "changeme", "change_me", "secret", "jwt-secret", "your-secret-key", "supersecret"}


def python_version() -> None:
    if sys.version_info < (3, 12):
        raise RuntimeError("Python 3.12+ is required. Try make setup PYTHON=python3.12.")


def assignments(content: str) -> dict[str, tuple[int, str]]:
    values = {}
    for index, line in enumerate(content.splitlines()):
        match = ASSIGNMENT.match(line)
        if match:
            values[match[1]] = (index, match[2])
    return values


def configure_env(root: Path = ROOT) -> None:
    path = root / ".env"
    template = (root / ".env.example").read_text()
    original = path.read_text() if path.exists() else template
    lines = original.splitlines()
    existing = assignments(original)

    raw_secret = existing.get("JWT_SECRET", (-1, ""))[1]
    try:
        if raw_secret.lstrip().startswith(("'", '"')):
            secret = " ".join(shlex.split(raw_secret, comments=True)).strip()
        else:
            # dotenv treats an unquoted # as a comment only after whitespace.
            secret = re.sub(r"\s+#.*$", "", raw_secret).strip()
    except ValueError as error:
        raise RuntimeError("JWT_SECRET has unmatched quotes in .env. Fix that line and rerun make setup.") from error
    if secret and secret.lower() not in PLACEHOLDERS and len(secret.strip()) < 32:
        raise RuntimeError("Existing JWT_SECRET is shorter than 32 characters. Fix it or remove the line to generate one; other settings were preserved.")

    for key, (_, value) in assignments(template).items():
        if key not in existing and key != "JWT_SECRET":
            lines.append(f"{key}={value}")
    if not secret or secret.lower() in PLACEHOLDERS:
        line = f"JWT_SECRET={secrets.token_urlsafe(48)}"
        if "JWT_SECRET" in existing:
            lines[existing["JWT_SECRET"][0]] = line
        else:
            lines.append(line)

    updated = "\n".join(lines) + "\n"
    if not path.exists():
        # Restrict a newly created secret file from the moment it is opened.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(updated)
    elif updated != original:
        path.write_text(updated)
    print("Local .env ready; existing settings and valid secrets preserved.")


def check_tools() -> None:
    python_version()
    for tool in ("node", "npm", "docker"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"Install {tool} and ensure it is on PATH, then rerun make setup.")
    node_check = "const [major, minor] = process.versions.node.split('.').map(Number); process.exit((major === 20 && minor >= 19) || (major === 22 && minor >= 12) || major > 22 ? 0 : 1)"
    if subprocess.run(["node", "-e", node_check], check=False).returncode:
        raise RuntimeError("Vite requires Node 20.19+ (20.x) or 22.12+. Install a supported Node release.")
    if subprocess.run(["docker", "compose", "version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        raise RuntimeError("Docker Compose is unavailable. Install/update Docker Desktop or the Compose plugin.")
    if subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        raise RuntimeError("Cannot access Docker. Start Docker Desktop and ensure this terminal can run docker info.")
    print("Python, Node, npm, Docker and Compose are ready.")


def wait_for_db() -> None:
    deadline = time.monotonic() + 60
    command = ["docker", "compose", "exec", "-T", "db", "pg_isready", "-U", "seatfreak", "-d", "seatfreak"]
    print("Waiting for PostgreSQL…", flush=True)
    while time.monotonic() < deadline:
        try:
            if subprocess.run(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode == 0:
                print("PostgreSQL is ready.")
                return
        except subprocess.TimeoutExpired:
            pass
        time.sleep(1)
    raise RuntimeError("PostgreSQL did not become ready within 60 seconds. Inspect docker compose logs db, then rerun make setup.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "python", "env", "wait-db"))
    args = parser.parse_args()
    try:
        python_version()
        {"check": check_tools, "python": lambda: None, "env": configure_env, "wait-db": wait_for_db}[args.command]()
    except (RuntimeError, OSError) as error:
        print(f"Setup stopped: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
