from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_owned_job
from app.models import FinalRustDriver, User, VerificationReport
from app.pipeline.orchestrator import run_verification_only
from app.schemas import VerificationReportResponse
from app.storage.file_store import get_project_dir

router = APIRouter(tags=["verification"])


def _build_verification_response(job_id: int, project_id: int, verif: VerificationReport) -> VerificationReportResponse:
    verif_path = get_project_dir(project_id) / "verification" / f"job_{job_id}_verification.json"
    details = {}
    if verif_path.exists():
        try:
            details = json.loads(verif_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    return VerificationReportResponse(
        verification_id=verif.verification_id,
        output_id=verif.output_id,
        qemu_test_status=verif.qemu_test_status,
        tests_passed_count=verif.tests_passed_count,
        total_tests_count=verif.total_tests_count,
        differential_register_match=verif.differential_register_match,
        cycle_overhead_percent=verif.cycle_overhead_percent,
        unsafe_code_audit_score=verif.unsafe_code_audit_score,
        verified_at=verif.verified_at,
        execution_mode=details.get("execution_mode", "SIMULATED"),
        timing_available=bool(details.get("timing_available", False)),
        details=details,
    )


@router.post("/api/migration/{job_id}/verify", response_model=VerificationReportResponse)
def verify_migration(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VerificationReportResponse:
    job = get_owned_job(job_id, current_user, db)
    try:
        verif = run_verification_only(job_id, db)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _build_verification_response(job_id, job.project_id, verif)


@router.get("/api/migration/{job_id}/verification", response_model=VerificationReportResponse)
def get_verification(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VerificationReportResponse:
    job = get_owned_job(job_id, current_user, db)
    final_drv = (
        db.query(FinalRustDriver)
        .filter(FinalRustDriver.job_id == job_id)
        .order_by(FinalRustDriver.generated_at.desc())
        .first()
    )
    if not final_drv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No generated driver available for verification.")
    verif = (
        db.query(VerificationReport)
        .filter(VerificationReport.output_id == final_drv.output_id)
        .order_by(VerificationReport.verified_at.desc())
        .first()
    )
    if not verif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification report not found for this job.")
    return _build_verification_response(job_id, job.project_id, verif)
