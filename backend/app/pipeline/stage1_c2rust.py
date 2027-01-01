from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import settings
from app.services.log_service import log_manager
from app.services.subprocess_runner import run_safe_command
from app.services.svd_parser import count_unsafe_pointer_ops
from app.storage.file_store import save_project_text


@dataclass
class Stage1Result:
    execution_mode: str  # REAL | SIMULATED
    conversion_status: str
    raw_ast_path: str
    unsafe_rust_code: str
    unsafe_pointer_ops_before: int
    raw_unsafe_blocks: int
    ast_summary: dict[str, Any]


def _extract_c_functions(c_code: str) -> list[dict[str, str]]:
    pattern = re.compile(
        r"\b(void|int|uint8_t|uint16_t|uint32_t|int32_t|bool)\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(([^)]*)\)\s*\{",
        re.MULTILINE,
    )
    return [
        {"return_type": m.group(1), "name": m.group(2), "params": m.group(3).strip()}
        for m in pattern.finditer(c_code)
    ]


def _extract_c_macros(c_code: str) -> dict[str, str]:
    macros: dict[str, str] = {}
    for line in c_code.splitlines():
        m = re.match(r"^\s*#define\s+([A-Za-z_][A-Za-z0-9_]*)\s+(.+)$", line)
        if m:
            macros[m.group(1)] = m.group(2).strip()
    return macros


def _simulate_c2rust_ir(c_code: str, source_name: str, stats: dict[str, Any], funcs: list[dict[str, str]]) -> str:
    """Emit realistic syntactic C2Rust-style unsafe Rust intermediate representation."""
    hex_addrs = stats.get("hex_addresses", [])
    macros = _extract_c_macros(c_code)

    lines: list[str] = [
        f"// [SIMULATED] C2Rust Intermediate Representation (IR)",
        f"// Source: {source_name}",
        "// WARNING: Syntactic C2Rust output is strictly an intermediate representation,",
        "// NOT a safe embedded driver. Raw pointers & volatile ops remain for Stages 2-4.",
        "#![allow(dead_code, mutable_transmutes, non_camel_case_types, non_snake_case, non_upper_case_globals, unused_assignments, unused_mut)]",
        "",
        "extern crate core;",
        "",
    ]

    for k, v in list(macros.items())[:24]:
        if re.match(r"^0x[0-9A-Fa-f]+U?L?$", v):
            clean_val = v.rstrip("ULul")
            lines.append(f"pub const {k}: usize = {clean_val};")

    lines.append("")
    if hex_addrs:
        lines.append("// Unresolved raw MMIO base/register addresses discovered by C2Rust pass")
        for idx, addr in enumerate(hex_addrs[:12]):
            lines.append(f"const MMIO_RAW_{idx}: *mut u32 = {addr}usize as *mut u32;")
        lines.append("")

    for fn in funcs:
        rust_ret = " -> i32" if fn["return_type"] == "int" else ""
        lines.extend([
            f"#[no_mangle]",
            f"pub unsafe extern \"C\" fn {fn['name']}() {rust_ret} {{",
            "    // [SIMULATED] Direct syntactic pointer dereference retained from C source",
        ])
        if hex_addrs:
            target_addr = hex_addrs[min(len(hex_addrs) - 1, abs(hash(fn["name"])) % len(hex_addrs))]
            lines.append(f"    let _ptr: *mut u32 = {target_addr}usize as *mut u32;")
            lines.append("    let _val: u32 = core::ptr::read_volatile(_ptr);")
            lines.append("    core::ptr::write_volatile(_ptr, _val);")
        if fn["return_type"] == "int":
            lines.append("    0")
        lines.extend(["}", ""])

    if not funcs:
        lines.extend([
            "pub unsafe extern \"C\" fn legacy_driver_entry() {",
            "    let _raw: *mut u32 = 0x4000_0000usize as *mut u32;",
            "    let _ = core::ptr::read_volatile(_raw);",
            "}",
            "",
        ])

    return "\n".join(lines)


def run_stage1_c2rust(
    *,
    job_id: int,
    project_id: int,
    source_file_path: str,
    source_file_name: str,
    c_code: str,
) -> Stage1Result:
    log_manager.emit(job_id, f"Starting C2Rust transpilation on '{source_file_name}'", stage="STAGE_1_C2RUST", progress=10, project_id=project_id)

    stats = count_unsafe_pointer_ops(c_code)
    funcs = _extract_c_functions(c_code)
    macros = _extract_c_macros(c_code)

    c2rust_bin = shutil.which(settings.C2RUST_BIN)
    execution_mode = "SIMULATED"
    conversion_status = "SIMULATED"
    unsafe_rust = ""

    if c2rust_bin:
        log_manager.emit(job_id, f"Detected local c2rust binary at {c2rust_bin}; invoking transpile.", stage="STAGE_1_C2RUST", mode="REAL", project_id=project_id)
        # C2Rust typically requires a compile_commands.json; invoke safely if available
        cc_dir = Path(source_file_path).parent
        cc_file = cc_dir / "compile_commands.json"
        if not cc_file.exists():
            cc_payload = [
                {
                    "directory": str(cc_dir),
                    "command": f"cc -c {source_file_path}",
                    "file": source_file_path,
                }
            ]
            cc_file.write_text(json.dumps(cc_payload, indent=2), encoding="utf-8")
        res = run_safe_command([settings.C2RUST_BIN, "transpile", str(cc_file)], cwd=str(cc_dir), timeout=settings.SUBPROCESS_TIMEOUT_SECONDS)
        if res.returncode == 0:
            generated_rs = cc_dir / (Path(source_file_name).stem + ".rs")
            if generated_rs.exists():
                unsafe_rust = generated_rs.read_text(encoding="utf-8", errors="replace")
                execution_mode = "REAL"
                conversion_status = "REAL_SUCCESS"
                log_manager.emit(job_id, "C2Rust generated raw unsafe Rust IR.", stage="STAGE_1_C2RUST", mode="REAL", progress=20, project_id=project_id)
            else:
                log_manager.emit(job_id, "[SIMULATED] c2rust exited 0 without expected .rs output; using deterministic IR fallback.", level="WARN", stage="STAGE_1_C2RUST", mode="SIMULATED", project_id=project_id)
        else:
            log_manager.emit(job_id, f"[SIMULATED] c2rust transpile returned {res.returncode}; falling back to deterministic IR. ({(res.stderr or '')[:160]})", level="WARN", stage="STAGE_1_C2RUST", mode="SIMULATED", project_id=project_id)
    else:
        log_manager.emit(job_id, "[SIMULATED] c2rust binary not found on PATH; generating deterministic unsafe Rust IR.", level="WARN", stage="STAGE_1_C2RUST", mode="SIMULATED", project_id=project_id)

    if not unsafe_rust:
        unsafe_rust = _simulate_c2rust_ir(c_code, source_file_name, stats, funcs)

    ir_path = save_project_text(project_id, "intermediate", f"job_{job_id}_{Path(source_file_name).stem}_c2rust.rs", unsafe_rust)

    ast_summary = {
        "execution_mode": execution_mode,
        "source_file": source_file_name,
        "functions_count": len(funcs),
        "functions": funcs,
        "macros_count": len(macros),
        "pointer_stats": stats,
        "intermediate_rs_path": str(ir_path),
    }
    ast_path = save_project_text(project_id, "ast", f"job_{job_id}_raw_ast.json", json.dumps(ast_summary, indent=2))

    raw_unsafe_blocks = len(re.findall(r"\bunsafe\b", unsafe_rust))
    log_manager.emit(
        job_id,
        f"Stage 1 complete ({execution_mode}): {len(funcs)} functions, {stats['total_unsafe_pointer_ops']} unsafe C pointer ops, {raw_unsafe_blocks} unsafe markers in IR.",
        stage="STAGE_1_C2RUST",
        mode=execution_mode,
        progress=22,
        project_id=project_id,
    )

    return Stage1Result(
        execution_mode=execution_mode,
        conversion_status=conversion_status,
        raw_ast_path=str(ast_path),
        unsafe_rust_code=unsafe_rust,
        unsafe_pointer_ops_before=stats["total_unsafe_pointer_ops"],
        raw_unsafe_blocks=raw_unsafe_blocks,
        ast_summary=ast_summary,
    )
