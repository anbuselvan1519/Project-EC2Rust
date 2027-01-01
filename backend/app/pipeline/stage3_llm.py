from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.services.llm_service import get_llm_client
from app.services.log_service import log_manager
from app.storage.file_store import save_project_text


@dataclass
class Stage3Result:
    execution_mode: str  # REAL | SIMULATED
    model_version: str
    prompt_token_count: int
    completion_token_count: int
    candidate_rust_code: str
    c_slice_lines: int
    notes: str


def slice_hardware_relevant_code(c_code: str) -> str:
    """Extract hardware-touching C lines (MMIO macros, volatile ops, functions calling them)."""
    interesting_lines: list[str] = []
    in_fn = False
    brace_depth = 0
    current_block: list[str] = []
    block_is_hw = False

    hw_pattern = re.compile(
        r"\b(volatile|GPIO|UART|USART|SPI|TIM|BASE|MODER|ODR|AFRH|OSPEEDR|SR|DR|BRR|CR1|CR2|CNT|ARR|0x[0-9A-Fa-f]{4,8})\b"
    )

    for line in c_code.splitlines():
        stripped = line.strip()
        if stripped.startswith("#define") and hw_pattern.search(stripped):
            interesting_lines.append(line)
            continue

        if not in_fn and re.match(r"^(?:static\s+)?(?:void|int|uint8_t|uint16_t|uint32_t|bool)\s+[a-zA-Z_][a-zA-Z0-9_]*\s*\(", stripped):
            in_fn = True
            current_block = [line]
            block_is_hw = bool(hw_pattern.search(line))
            brace_depth = line.count("{") - line.count("}")
            if brace_depth <= 0 and "{" in line:
                if block_is_hw:
                    interesting_lines.extend(current_block)
                in_fn = False
                current_block = []
            continue

        if in_fn:
            current_block.append(line)
            if hw_pattern.search(line):
                block_is_hw = True
            brace_depth += line.count("{") - line.count("}")
            if brace_depth <= 0:
                if block_is_hw:
                    interesting_lines.extend(current_block)
                    interesting_lines.append("")
                in_fn = False
                current_block = []

    if not interesting_lines:
        return c_code
    return "\n".join(interesting_lines)


def run_stage3_llm_refactor(
    *,
    job_id: int,
    project_id: int,
    c_code: str,
    c2rust_ir: str,
    svd_mappings: list[dict[str, Any]],
    target_arch: str,
    device_name: str,
    source_file_name: str,
    c_safety_findings: list[dict[str, str]] | None = None,
) -> Stage3Result:
    c_slice = slice_hardware_relevant_code(c_code)
    c_slice_lines = len(c_slice.splitlines())
    save_project_text(project_id, "ast", f"job_{job_id}_c_hw_slice.c", c_slice)

    log_manager.emit(
        job_id,
        f"Program slicer isolated {c_slice_lines} hardware-relevant C lines with {len(svd_mappings)} SVD register constraints.",
        stage="STAGE_3_LLM",
        progress=52,
        project_id=project_id,
    )

    client = get_llm_client()
    result = client.refactor(
        c_slice=c_slice,
        c2rust_slice=c2rust_ir,
        svd_mappings=svd_mappings,
        target_arch=target_arch,
        device_name=device_name,
        source_file_name=source_file_name,
        c_safety_findings=c_safety_findings,
    )

    save_project_text(project_id, "intermediate", f"job_{job_id}_llm_candidate.rs", result.candidate_rust_code)
    log_manager.emit(
        job_id,
        f"Stage 3 complete ({result.execution_mode}): model={result.model_version}, prompt_tokens={result.prompt_tokens}, completion_tokens={result.completion_tokens}. {result.notes}",
        stage="STAGE_3_LLM",
        mode=result.execution_mode,
        progress=64,
        project_id=project_id,
    )

    return Stage3Result(
        execution_mode=result.execution_mode,
        model_version=result.model_version,
        prompt_token_count=result.prompt_tokens,
        completion_token_count=result.completion_tokens,
        candidate_rust_code=result.candidate_rust_code,
        c_slice_lines=c_slice_lines,
        notes=result.notes,
    )
