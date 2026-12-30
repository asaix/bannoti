import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_ACCOUNT = "ban_1378hqogtx33j1inek3j97rng1qpr457iucmcetqmioqj1335cm8ea9iiunf"


def _prepare_workdir(tmp_path: Path, fake_bananopy_source: str = "") -> Path:
    """Copy bannoti.py and assets into an isolated temp directory for CLI testing."""
    shutil.copy2(REPO_ROOT / "bannoti.py", tmp_path / "bannoti.py")
    shutil.copytree(REPO_ROOT / "assets", tmp_path / "assets")
    (tmp_path / "assets" / "track.ini").write_text(f"{SAMPLE_ACCOUNT}\n", encoding="utf-8")
    if fake_bananopy_source:
        (tmp_path / "bananopy.py").write_text(fake_bananopy_source, encoding="utf-8")
    return tmp_path


def test_help_exits_without_error(tmp_path: Path) -> None:
    _prepare_workdir(tmp_path)
    result = subprocess.run(
        [sys.executable, "bannoti.py", "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0
    assert "bannoti.py <option>" in result.stdout
    assert "Traceback" not in result.stderr


def test_gettracked_returns_accounts(tmp_path: Path) -> None:
    _prepare_workdir(tmp_path)
    result = subprocess.run(
        [sys.executable, "bannoti.py", "--gettracked"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0
    assert SAMPLE_ACCOUNT in result.stdout
    assert "Traceback" not in result.stderr


def test_add_keyboard_interrupt_exits_cleanly(tmp_path: Path) -> None:
    _prepare_workdir(tmp_path)
    proc = subprocess.Popen(
        [sys.executable, "bannoti.py", "--add"],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.5)
    proc.send_signal(signal.SIGINT)
    _, stderr = proc.communicate(timeout=10)
    assert proc.returncode == 0
    assert "Traceback" not in stderr
    assert "KeyboardInterrupt" not in stderr


def test_remove_keyboard_interrupt_exits_cleanly(tmp_path: Path) -> None:
    _prepare_workdir(tmp_path)
    proc = subprocess.Popen(
        [sys.executable, "bannoti.py", "--remove"],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.5)
    proc.send_signal(signal.SIGINT)
    stdout, stderr = proc.communicate(timeout=10)
    assert proc.returncode == 0
    assert "Exiting..." in stdout
    assert "Traceback" not in stderr
    assert "KeyboardInterrupt" not in stderr


def test_run_keyboard_interrupt_during_polling_exits_cleanly(tmp_path: Path) -> None:
    fake_bananopy = """
class banano:
    @staticmethod
    def accounts_balances(accounts):
        return {"balances": {acc: {"pending": 0} for acc in accounts}}

    @staticmethod
    def account_balance(account):
        return {"pending": 0}

    @staticmethod
    def ban_from_raw(raw):
        return 0
"""
    _prepare_workdir(tmp_path, fake_bananopy_source=fake_bananopy)
    proc = subprocess.Popen(
        [sys.executable, "bannoti.py", "run"],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    time.sleep(0.5)
    proc.send_signal(signal.SIGINT)
    stdout, stderr = proc.communicate(timeout=10)
    assert proc.returncode == 0
    assert "Exiting..." in stdout
    assert "Traceback" not in stderr
    assert "KeyboardInterrupt" not in stderr


def test_run_keyboard_interrupt_during_reconnect_not_swallowed(tmp_path: Path) -> None:
    fake_bananopy = """
import requests

class banano:
    @staticmethod
    def accounts_balances(accounts):
        return {"balances": {acc: {"pending": 0} for acc in accounts}}

    @staticmethod
    def account_balance(account):
        raise requests.exceptions.ConnectionError("offline")

    @staticmethod
    def ban_from_raw(raw):
        return 0
"""
    _prepare_workdir(tmp_path, fake_bananopy_source=fake_bananopy)
    # Inject a sitecustomize that speeds up sleep and raises KeyboardInterrupt on requests.get
    (tmp_path / "sitecustomize.py").write_text(
        """
import time
import requests

time.sleep = lambda _seconds: None

def _interrupted_get(*args, **kwargs):
    raise KeyboardInterrupt()

requests.get = _interrupted_get
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(tmp_path)
    result = subprocess.run(
        [sys.executable, "bannoti.py", "run"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0
    assert "Internet connection lost.." in result.stdout
    assert "Exiting..." in result.stdout
    assert "Traceback" not in result.stderr
    assert "KeyboardInterrupt" not in result.stderr
