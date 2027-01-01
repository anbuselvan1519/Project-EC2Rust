from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Common vendor-specific peripheral/register identifiers that LLMs frequently hallucinate
# when trained heavily on STM32 firmware examples.
COMMON_HALLUCINATED_PERIPHERALS = (
    "GPIOA", "GPIOB", "GPIOC", "GPIOD", "GPIOE",
    "USART1", "USART2", "USART3", "USART6",
    "UART4", "UART5",
    "TIM1", "TIM2", "TIM3", "TIM4", "TIM5",
    "SPI1", "SPI2", "SPI3",
    "RCC", "NVIC", "EXTI", "SYSCFG",
)

COMMON_HALLUCINATED_PIN_ASSUMPTIONS = ("PA9", "PA10", "AF7", "AF1", "AF2", "AF5")


@dataclass
class SVDValidationResult:
    valid: bool
    device_name: str
    unknown_peripherals: list[str] = field(default_factory=list)
    unknown_registers: list[str] = field(default_factory=list)
    address_mismatches: list[str] = field(default_factory=list)
    missing_registers: list[str] = field(default_factory=list)
    access_violations: list[str] = field(default_factory=list)
    hallucinated_assumptions: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    report_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "device_name": self.device_name,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "unknown_peripherals": self.unknown_peripherals,
            "unknown_registers": self.unknown_registers,
            "address_mismatches": self.address_mismatches,
            "missing_registers": self.missing_registers,
            "access_violations": self.access_violations,
            "hallucinated_assumptions": self.hallucinated_assumptions,
            "errors": self.errors,
            "warnings": self.warnings,
            "report_text": self.report_text,
        }


def _parse_hex_addr(raw: str) -> int:
    return int(raw.replace("_", ""), 16)


def validate_rust_against_svd(
    rust_code: str,
    peripherals_tree: list[dict[str, Any]],
    *,
    device_name: str = "UNKNOWN",
    expected_mappings: list[dict[str, Any]] | None = None,
) -> SVDValidationResult:
    """Strictly verify generated Rust hardware references against the uploaded CMSIS-SVD metadata.

    Catches:
    - Unknown peripherals (e.g., USART1, TIM2, GPIOA when SVD defines GPIO, UART, TIMER)
    - Unknown registers (e.g., OSPEEDR, AFRH, BRR, CR1, CR2, ARR)
    - Mismatched or unknown MMIO base/register hex addresses (e.g., 0x40011000 vs 0x40024000)
    - Missing SVD registers that were mapped from the C source (e.g., GPIO.IDR)
    - Access-permission violations (calling .write() or .modify() on read-only registers)
    - Unbacked hardware assumptions in comments/docs (e.g., PA9, PA10, AF7)
    """
    valid_periphs: dict[str, dict[str, Any]] = {}
    valid_regs_by_periph: dict[str, dict[str, dict[str, Any]]] = {}
    valid_addr_to_reg: dict[int, tuple[str, str, str]] = {}  # addr -> (PERIPH, REG, access)
    svd_text_corpus = []

    for p in peripherals_tree:
        pname = p["name"].upper()
        valid_periphs[pname] = p
        valid_regs_by_periph[pname] = {}
        svd_text_corpus.append(p.get("name", ""))
        svd_text_corpus.append(p.get("description", ""))
        for r in p.get("registers", []):
            rname = r["name"].upper()
            valid_regs_by_periph[pname][rname] = r
            valid_addr_to_reg[int(r["absolute_address_int"])] = (pname, rname, r.get("access", "read-write"))
            svd_text_corpus.append(r.get("name", ""))
            svd_text_corpus.append(r.get("description", ""))
            for f in r.get("fields", []):
                svd_text_corpus.append(f.get("name", ""))
                svd_text_corpus.append(f.get("description", ""))

    corpus_upper = " ".join(svd_text_corpus).upper()
    code_upper = rust_code.upper()

    unknown_periphs: list[str] = []
    unknown_regs: list[str] = []
    address_mismatches: list[str] = []
    missing_regs: list[str] = []
    access_violations: list[str] = []
    hallucinated_assumptions: list[str] = []

    # 1. Detect unknown vendor-specific peripheral identifiers
    for cand in COMMON_HALLUCINATED_PERIPHERALS:
        if cand in valid_periphs:
            continue
        if re.search(rf"\b{cand}\b", code_upper) or re.search(rf"\b{cand.lower()}_", rust_code):
            unknown_periphs.append(cand)

    # 2. Extract field bindings like `gpio_moder: &*(0x4002_0000usize as *const Reg<u32>)`
    binding_re = re.compile(
        r"([a-zA-Z_][a-zA-Z0-9_]*)\s*:\s*&\*\(\s*(0x[0-9A-Fa-f_]+)usize\s+as\s+\*const\s+(?:ReadOnlyReg|WriteOnlyReg|Reg)<[^>]+>\s*\)"
    )
    bound_fields: dict[str, tuple[str, int]] = {}  # field_name -> (reg_ident, addr)
    matched_svd_keys: set[tuple[str, str]] = set()
    used_addresses: set[int] = set()

    for m in binding_re.finditer(rust_code):
        field_name = m.group(1)
        raw_hex = m.group(2)
        addr = _parse_hex_addr(raw_hex)
        used_addresses.add(addr)
        bound_fields[field_name] = (field_name, addr)

        if "_" in field_name:
            p_tok, r_tok = field_name.split("_", 1)
            p_up, r_up = p_tok.upper(), r_tok.upper()
            if p_up in valid_periphs:
                if r_up not in valid_regs_by_periph[p_up]:
                    unknown_regs.append(f"{p_up}.{r_up}")
                else:
                    expected_addr = int(valid_regs_by_periph[p_up][r_up]["absolute_address_int"])
                    if addr != expected_addr:
                        address_mismatches.append(
                            f"{p_up}.{r_up}: expected 0x{expected_addr:08X}, generated 0x{addr:08X}"
                        )
                    else:
                        matched_svd_keys.add((p_up, r_up))
            else:
                if p_up not in unknown_periphs:
                    unknown_periphs.append(p_up)
                unknown_regs.append(f"{p_up}.{r_up}")
                # Check whether this looks like a base mismatch for a known category
                if addr not in valid_addr_to_reg:
                    address_mismatches.append(
                        f"Unmapped address 0x{addr:08X} bound to '{field_name}' (not defined in {device_name}.svd)"
                    )
        else:
            if addr not in valid_addr_to_reg:
                address_mismatches.append(
                    f"Unmapped address 0x{addr:08X} bound to '{field_name}' (not defined in {device_name}.svd)"
                )

    # 3. Also catch ANY stray MMIO hex address cast `0xXXXXXXXXusize as *` not in SVD
    for m in re.finditer(r"(0x[0-9A-Fa-f_]{7,10})usize\s+as\s+\*", rust_code):
        addr = _parse_hex_addr(m.group(1))
        if addr not in valid_addr_to_reg and addr not in used_addresses:
            used_addresses.add(addr)
            address_mismatches.append(
                f"Stray raw pointer cast to 0x{addr:08X} (not present in {device_name}.svd)"
            )

    # 4. Check expected register mappings from Stage 2 weren't silently dropped
    if expected_mappings:
        for exp in expected_mappings:
            p_up = exp["peripheral"].upper()
            r_up = exp["register"].upper()
            exp_addr = int(exp["raw_address_hex"], 16)
            if (p_up, r_up) not in matched_svd_keys and exp_addr not in used_addresses:
                missing_regs.append(f"{p_up}.{r_up} ({exp['raw_address_hex']})")

    # 5. Access-permission violations on read-only registers (calling .write / .modify)
    for field_name, (_ident, addr) in bound_fields.items():
        if addr not in valid_addr_to_reg:
            continue
        p_up, r_up, access = valid_addr_to_reg[addr]
        acc_low = access.lower()
        if acc_low == "read-only":
            if re.search(rf"\bself\.{re.escape(field_name)}\s*\.\s*(?:write|modify)\s*\(", rust_code):
                access_violations.append(
                    f"{p_up}.{r_up} is read-only in SVD, but code calls .write()/.modify() on self.{field_name}"
                )
        elif acc_low == "write-only":
            if re.search(rf"\bself\.{re.escape(field_name)}\s*\.\s*(?:read|modify)\s*\(", rust_code):
                access_violations.append(
                    f"{p_up}.{r_up} is write-only in SVD, but code calls .read()/.modify() on self.{field_name}"
                )

    # 6. Hallucinated pin/AF/peripheral assumptions not present in SVD metadata
    for token in COMMON_HALLUCINATED_PIN_ASSUMPTIONS:
        if re.search(rf"\b{token}\b", code_upper) and not re.search(rf"\b{token}\b", corpus_upper):
            hallucinated_assumptions.append(token)

    # Check common non-SVD register suffixes referenced anywhere in doc/code struct fields
    for p_up, regs in valid_regs_by_periph.items():
        # Match `<periph>_<reg>` field names in Rust code
        for m in re.finditer(rf"\b{p_up.lower()}_([a-z0-9]+)\b", rust_code):
            r_up = m.group(1).upper()
            if r_up not in regs:
                entry = f"{p_up}.{r_up}"
                if entry not in unknown_regs:
                    unknown_regs.append(entry)

    # Deduplicate while preserving order
    unknown_periphs = list(dict.fromkeys(unknown_periphs))
    unknown_regs = list(dict.fromkeys(unknown_regs))
    address_mismatches = list(dict.fromkeys(address_mismatches))
    missing_regs = list(dict.fromkeys(missing_regs))
    access_violations = list(dict.fromkeys(access_violations))
    hallucinated_assumptions = list(dict.fromkeys(hallucinated_assumptions))

    errors: list[str] = []
    warnings: list[str] = []

    for up in unknown_periphs:
        errors.append(f"Unknown peripheral: {up}")
    for ur in unknown_regs:
        errors.append(f"Unknown register: {ur}")
    for am in address_mismatches:
        errors.append(f"Address mismatch: {am}")
    for av in access_violations:
        errors.append(f"Access permission violation: {av}")
    for mr in missing_regs:
        warnings.append(f"Missing mapped SVD register in candidate: {mr}")
    for ha in hallucinated_assumptions:
        warnings.append(f"Unverified hardware assumption not in SVD: {ha}")

    valid = len(errors) == 0

    lines: list[str] = []
    if valid:
        lines.append(f"SVD VALIDATION PASSED ({device_name})")
        lines.append(f"Verified {len(matched_svd_keys)} mapped register binding(s) against {device_name}.svd.")
        if warnings:
            lines.append("Warnings:")
            for w in warnings:
                lines.append(f"  - {w}")
    else:
        lines.append(f"SVD VALIDATION FAILED ({device_name})")
        if unknown_periphs:
            lines.append("")
            for up in unknown_periphs:
                lines.append(f"Unknown peripheral: {up}")
        if unknown_regs:
            lines.append("")
            lines.append("Unknown register:")
            for ur in unknown_regs:
                lines.append(f"    {ur}")
        if address_mismatches:
            lines.append("")
            lines.append("Address mismatch:")
            for am in address_mismatches:
                lines.append(f"    {am}")
        if access_violations:
            lines.append("")
            lines.append("Access permission violation:")
            for av in access_violations:
                lines.append(f"    {av}")
        if missing_regs:
            lines.append("")
            lines.append("Missing SVD registers referenced in C:")
            for mr in missing_regs:
                lines.append(f"    {mr}")
        if hallucinated_assumptions:
            lines.append("")
            lines.append("Unbacked hardware assumptions:")
            for ha in hallucinated_assumptions:
                lines.append(f"    {ha}")
        lines.append("")
        lines.append("Hardware semantics cannot be verified.")
        lines.append("Candidate rejected — diagnostic feedback sent to repair loop.")

    return SVDValidationResult(
        valid=valid,
        device_name=device_name,
        unknown_peripherals=unknown_periphs,
        unknown_registers=unknown_regs,
        address_mismatches=address_mismatches,
        missing_registers=missing_regs,
        access_violations=access_violations,
        hallucinated_assumptions=hallucinated_assumptions,
        errors=errors,
        warnings=warnings,
        report_text="\n".join(lines),
    )
