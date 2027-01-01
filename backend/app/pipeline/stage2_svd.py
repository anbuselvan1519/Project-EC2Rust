from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.services.log_service import log_manager
from app.services.subprocess_runner import run_safe_command
from app.services.svd_parser import parse_svd_file
from app.storage.file_store import save_project_text


@dataclass
class Stage2Result:
    execution_mode: str  # REAL | SIMULATED
    device_name: str
    vendor: str
    mapped_peripherals_count: int
    mapped_registers_count: int
    mappings: list[dict[str, Any]]
    pac_symbols_payload: dict[str, Any]
    pac_symbols_json: str
    category_before_counts: dict[str, int]
    c_safety_findings: list[dict[str, str]]


def _eval_simple_c_expr(expr: str, macros: dict[str, int]) -> int | None:
    """Safely evaluate integer literals, macro names, and simple addition/subtraction (no eval())."""
    cleaned = expr.strip()
    # Strip outer parens iteratively
    while cleaned.startswith("(") and cleaned.endswith(")"):
        depth = 0
        wraps = True
        for i, ch in enumerate(cleaned):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i < len(cleaned) - 1:
                    wraps = False
                    break
        if wraps:
            cleaned = cleaned[1:-1].strip()
        else:
            break

    # Direct hex/decimal integer with optional C suffix (U, L, UL, ULL)
    m_num = re.match(r"^(0x[0-9A-Fa-f]+|\d+)[ULul]*$", cleaned)
    if m_num:
        return int(m_num.group(1), 0)

    if cleaned in macros:
        return macros[cleaned]

    # Simple sum/difference of terms: A + B - C
    tokens = re.split(r"\s*([+-])\s*", cleaned)
    if len(tokens) < 3 or len(tokens) % 2 == 0:
        return None
    acc = _eval_simple_c_expr(tokens[0], macros)
    if acc is None:
        return None
    idx = 1
    while idx < len(tokens):
        op = tokens[idx]
        rhs = _eval_simple_c_expr(tokens[idx + 1], macros)
        if rhs is None:
            return None
        acc = acc + rhs if op == "+" else acc - rhs
        idx += 2
    return acc


def _extract_c_macros(c_code: str) -> dict[str, int]:
    """Resolve chained #define constants like PERIPH_BASE -> UART_BASE -> (PERIPH_BASE + 0x4000UL)."""
    raw_defines: list[tuple[str, str]] = []
    for line in c_code.splitlines():
        m = re.match(r"^\s*#define\s+([A-Za-z_][A-Za-z0-9_]*)\s+([^/\n*]+)", line)
        if m:
            raw_defines.append((m.group(1), m.group(2).strip()))

    macros: dict[str, int] = {}
    # Fixed-point pass resolves chained references in any order
    for _ in range(4):
        progressed = False
        for name, expr in raw_defines:
            if name in macros:
                continue
            val = _eval_simple_c_expr(expr, macros)
            if val is not None:
                macros[name] = val
                progressed = True
        if not progressed:
            break
    return macros


def _extract_addresses_from_c(c_code: str) -> dict[str, int]:
    """Resolve chained #define bases, volatile pointer macros, reg32(BASE, OFF) calls, and struct accesses."""
    macros = _extract_c_macros(c_code)
    resolved: dict[str, int] = {}

    def _record(sym: str, addr: int) -> None:
        if addr not in resolved.values():
            resolved[sym] = addr

    # 1. Volatile pointer macro definitions: #define GPIOA_MODER (*(volatile uint32_t *)(GPIOA_BASE + 0x00UL))
    vol_macro_re = re.compile(
        r"#define\s+([A-Za-z_][A-Za-z0-9_]*)\s+\(\s*\*\s*\(\s*volatile\s+[A-Za-z0-9_]+\s*\*\s*\)\s*\(([^)]+)\)\s*\)"
    )
    for m in vol_macro_re.finditer(c_code):
        sym, expr = m.group(1), m.group(2)
        val = _eval_simple_c_expr(expr, macros)
        if val is not None:
            _record(sym, val)

    # 2. Helper calls like reg32(GPIO_BASE, GPIO_MODER)
    reg_call_re = re.compile(
        r"\breg(?:8|16|32|64)?\s*\(\s*([A-Za-z_0-9xX+\-\s()]+?)\s*,\s*([A-Za-z_0-9xX+\-\s()]+?)\s*\)"
    )
    for m in reg_call_re.finditer(c_code):
        base_val = _eval_simple_c_expr(m.group(1), macros)
        off_val = _eval_simple_c_expr(m.group(2), macros)
        if base_val is not None and off_val is not None:
            sym_name = f"{m.group(1).strip()}_{m.group(2).strip()}"
            _record(sym_name, base_val + off_val)

    # 3. Inline casts like (volatile uint32_t *)(USART1_BASE + 0x04UL)
    inline_re = re.compile(
        r"\(\s*volatile\s+[A-Za-z0-9_]+\s*\*\s*\)\s*\(\s*([A-Za-z_][A-Za-z0-9_]*|0x[0-9A-Fa-f]+)[ULul]*\s*\+\s*(0x[0-9A-Fa-f]+|\d+)[ULul]*\s*\)"
    )
    for idx, m in enumerate(inline_re.finditer(c_code)):
        base_val = _eval_simple_c_expr(m.group(1), macros)
        off_val = _eval_simple_c_expr(m.group(2), macros)
        if base_val is not None and off_val is not None:
            _record(f"INLINE_MMIO_{idx}", base_val + off_val)

    # 4. C typedef struct pointer bases + member offsets (e.g. static GPIO *gpio = (GPIO *)GPIO_BASE; gpio->IDR)
    ptr_decls: dict[str, int] = {}
    ptr_decl_re = re.compile(
        r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\*\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*\(\s*\1\s*\*\s*\)\s*([A-Za-z_0-9xX+()\s]+)\s*;"
    )
    for m in ptr_decl_re.finditer(c_code):
        base_val = _eval_simple_c_expr(m.group(3), macros)
        if base_val is not None:
            ptr_decls[m.group(2)] = base_val

    for ptr_name, base_val in ptr_decls.items():
        # Match macro offsets named <UPPER>_<FIELD> if struct member accessed via ptr->FIELD
        for member in set(re.findall(rf"\b{re.escape(ptr_name)}\s*->\s*([A-Za-z_][A-Za-z0-9_]*)", c_code)):
            candidate_macro = f"{ptr_name.upper()}_{member.upper()}"
            if candidate_macro in macros:
                _record(f"{ptr_name}->{member}", base_val + macros[candidate_macro])

    # 5. Bare 32-bit MMIO hex literals in code
    for h in re.findall(r"0x([0-9A-Fa-f]{7,8})", c_code):
        val = int(h, 16)
        _record(f"RAW_0x{h.upper()}", val)

    return resolved


def detect_c_safety_issues(c_code: str) -> list[dict[str, str]]:
    """Identify memory-safety defects in source C so EC2Rust distinguishes safer Rust from exact UB equivalence."""
    findings: list[dict[str, str]] = []
    lines = c_code.splitlines()

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
            continue

        # Off-by-one loop bounds: for(...; i <= length; ...) or while(count <= size)
        if re.search(r"\bfor\s*\([^;]*;\s*[A-Za-z_]\w*\s*<=\s*[A-Za-z_]\w*", stripped):
            findings.append({
                "severity": "HIGH",
                "category": "OFF_BY_ONE_LOOP",
                "line": str(idx),
                "snippet": stripped[:140],
                "detail": "Inclusive '<=' loop bound risks out-of-bounds read/write by 1 element when indexing arrays of size `length`.",
            })
        elif re.search(r"\bwhile\s*\(\s*[A-Za-z_]\w*\s*<=\s*(?:size|length|len|max|cap)\b", stripped):
            findings.append({
                "severity": "HIGH",
                "category": "OFF_BY_ONE_LOOP",
                "line": str(idx),
                "snippet": stripped[:140],
                "detail": "Inclusive '<=' while bound risks writing one element past buffer capacity.",
            })

        # Casting away volatile or pointer aliasing
        if re.search(r"\(\s*uint(?:8|16|32|64)_t\s*\*\s*\)\s*(?:cmp|cnt|cr|sr|dr|local|[A-Za-z_]\w*)\b", stripped) and "volatile" not in stripped:
            findings.append({
                "severity": "HIGH",
                "category": "VOLATILE_OR_TYPE_ALIAS",
                "line": str(idx),
                "snippet": stripped[:140],
                "detail": "Non-volatile pointer cast aliases MMIO register or byte buffer (strict-aliasing / lost-volatile UB in C).",
            })

        # Pointer arithmetic increment/decrement on raw buffer
        if re.search(r"\*\s*[A-Za-z_]\w*\s*\+\+\s*=", stripped) or re.search(r"\b[A-Za-z_]\w*\s*=\s*[A-Za-z_]\w*\s*-\s*length\b", stripped):
            findings.append({
                "severity": "MEDIUM",
                "category": "RAW_PTR_ARITHMETIC",
                "line": str(idx),
                "snippet": stripped[:140],
                "detail": "Manual raw pointer arithmetic risks dangling/out-of-bounds pointer movement if loop count differs from length.",
            })

    # Detect mismatched fixed-size buffers (e.g. input[64] copied into local[16] / tx_buffer[32])
    arrays = re.findall(r"\b(?:static\s+)?uint8_t\s+([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]\s*;", c_code)
    if arrays:
        sizes = {name: int(sz) for name, sz in arrays}
        if len(set(sizes.values())) > 1:
            summary = ", ".join(f"{k}[{v}]" for k, v in sizes.items())
            findings.append({
                "severity": "HIGH",
                "category": "BUFFER_SIZE_MISMATCH",
                "line": "multiple",
                "snippet": summary,
                "detail": f"Multiple fixed-size byte buffers with different capacities ({summary}); unchecked copies can overflow smaller buffers.",
            })

    return findings


def run_stage2_svd_mapping(
    *,
    job_id: int,
    project_id: int,
    svd_file_path: str,
    c_code: str,
    target_arch: str,
) -> Stage2Result:
    log_manager.emit(
        job_id,
        "Parsing CMSIS-SVD metadata via lxml (XXE-safe parser) and scanning C for chained MMIO addresses + safety hazards.",
        stage="STAGE_2_SVD",
        progress=30,
        project_id=project_id,
    )
    parsed = parse_svd_file(svd_file_path)
    c_safety_findings = detect_c_safety_issues(c_code)

    # Build lookup index: absolute address -> peripheral & register metadata
    addr_index: dict[int, dict[str, Any]] = {}
    for periph in parsed["peripherals"]:
        for reg in periph["registers"]:
            addr_index[reg["absolute_address_int"]] = {
                "peripheral": periph["name"],
                "category": periph["category"],
                "base_address_hex": periph["base_address_hex"],
                "register": reg["name"],
                "offset_hex": reg["offset_hex"],
                "raw_address_hex": reg["absolute_address_hex"],
                "access": reg["access"],
                "reset_value": reg["reset_value"],
                "size_bits": reg["size_bits"],
                "pac_symbol": reg["pac_symbol"],
                "fields": reg["fields"],
            }

    discovered_addrs = _extract_addresses_from_c(c_code)
    mappings: list[dict[str, Any]] = []
    matched_peripherals: set[str] = set()
    category_counts: dict[str, int] = {"GPIO": 0, "UART": 0, "SPI": 0, "TIMER": 0}

    seen_abs: set[int] = set()
    for c_symbol, addr in discovered_addrs.items():
        if addr in addr_index and addr not in seen_abs:
            meta = addr_index[addr]
            seen_abs.add(addr)
            matched_peripherals.add(meta["peripheral"])
            cat = meta["category"]
            if cat in category_counts:
                category_counts[cat] += 1
            mappings.append({"c_symbol": c_symbol, **meta})

    # Sort deterministically by absolute register address
    mappings.sort(key=lambda m: int(m["raw_address_hex"], 16))

    svd2rust_bin = shutil.which(settings.SVD2RUST_BIN)
    svd2rust_status = "NOT_AVAILABLE"
    if svd2rust_bin:
        target_flag = "cortex-m" if target_arch == "ARM_CORTEX_M" else "riscv"
        res = run_safe_command([settings.SVD2RUST_BIN, "-i", svd_file_path, "--target", target_flag], timeout=20)
        svd2rust_status = "REAL_GENERATED" if res.returncode == 0 else "FAILED_FALLBACK"
        if res.returncode == 0 and res.stdout:
            save_project_text(project_id, "intermediate", f"job_{job_id}_pac_svd2rust.rs", res.stdout)
            log_manager.emit(
                job_id,
                f"svd2rust ({target_flag}) generated typed PAC bindings.",
                stage="STAGE_2_SVD",
                mode="REAL",
                project_id=project_id,
            )

    payload = {
        "execution_mode": "REAL",  # lxml SVD parsing is always real
        "svd2rust_status": svd2rust_status,
        "device_name": parsed["device_name"],
        "vendor": parsed["vendor"],
        "cpu": parsed["cpu"],
        "total_svd_peripherals": parsed["total_peripherals"],
        "total_svd_registers": parsed["total_registers"],
        "mapped_peripherals_count": len(matched_peripherals),
        "mapped_registers_count": len(mappings),
        "matched_peripherals": sorted(matched_peripherals),
        "category_register_hits": category_counts,
        "mappings": mappings,
        "peripherals_tree": parsed["peripherals"],
        "c_safety_findings": c_safety_findings,
    }
    json_str = json.dumps(payload, indent=2)
    save_project_text(project_id, "ast", f"job_{job_id}_svd_mapping.json", json_str)

    log_manager.emit(
        job_id,
        f"Stage 2 complete (REAL lxml SVD parser): {parsed['device_name']} — mapped {len(mappings)} registers across {len(matched_peripherals)} peripherals ({', '.join(sorted(matched_peripherals)) or 'none'}); flagged {len(c_safety_findings)} C safety hazard(s).",
        stage="STAGE_2_SVD",
        mode="REAL",
        progress=42,
        project_id=project_id,
    )

    return Stage2Result(
        execution_mode="REAL",
        device_name=parsed["device_name"],
        vendor=parsed["vendor"],
        mapped_peripherals_count=len(matched_peripherals),
        mapped_registers_count=len(mappings),
        mappings=mappings,
        pac_symbols_payload=payload,
        pac_symbols_json=json_str,
        category_before_counts=category_counts,
        c_safety_findings=c_safety_findings,
    )
