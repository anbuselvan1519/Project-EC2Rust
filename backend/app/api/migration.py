from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_owned_job, get_owned_project
from app.models import (
    C2RustTranslation,
    CDriverSource,
    CompilerFeedbackLoop,
    DeviceSVD,
    FinalRustDriver,
    LLMRefactorSession,
    MigrationJob,
    SVDRegisterMapping,
    User,
    VerificationReport,
)
from app.pipeline.orchestrator import execute_migration_pipeline
from app.schemas import (
    C2RustTranslationResponse,
    CompilerFeedbackLoopResponse,
    FinalRustDriverResponse,
    LLMRefactorSessionResponse,
    MigrationJobDetailResponse,
    MigrationJobSummary,
    SVDRegisterMappingResponse,
    VerificationReportResponse,
)
from app.services.log_service import log_manager
from app.storage.file_store import get_project_dir

router = APIRouter(tags=["migration"])


@router.post(
    "/api/projects/{project_id}/migrate",
    response_model=MigrationJobSummary,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_migration(
    project_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MigrationJobSummary:
    project = get_owned_project(project_id, current_user, db)
    source = db.query(CDriverSource).filter(CDriverSource.project_id == project_id).first()
    svd = db.query(DeviceSVD).filter(DeviceSVD.project_id == project_id).first()

    if not source or not svd:
        missing = []
        if not source:
            missing.append("C driver source (.c/.h)")
        if not svd:
            missing.append("CMSIS-SVD metadata (.svd)")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot start migration; upload missing file(s): {', '.join(missing)}.",
        )

    job = MigrationJob(
        project_id=project.project_id,
        initiated_by=current_user.user_id,
        status="PENDING",
        target_rust_version="1.82.0-no_std",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    log_manager.reset_job(job.job_id)
    log_manager.emit(
        job.job_id,
        f"Queued migration job #{job.job_id} for project '{project.project_name}'.",
        stage="QUEUE",
        progress=1,
        project_id=project.project_id,
    )
    background_tasks.add_task(execute_migration_pipeline, job.job_id)
    return MigrationJobSummary.model_validate(job)


@router.get("/api/migration/{job_id}", response_model=MigrationJobDetailResponse)
def get_migration_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MigrationJobDetailResponse:
    job = get_owned_job(job_id, current_user, db)
    src = (
        db.query(CDriverSource)
        .filter(CDriverSource.project_id == job.project_id)
        .order_by(CDriverSource.uploaded_at.desc())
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
    verif = None
    if final_drv:
        verif = (
            db.query(VerificationReport)
            .filter(VerificationReport.output_id == final_drv.output_id)
            .order_by(VerificationReport.verified_at.desc())
            .first()
        )

    source_code = None
    if src and Path(src.file_path).exists():
        source_code = Path(src.file_path).read_text(encoding="utf-8", errors="replace")

    final_resp = None
    if final_drv:
        code_text = None
        if Path(final_drv.file_path).exists():
            code_text = Path(final_drv.file_path).read_text(encoding="utf-8", errors="replace")
        final_resp = FinalRustDriverResponse.model_validate(final_drv).model_copy(update={"code": code_text})

    # Load persisted modes + verification JSON details if present
    proj_dir = get_project_dir(job.project_id)
    modes_path = proj_dir / "reports" / f"job_{job_id}_modes.json"
    stage_modes: dict[str, str] = {}
    exec_mode = "SIMULATED"
    if modes_path.exists():
        try:
            snap = json.loads(modes_path.read_text(encoding="utf-8"))
            stage_modes = snap.get("stage_modes", {})
            exec_mode = snap.get("execution_mode", "SIMULATED")
        except (ValueError, OSError):
            pass

    verif_details = {}
    verif_path = proj_dir / "verification" / f"job_{job_id}_verification.json"
    if verif_path.exists():
        try:
            verif_details = json.loads(verif_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass

    verif_resp = None
    if verif:
        verif_resp = VerificationReportResponse(
            verification_id=verif.verification_id,
            output_id=verif.output_id,
            qemu_test_status=verif.qemu_test_status,
            tests_passed_count=verif.tests_passed_count,
            total_tests_count=verif.total_tests_count,
            differential_register_match=verif.differential_register_match,
            cycle_overhead_percent=verif.cycle_overhead_percent,
            unsafe_code_audit_score=verif.unsafe_code_audit_score,
            verified_at=verif.verified_at,
            execution_mode=verif_details.get("execution_mode", "SIMULATED"),
            timing_available=bool(verif_details.get("timing_available", False)),
            details=verif_details,
        )

    return MigrationJobDetailResponse(
        job_id=job.job_id,
        project_id=job.project_id,
        initiated_by=job.initiated_by,
        status=job.status,
        start_time=job.start_time,
        end_time=job.end_time,
        target_rust_version=job.target_rust_version,
        execution_mode=exec_mode,
        stage_modes=stage_modes,
        source_code=source_code,
        source_file_name=src.file_name if src else None,
        c2rust_translation=C2RustTranslationResponse.model_validate(c2r) if c2r else None,
        svd_mapping=SVDRegisterMappingResponse.model_validate(svd_map) if svd_map else None,
        llm_session=LLMRefactorSessionResponse.model_validate(llm) if llm else None,
        repair_loops=[CompilerFeedbackLoopResponse.model_validate(l) for l in loops],
        final_driver=final_resp,
        verification=verif_resp,
    )


@router.get("/api/migration/{job_id}/download")
def download_generated_rust(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_job(job_id, current_user, db)
    final_drv = (
        db.query(FinalRustDriver)
        .filter(FinalRustDriver.job_id == job_id)
        .order_by(FinalRustDriver.generated_at.desc())
        .first()
    )
    if not final_drv or not Path(final_drv.file_path).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated Rust driver not found.")
    return FileResponse(
        path=final_drv.file_path,
        filename=final_drv.file_name,
        media_type="text/plain; charset=utf-8",
    )


@router.get("/api/jobs")
def list_user_jobs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jobs = (
        db.query(MigrationJob)
        .filter(MigrationJob.initiated_by == current_user.user_id)
        .order_by(MigrationJob.job_id.desc())
        .limit(50)
        .all()
    )
    items = []
    for j in jobs:
        final_drv = (
            db.query(FinalRustDriver)
            .filter(FinalRustDriver.job_id == j.job_id)
            .order_by(FinalRustDriver.generated_at.desc())
            .first()
        )
        proj_dir = get_project_dir(j.project_id)
        modes_path = proj_dir / "reports" / f"job_{j.job_id}_modes.json"
        mode = "SIMULATED"
        if modes_path.exists():
            try:
                mode = json.loads(modes_path.read_text(encoding="utf-8")).get("execution_mode", "SIMULATED")
            except (ValueError, OSError):
                pass
        items.append(
            {
                "job_id": j.job_id,
                "project_id": j.project_id,
                "project_name": j.project.project_name if j.project else f"Project #{j.project_id}",
                "target_architecture": j.project.target_architecture if j.project else "ARM_CORTEX_M",
                "status": j.status,
                "execution_mode": mode,
                "start_time": j.start_time,
                "end_time": j.end_time,
                "remaining_unsafe_blocks": final_drv.remaining_unsafe_blocks if final_drv else None,
                "lines_of_code": final_drv.lines_of_code if final_drv else None,
            }
        )
    return items
