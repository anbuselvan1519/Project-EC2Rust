from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from lxml import etree

PERIPHERAL_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "GPIO": ("GPIO", "PORT", "PIO", "IOPORT"),
    "UART": ("UART", "USART", "LPUART", "SCI", "SERIAL"),
    "SPI": ("SPI", "QSPI", "OSPI", "SSI"),
    "TIMER": ("TIM", "TIMER", "PWM", "SYSTICK", "RTC", "GPT", "LPTIM"),
}


def _parse_int(text: str | None, default: int = 0) -> int:
    if not text:
        return default
    raw = text.strip()
    try:
        return int(raw, 0)
    except ValueError:
        return default


def _text(node: etree._Element | None, tag: str, default: str = "") -> str:
    if node is None:
        return default
    child = node.find(tag)
    if child is None or child.text is None:
        return default
    return child.text.strip()


def classify_peripheral_category(name: str, group_name: str = "") -> str:
    probe = f"{group_name} {name}".upper()
    for category, keywords in PERIPHERAL_CATEGORY_KEYWORDS.items():
        if any(kw in probe for kw in keywords):
            return category
    return "OTHER"


def parse_svd_bytes(data: bytes) -> dict[str, Any]:
    """Parse CMSIS-SVD XML safely with lxml (XXE and network entity resolution disabled)."""
    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        dtd_validation=False,
        load_dtd=False,
        recover=False,
        huge_tree=False,
    )
    try:
        root = etree.fromstring(data, parser=parser)
    except etree.XMLSyntaxError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid CMSIS-SVD XML: {exc}",
        ) from exc

    # Strip namespace prefixes if present
    def strip_ns(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    if strip_ns(root.tag) != "device":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid CMSIS-SVD: root element must be <device>.",
        )

    for el in root.iter():
        if isinstance(el.tag, str):
            el.tag = strip_ns(el.tag)

    device_name = _text(root, "name", "UNKNOWN_DEVICE")
    vendor = _text(root, "vendor", "Unknown")
    series = _text(root, "series", "")
    cpu_node = root.find("cpu")
    cpu_name = _text(cpu_node, "name", "UNKNOWN")
    default_access = _text(root, "access", "read-write")
    default_reset = _text(root, "resetValue", "0x00000000")

    peripherals_node = root.find("peripherals")
    peripherals: list[dict[str, Any]] = []
    by_name: dict[str, dict[str, Any]] = {}
    total_registers = 0

    if peripherals_node is not None:
        for p_node in peripherals_node.findall("peripheral"):
            p_name = _text(p_node, "name")
            if not p_name:
                continue
            derived_from = p_node.attrib.get("derivedFrom")
            base_addr = _parse_int(_text(p_node, "baseAddress", "0x0"))
            group_name = _text(p_node, "groupName", "")
            description = _text(p_node, "description", "")
            category = classify_peripheral_category(p_name, group_name)

            registers: list[dict[str, Any]] = []
            regs_node = p_node.find("registers")
            if regs_node is not None:
                for r_node in regs_node.findall("register"):
                    r_name = _text(r_node, "name")
                    if not r_name:
                        continue
                    offset = _parse_int(_text(r_node, "addressOffset", "0x0"))
                    size = _parse_int(_text(r_node, "size", "0x20"), 32)
                    access = _text(r_node, "access", default_access)
                    reset_val = _text(r_node, "resetValue", default_reset)
                    r_desc = _text(r_node, "description", "")
                    abs_addr = base_addr + offset

                    fields: list[dict[str, Any]] = []
                    fields_node = r_node.find("fields")
                    if fields_node is not None:
                        for f_node in fields_node.findall("field"):
                            f_name = _text(f_node, "name")
                            if not f_name:
                                continue
                            bit_offset = _parse_int(_text(f_node, "bitOffset", "0"))
                            bit_width = _parse_int(_text(f_node, "bitWidth", "1"), 1)
                            bit_range = _text(f_node, "bitRange", "")
                            if bit_range and not _text(f_node, "bitOffset"):
                                m = re.match(r"\[(\d+):(\d+)\]", bit_range)
                                if m:
                                    msb, lsb = int(m.group(1)), int(m.group(2))
                                    bit_offset = lsb
                                    bit_width = msb - lsb + 1
                            fields.append(
                                {
                                    "name": f_name,
                                    "description": _text(f_node, "description", ""),
                                    "bit_offset": bit_offset,
                                    "bit_width": bit_width,
                                    "access": _text(f_node, "access", access),
                                }
                            )

                    registers.append(
                        {
                            "name": r_name,
                            "description": r_desc,
                            "offset_hex": f"0x{offset:02X}",
                            "offset_int": offset,
                            "absolute_address_hex": f"0x{abs_addr:08X}",
                            "absolute_address_int": abs_addr,
                            "size_bits": size,
                            "access": access,
                            "reset_value": reset_val,
                            "pac_symbol": f"pac::{p_name.lower()}::{r_name.lower()}",
                            "fields": fields,
                        }
                    )
            elif derived_from and derived_from in by_name:
                # Copy register definitions with adjusted base address
                for src_reg in by_name[derived_from]["registers"]:
                    new_abs = base_addr + src_reg["offset_int"]
                    registers.append(
                        {
                            **src_reg,
                            "absolute_address_hex": f"0x{new_abs:08X}",
                            "absolute_address_int": new_abs,
                            "pac_symbol": f"pac::{p_name.lower()}::{src_reg['name'].lower()}",
                        }
                    )

            total_registers += len(registers)
            p_entry = {
                "name": p_name,
                "group_name": group_name or category,
                "category": category,
                "description": description,
                "base_address_hex": f"0x{base_addr:08X}",
                "base_address_int": base_addr,
                "registers_count": len(registers),
                "registers": registers,
            }
            peripherals.append(p_entry)
            by_name[p_name] = p_entry

    return {
        "device_name": device_name,
        "vendor": vendor,
        "series": series,
        "cpu": cpu_name,
        "total_peripherals": len(peripherals),
        "total_registers": total_registers,
        "peripherals": peripherals,
    }


def parse_svd_file(path: Path | str) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SVD file missing on disk.")
    return parse_svd_bytes(p.read_bytes())


def count_unsafe_pointer_ops(c_code: str) -> dict[str, Any]:
    """Static heuristic scan counting raw pointer casts, volatile accesses, and dereferences in C."""
    volatile_casts = re.findall(r"\(\s*volatile\s+[A-Za-z0-9_]+\s*\*\s*\)", c_code)
    ptr_derefs = re.findall(r"\*\s*\(\s*volatile\s+[^)]+\)", c_code)
    hex_addresses = sorted(set(re.findall(r"0x[0-9A-Fa-f]{4,8}", c_code)))
    raw_ptr_decls = re.findall(r"\b(?:uint8_t|uint16_t|uint32_t|char|void|int)\s*\*", c_code)
    total_ops = len(volatile_casts) + len(ptr_derefs) + max(0, len(raw_ptr_decls) - len(volatile_casts))
    return {
        "volatile_casts": len(volatile_casts),
        "volatile_dereferences": len(ptr_derefs),
        "raw_pointer_decls": len(raw_ptr_decls),
        "hex_addresses": hex_addresses,
        "total_unsafe_pointer_ops": max(total_ops, len(volatile_casts)),
    }


def load_json_safe(raw: str, fallback: Any = None) -> Any:
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return fallback if fallback is not None else {}
