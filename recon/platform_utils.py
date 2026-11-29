"""Shared helpers: platform detection and a safe subprocess runner."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


def detect_platform() -> str:
    # Native Termux
    if os.environ.get("TERMUX_VERSION") or os.path.isdir("/data/data/com.termux"):
        return "termux"

    # Android kernel (including Kali NetHunter Rootless)
    try:
        kernel = subprocess.run(
            ["uname", "-a"],
            capture_output=True,
            text=True,
            timeout=3
        ).stdout.lower()
        if "android" in kernel:
            return "android"
    except (OSError, subprocess.TimeoutExpired):
        pass

    # Linux distribution
    try:
        with open("/etc/os-release", encoding="utf-8") as fh:
            content = fh.read().lower()
        if "id=kali" in content:
            return "kali"
        if "arch" in content:
            return "arch"
        if "debian" in content or "ubuntu" in content:
            return "debian"
    except OSError:
        pass

    if shutil.which("nmcli"):
        return "linux"
    return "unknown"


@dataclass
class CommandResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    reason: str = ""


def run(cmd: list[str], timeout: float = 5.0) -> CommandResult:
    if not cmd:
        return CommandResult(False, reason="Empty command")

    binary = cmd[0]
    if shutil.which(binary) is None:
        return CommandResult(
            False,
            reason=f"'{binary}' is not installed or not on PATH"
        )

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return CommandResult(
            False,
            reason=f"'{binary}' timed out after {timeout}s"
        )
    except OSError as exc:
        return CommandResult(
            False,
            reason=f"could not run '{binary}': {exc}"
        )

    if proc.returncode != 0 and not proc.stdout.strip():
        return CommandResult(
            False,
            stderr=proc.stderr,
            reason=f"'{' '.join(cmd)}' exited with {proc.returncode}"
        )

    return CommandResult(
        True,
        stdout=proc.stdout,
        stderr=proc.stderr
    )
