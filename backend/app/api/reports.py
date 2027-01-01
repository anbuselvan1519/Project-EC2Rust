from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_owned_job
from app.models import (
    C2RustTranslation,
    CDriverSource,
    CompilerFeedbackLoop,
    DeviceSVD,
    FinalRustDriver,
    LLMRefactorSession,
    Project,
    SVDRegisterMapping,
    User,
    VerificationReport,
)
from app.storage.file_store import get_project_dir

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/{job_id}")
def get_evaluation_report(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = get_owned_job(job_id, current_user, db)
    project = db.query(Project).filter(Project.project_id == job.project_id).first()
    source = (
        db.query(CDriverSource)
        .filter(CDriverSource.project_id == job.project_id)
        .order_by(CDriverSource.uploaded_at.desc())
        .first()
    )
    svd = (
        db.query(DeviceSVD)
        .filter(DeviceSVD.project_id == job.project_id)
        .order_by(DeviceSVD.uploaded_at.desc())
        .first()
    )
    c2r = db.query(C2RustTranslation).filter(C2RustTranslation.job_id == job_id).first()
    svd_map = db.query(SVDRegisterMapping).filter(SVDRegisterMapping.job_id == job_id).first()
    llm = db.query(LLMRefactorSession).filter(LLMRefactorSession.job_id == job_id).first()
    loops = (
        db.query(CompilerFeedbackLoop)
        .filter(CompilerFeedbackLoop.job_id == job_id)
        .order_by(CompilerFeedbackLoop.iteration_number.asc())
        .all()
    )
    final_drv = (
        db.query(FinalRustDriver)
        .filter(FinalRustDriver.job_id == job_id)
        .order_by(FinalRustDriver.generated_at.desc())
        .first()
    )
    if not final_drv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation report is not ready because the migration job has not generated a driver yet.",
        )
    verif = (
        db.query(VerificationReport)
        .filter(VerificationReport.output_id == final_drv.output_id)
        .order_by(VerificationReport.verified_at.desc())
        .first()
    )

    proj_dir = get_project_dir(job.project_id)
    modes_snap = {}
    modes_path = proj_dir / "reports" / f"job_{job_id}_modes.json"
    if modes_path.exists():
        try:
            modes_snap = json.loads(modes_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass

    verif_details = {}
    verif_path = proj_dir / "verification" / f"job_{job_id}_verification.json"
    if verif_path.exists():
        try:
            verif_details = json.loads(verif_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass

    cat_before = verif_details.get("category_unsafe_before", {"GPIO": 0, "UART": 0, "SPI": 0, "TIMER": 0})
    cat_after = verif_details.get("category_unsafe_after", {"GPIO": 0, "UART": 0, "SPI": 0, "TIMER": 0})

    unsafe_by_peripheral = [
        {
            "peripheral": cat,
            "before": int(cat_before.get(cat, 0)),
            "after": int(cat_after.get(cat, 0)),
        }
        for cat in ("GPIO", "UART", "SPI", "TIMER")
    ]

    repair_convergence = [
        {
            "iteration": f"Iter {l.iteration_number}",
            "iteration_number": l.iteration_number,
            "rustc_errors": l.rustc_errors_count,
            "clippy_warnings": l.clippy_warnings_count,
            "status": l.compilation_status,
        }
        for l in loops
    ]

    timing_available = bool(verif_details.get("timing_available", False))
    execution_cycles = (
        [
            {"label": "Legacy C", "cycles": None, "status": "N/A"},
            {"label": "Safe Rust", "cycles": None, "status": "N/A"},
        ]
        if not timing_available
        else verif_details.get("execution_cycles", [])
    )

    unsafe_before_total = source.unsafe_pointer_count if source else 0
    unsafe_reduction_pct = (
        round(max(0.0, (unsafe_before_total - final_drv.remaining_unsafe_blocks) / unsafe_before_total) * 100.0, 1)
        if unsafe_before_total > 0
        else None
    )

    return {
        "job_id": job.job_id,
        "project_id": job.project_id,
        "project_name": project.project_name if project else "",
        "target_architecture": project.target_architecture if project else "",
        "device_name": svd.device_name if svd else "N/A",
        "source_file_name": source.file_name if source else "N/A",
        "output_file_name": final_drv.file_name,
        "execution_mode": modes_snap.get("execution_mode", "SIMULATED"),
        "stage_modes": modes_snap.get("stage_modes", {}),
        "kpis": {
            "unsafe_ops_before": unsafe_before_total,
            "remaining_unsafe_blocks": final_drv.remaining_unsafe_blocks,
            "unsafe_percentage": final_drv.unsafe_percentage,
            "unsafe_reduction_pct": unsafe_reduction_pct,
            "lines_of_code": final_drv.lines_of_code,
            "mapped_peripherals": svd_map.mapped_peripherals_count if svd_map else 0,
            "mapped_registers": svd_map.mapped_registers_count if svd_map else 0,
            "repair_iterations": len(loops),
            "tests_passed": verif.tests_passed_count if verif else 0,
            "tests_total": verif.total_tests_count if verif else 0,
            "differential_register_match": bool(verif.differential_register_match) if verif else False,
            "cycle_overhead_percent": verif.cycle_overhead_percent if verif else None,
            "timing_available": timing_available,
            "unsafe_code_audit_score": verif.unsafe_code_audit_score if verif else 0.0,
            "model_version": llm.model_version if llm else "N/A",
            "prompt_tokens": llm.prompt_token_count if llm else 0,
            "completion_tokens": llm.completion_token_count if llm else 0,
            "c2rust_status": c2r.conversion_status if c2r else "N/A",
        },
        "charts": {
            "unsafe_by_peripheral": unsafe_by_peripheral,
            "repair_convergence": repair_convergence,
            "execution_cycles": execution_cycles,
        },
        "verification": {
            "qemu_test_status": verif.qemu_test_status if verif else "N/A",
            "execution_mode": verif_details.get("execution_mode", "SIMULATED"),
            "timing_note": verif_details.get(
                "timing_note",
                "N/A — Cycle timing is unmeasured without hardware or instrumented QEMU ELF execution.",
            ),
            "equivalence_disclaimer": verif_details.get(
                "equivalence_disclaimer",
                "Emulation-based verification provides source-level evidence only, not physical hardware equivalence.",
            ),
            "test_cases": verif_details.get("test_cases", []),
        },
        "generated_at": final_drv.generated_at,
    }
