from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import Optional

from app.config import settings


@dataclass
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    binary_found: bool = True
    error_message: Optional[str] = None


def run_safe_command(
    args: list[str],
    cwd: Optional[str] = None,
    timeout: Optional[int] = None,
) -> CommandResult:
    """Execute a subprocess using an explicit argument list (shell=False) with timeout."""
    if not args:
        return CommandResult(
            command=[],
            returncode=-1,
            stdout="",
            stderr="",
            binary_found=False,
            error_message="Empty command arguments.",
        )

    binary = args[0]
    resolved = shutil.which(binary)
    if not resolved:
        return CommandResult(
            command=args,
            returncode=-1,
            stdout="",
            stderr="",
            binary_found=False,
            error_message=f"Binary '{binary}' not found on PATH.",
        )

    full_args = [resolved, *args[1:]]
    eff_timeout = timeout or settings.SUBPROCESS_TIMEOUT_SECONDS
    try:
        proc = subprocess.run(
            full_args,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=eff_timeout,
            shell=False,
            check=False,
        )
        return CommandResult(
            command=full_args,
            returncode=proc.returncode,
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
        )
    except subprocess.TimeoutExpired as exc:
        return CommandResult(
            command=full_args,
            returncode=-1,
            stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
            stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
            timed_out=True,
            error_message=f"Command timed out after {eff_timeout}s.",
        )
    except OSError as exc:
        return CommandResult(
            command=full_args,
            returncode=-1,
            stdout="",
            stderr="",
            binary_found=False,
            error_message=str(exc),
        )
