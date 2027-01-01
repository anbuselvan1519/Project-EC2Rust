from __future__ import annotations

import shutil
from typing import Any

from app.config import settings
from app.services.subprocess_runner import run_safe_command


def _probe_binary(
    name: str,
    binary: str,
    version_args: list[str] | None = None,
    purpose: str = "",
) -> dict[str, Any]:
    path = shutil.which(binary)
    if not path:
        return {
            "tool": name,
            "binary": binary,
            "available": False,
            "path": None,
            "version": None,
            "mode": "SIMULATED",
            "status": "NOT AVAILABLE",
            "purpose": purpose,
        }

    version_str = "installed"
    if version_args:
        res = run_safe_command([binary, *version_args], timeout=6)
        raw = (res.stdout or res.stderr).strip()
        if raw:
            version_str = raw.splitlines()[0][:120]

    return {
        "tool": name,
        "binary": binary,
        "available": True,
        "path": path,
        "version": version_str,
        "mode": "REAL",
        "status": "READY",
        "purpose": purpose,
    }


def _probe_clippy() -> dict[str, Any]:
    cargo_path = shutil.which(settings.CARGO_BIN)
    if cargo_path:
        res = run_safe_command([settings.CARGO_BIN, "clippy", "--version"], timeout=6)
        if res.returncode == 0:
            raw = (res.stdout or res.stderr).strip()
            return {
                "tool": "clippy",
                "binary": f"{settings.CARGO_BIN} clippy",
                "available": True,
                "path": cargo_path,
                "version": raw.splitlines()[0][:120] if raw else "installed",
                "mode": "REAL",
                "status": "READY",
                "purpose": "Rust linter diagnostics for compiler-in-the-loop repair",
            }
    return _probe_binary(
        "clippy",
        settings.CLIPPY_BIN,
        ["--version"],
        "Rust linter diagnostics for compiler-in-the-loop repair",
    )


def _probe_cargo_geiger() -> dict[str, Any]:
    cargo_path = shutil.which(settings.CARGO_BIN)
    if cargo_path:
        res = run_safe_command([settings.CARGO_BIN, "geiger", "--version"], timeout=6)
        if res.returncode == 0:
            raw = (res.stdout or res.stderr).strip()
            return {
                "tool": "cargo_geiger",
                "binary": f"{settings.CARGO_BIN} geiger",
                "available": True,
                "path": cargo_path,
                "version": raw.splitlines()[0][:120] if raw else "installed",
                "mode": "REAL",
                "status": "READY",
                "purpose": "Audits remaining unsafe blocks and unsafe usage in generated crates",
            }
    return _probe_binary(
        "cargo_geiger",
        settings.CARGO_GEIGER_BIN,
        ["--version"],
        "Audits remaining unsafe blocks and unsafe usage in generated crates",
    )


def detect_all_tools() -> dict[str, Any]:
    tools = {
        "c2rust": _probe_binary(
            "c2rust",
            settings.C2RUST_BIN,
            ["--version"],
            "Stage 1: Syntactic C-to-Rust intermediate representation transpiler",
        ),
        "svd2rust": _probe_binary(
            "svd2rust",
            settings.SVD2RUST_BIN,
            ["--version"],
            "Stage 2: Generates typed PAC Rust crates from CMSIS-SVD metadata",
        ),
        "rustc": _probe_binary(
            "rustc",
            settings.RUSTC_BIN,
            ["--version"],
            "Stage 4: Rust compiler diagnostics for borrow/lifetime/type checking",
        ),
        "cargo": _probe_binary(
            "cargo",
            settings.CARGO_BIN,
            ["--version"],
            "Stage 4: Rust package builder and workspace verifier",
        ),
        "clippy": _probe_clippy(),
        "cargo_geiger": _probe_cargo_geiger(),
        "qemu_arm": _probe_binary(
            "qemu_arm",
            settings.QEMU_ARM_BIN,
            ["--version"],
            "Stage 6: ARM Cortex-M bare-metal emulation verification",
        ),
        "qemu_riscv": _probe_binary(
            "qemu_riscv",
            settings.QEMU_RISCV_BIN,
            ["--version"],
            "Stage 6: RISC-V 32-bit bare-metal emulation verification",
        ),
        "ollama": _probe_binary(
            "ollama",
            settings.OLLAMA_BIN,
            ["--version"],
            "Stage 3: Local LLM runtime for hardware-constrained Rust refactoring",
        ),
    }

    available_count = sum(1 for t in tools.values() if t["available"])
    return {
        "tools": tools,
        "summary": {
            "available_count": available_count,
            "total_count": len(tools),
            "default_execution_mode": "REAL" if available_count == len(tools) else "HYBRID" if available_count > 0 else "SIMULATED",
            "llm_provider": settings.LLM_PROVIDER,
            "llm_model": (
                settings.OLLAMA_MODEL
                if settings.LLM_PROVIDER == "ollama"
                else settings.LLM_MODEL
                if settings.LLM_PROVIDER == "openai"
                else "ec2rust-mock-v1 (deterministic)"
            ),
        },
    }
