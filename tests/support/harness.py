from __future__ import annotations

import os
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import requests
from werkzeug.security import generate_password_hash

if TYPE_CHECKING:
    from .fake_upstreams import FakeUpstreams

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_DIR = REPO_ROOT / "src" / "server"
WEB_DIR = REPO_ROOT / "src" / "web"

TEST_USERNAME = "acceptance-test-user"
TEST_PASSWORD = "acceptance-test-password"
TEST_ACTIVITY_DAYS = 7
TEST_ACTIVITY_SEED = 20261227

_SECRET_KEY = "root-tests-secret-key-at-least-32-bytes-long"
_JWT_SECRET_KEY = "root-tests-jwt-secret-key-at-least-32-bytes-long"


@dataclass
class RunningProcess:
    base_url: str
    port: int
    process: subprocess.Popen[bytes]
    log_path: Path


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def read_log_tail(log_path: Path, max_chars: int = 4000) -> str:
    try:
        content = log_path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""
    return content[-max_chars:]


def terminate_process(process: subprocess.Popen[bytes], timeout: float = 10.0) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except ProcessLookupError:
            return
        process.wait(timeout=5)


def wait_for_http(
    url: str,
    *,
    process: subprocess.Popen[bytes] | None = None,
    log_path: Path | None = None,
    timeout: float = 20.0,
) -> None:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            details = read_log_tail(log_path) if log_path is not None else ""
            raise RuntimeError(
                f"Process exited before {url} became ready.\n{details}"
            )
        try:
            response = requests.get(url, timeout=0.5)
        except requests.RequestException as error:
            last_error = str(error)
        else:
            if response.status_code == 200:
                return
            last_error = f"HTTP {response.status_code}"
        time.sleep(0.05)
    details = read_log_tail(log_path) if log_path is not None else ""
    raise RuntimeError(
        f"Timed out waiting for {url}: {last_error}\n{details}"
    )


def build_backend_env(db_path: Path, fake_upstreams: FakeUpstreams) -> dict[str, str]:
    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    pythonpath = str(SERVER_DIR)
    if existing_pythonpath:
        pythonpath = os.pathsep.join([pythonpath, existing_pythonpath])
    env.update(
        {
            "DATABASE_URL": f"sqlite:///{db_path}",
            "SECRET_KEY": _SECRET_KEY,
            "JWT_SECRET_KEY": _JWT_SECRET_KEY,
            "DEEPSEEK_CHAT_URL": fake_upstreams.chat_url,
            "ATCODER_CONTESTS_URL": fake_upstreams.atcoder_url,
            "PYTHONPATH": pythonpath,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }
    )
    return env


def run_command(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: float = 60.0,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"Command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def prepare_database(db_path: Path, env: dict[str, str]) -> None:
    run_command(
        [sys.executable, "-m", "flask", "--app", "app", "db", "upgrade"],
        cwd=SERVER_DIR,
        env=env,
    )
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (TEST_USERNAME, generate_password_hash(TEST_PASSWORD)),
        )
    run_command(
        [
            sys.executable,
            str(SERVER_DIR / "scripts" / "seed_demo_activity.py"),
            "--days",
            str(TEST_ACTIVITY_DAYS),
            "--seed",
            str(TEST_ACTIVITY_SEED),
        ],
        cwd=SERVER_DIR,
        env=env,
    )


def start_backend(env: dict[str, str], output_dir: Path) -> RunningProcess:
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = output_dir / "backend.log"
    command = [
        sys.executable,
        "-m",
        "gunicorn",
        "--no-control-socket",
        "--bind",
        f"127.0.0.1:{port}",
        "wsgi:app",
    ]
    with log_path.open("wb") as log_file:
        process = subprocess.Popen(
            command,
            cwd=SERVER_DIR,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    try:
        wait_for_http(
            f"{base_url}/api/hello",
            process=process,
            log_path=log_path,
        )
    except Exception:
        terminate_process(process)
        raise
    return RunningProcess(
        base_url=base_url,
        port=port,
        process=process,
        log_path=log_path,
    )


def start_vite(backend_base_url: str, output_dir: Path) -> RunningProcess:
    vite_binary = WEB_DIR / "node_modules" / ".bin" / "vite"
    if not vite_binary.exists():
        raise FileNotFoundError(
            f"Missing Vite binary at {vite_binary}; run `npm ci` in src/web first."
        )
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = output_dir / "vite.log"
    env = os.environ.copy()
    env["VITE_API_PROXY_TARGET"] = backend_base_url
    command = [
        str(vite_binary),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--strictPort",
        "--clearScreen",
        "false",
    ]
    with log_path.open("wb") as log_file:
        process = subprocess.Popen(
            command,
            cwd=WEB_DIR,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    try:
        wait_for_http(
            f"{base_url}/login",
            process=process,
            log_path=log_path,
        )
    except Exception:
        terminate_process(process)
        raise
    return RunningProcess(
        base_url=base_url,
        port=port,
        process=process,
        log_path=log_path,
    )
