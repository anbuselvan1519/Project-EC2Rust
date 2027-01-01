from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    C2RustTranslation,
    CDriverSource,
    CompilerFeedbackLoop,
    DeviceSVD,
    FinalRustDriver,
    LLMRefactorSession,
    MigrationJob,
    Project,
    SVDRegisterMapping,
    VerificationReport,
)
from app.pipeline.stage1_c2rust import run_stage1_c2rust
from app.pipeline.stage2_svd import run_stage2_svd_mapping
from app.pipeline.stage3_llm import run_stage3_llm_refactor
from app.pipeline.stage4_repair import run_stage4_compiler_repair
from app.pipeline.stage5_verification import run_stage6_verification
from app.services.log_service import log_manager
from app.services.svd_parser import count_unsafe_pointer_ops
from app.storage.file_store import save_project_text


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def execute_migration_pipeline(job_id: int) -> None:
    """Run the 6-stage EC2Rust pipeline in a dedicated DB session (safe for FastAPI BackgroundTasks)."""
    db: Session = SessionLocal()
    try:
        job = db.query(MigrationJob).filter(MigrationJob.job_id == job_id).first()
        if not job:
            return
        project = db.query(Project).filter(Project.project_id == job.project_id).first()
        if not project:
            return

        source = (
            db.query(CDriverSource)
            .filter(CDriverSource.project_id == project.project_id)
            .order_by(CDriverSource.uploaded_at.desc())
            .first()
        )
        svd = (
            db.query(DeviceSVD)
            .filter(DeviceSVD.project_id == project.project_id)
            .order_by(DeviceSVD.uploaded_at.desc())
            .first()
        )

        if not source or not svd:
            job.status = "FAILED"
            job.end_time = _utcnow()
            project.status = "FAILED"
            db.commit()
            log_manager.emit(
                job_id,
                "Migration aborted: both a C driver source (.c/.h) and a CMSIS-SVD file (.svd) are required.",
                level="ERROR",
                stage="PIPELINE",
                project_id=project.project_id,
            )
            log_manager.close_job(job_id, "FAILED")
            return

        job.status = "RUNNING"
        job.start_time = _utcnow()
        project.status = "RUNNING"
        db.commit()

        log_manager.emit(
            job_id,
            f"EC2Rust pipeline started for '{project.project_name}' (target={project.target_architecture}, source={source.file_name}, svd={svd.device_name}).",
            stage="PIPELINE",
            progress=5,
            project_id=project.project_id,
        )

        c_code = Path(source.file_path).read_text(encoding="utf-8", errors="replace")

        # Stage 1: C2Rust IR
        s1 = run_stage1_c2rust(
            job_id=job_id,
            project_id=project.project_id,
            source_file_path=source.file_path,
            source_file_name=source.file_name,
            c_code=c_code,
        )
        db.add(
            C2RustTranslation(
                job_id=job_id,
                source_id=source.source_id,
                raw_ast_path=s1.raw_ast_path,
                generated_unsafe_rust_code=s1.unsafe_rust_code,
                conversion_status=s1.conversion_status,
            )
        )
        db.commit()

        # Stage 2: CMSIS-SVD Parsing & Register Mapping
        s2 = run_stage2_svd_mapping(
            job_id=job_id,
            project_id=project.project_id,
            svd_file_path=svd.svd_file_path,
            c_code=c_code,
            target_arch=project.target_architecture,
        )
        db.add(
            SVDRegisterMapping(
                job_id=job_id,
                svd_id=svd.svd_id,
                mapped_peripherals_count=s2.mapped_peripherals_count,
                mapped_registers_count=s2.mapped_registers_count,
                pac_symbols_json=s2.pac_symbols_json,
            )
        )
        db.commit()

        # Stage 3: AST/Program Slicing + Constrained LLM Refactoring
        s3 = run_stage3_llm_refactor(
            job_id=job_id,
            project_id=project.project_id,
            c_code=c_code,
            c2rust_ir=s1.unsafe_rust_code,
            svd_mappings=s2.mappings,
            target_arch=project.target_architecture,
            device_name=s2.device_name,
            source_file_name=source.file_name,
            c_safety_findings=s2.c_safety_findings,
        )
        db.add(
            LLMRefactorSession(
                job_id=job_id,
                model_version=s3.model_version,
                prompt_token_count=s3.prompt_token_count,
                completion_token_count=s3.completion_token_count,
                candidate_rust_code=s3.candidate_rust_code,
            )
        )
        db.commit()

        # Stage 4 + 5: Compiler-in-the-Loop Repair & Safe Rust Driver Generation
        source_stem = Path(source.file_name).stem
        s4 = run_stage4_compiler_repair(
            job_id=job_id,
            project_id=project.project_id,
            candidate_code=s3.candidate_rust_code,
            source_stem=source_stem,
            svd_peripherals_tree=s2.pac_symbols_payload.get("peripherals_tree", []),
            svd_device_name=s2.device_name,
            expected_mappings=s2.mappings,
        )
        for rec in s4.iterations:
            db.add(
                CompilerFeedbackLoop(
                    job_id=job_id,
                    iteration_number=rec.iteration_number,
                    compilation_status=rec.compilation_status,
                    rustc_errors_count=rec.rustc_errors_count,
                    clippy_warnings_count=rec.clippy_warnings_count,
                    diagnostics_log=rec.diagnostics_log,
                    repair_patch_code=rec.repair_patch_code,
                )
            )
        driver_filename = f"{source_stem}_safe.rs"
        driver_path = save_project_text(project.project_id, "rust", driver_filename, s4.final_code)
        final_driver = FinalRustDriver(
            job_id=job_id,
            file_name=driver_filename,
            file_path=str(driver_path),
            lines_of_code=s4.lines_of_code,
            remaining_unsafe_blocks=s4.remaining_unsafe_blocks,
            unsafe_percentage=s4.unsafe_percentage,
            file_size_bytes=driver_path.stat().st_size,
        )
        db.add(final_driver)
        db.commit()
        db.refresh(final_driver)

        # Stage 6: Verification & Unsafe Audit
        s6 = run_stage6_verification(
            job_id=job_id,
            project_id=project.project_id,
            target_arch=project.target_architecture,
            rust_code=s4.final_code,
            unsafe_ops_before=s1.unsafe_pointer_ops_before,
            remaining_unsafe_blocks=s4.remaining_unsafe_blocks,
            mapped_registers_count=s2.mapped_registers_count,
            mapped_peripherals=s2.pac_symbols_payload.get("matched_peripherals", []),
            category_before_counts=s2.category_before_counts,
        )
        db.add(
            VerificationReport(
                output_id=final_driver.output_id,
                qemu_test_status=s6.qemu_test_status,
                tests_passed_count=s6.tests_passed_count,
                total_tests_count=s6.total_tests_count,
                differential_register_match=s6.differential_register_match,
                cycle_overhead_percent=s6.cycle_overhead_percent,
                unsafe_code_audit_score=s6.unsafe_code_audit_score,
            )
        )

        # Persist complete report snapshot metadata
        report_snapshot = {
            "job_id": job_id,
            "project_id": project.project_id,
            "stage_modes": {
                "stage1_c2rust": s1.execution_mode,
                "stage2_svd": s2.execution_mode,
                "stage3_llm": s3.execution_mode,
                "stage4_repair": s4.execution_mode,
                "stage5_driver_gen": "MEASURED",
                "stage6_verification": s6.execution_mode,
            },
            "execution_mode": "REAL"
            if all(m in {"REAL", "MEASURED"} for m in (s1.execution_mode, s3.execution_mode, s4.execution_mode, s6.execution_mode))
            else "SIMULATED",
        }
        save_project_text(project.project_id, "reports", f"job_{job_id}_modes.json", json.dumps(report_snapshot, indent=2))

        job.status = "COMPLETED"
        job.end_time = _utcnow()
        project.status = "COMPLETED"
        db.commit()
        log_manager.close_job(job_id, "COMPLETED")
    except Exception as exc:
        db.rollback()
        try:
            job = db.query(MigrationJob).filter(MigrationJob.job_id == job_id).first()
            if job:
                job.status = "FAILED"
                job.end_time = _utcnow()
                project = db.query(Project).filter(Project.project_id == job.project_id).first()
                if project:
                    project.status = "FAILED"
                db.commit()
        except Exception:
            db.rollback()
        log_manager.emit(job_id, f"Pipeline failed with error: {exc}", level="ERROR", stage="PIPELINE")
        log_manager.close_job(job_id, "FAILED")
    finally:
        db.close()


def run_verification_only(job_id: int, db: Session) -> VerificationReport:
    """Re-run Stage 6 verification on an existing completed job's final Rust driver."""
    job = db.query(MigrationJob).filter(MigrationJob.job_id == job_id).first()
    if not job:
        raise ValueError("Migration job not found.")
    project = db.query(Project).filter(Project.project_id == job.project_id).first()
    driver = (
        db.query(FinalRustDriver)
        .filter(FinalRustDriver.job_id == job_id)
        .order_by(FinalRustDriver.generated_at.desc())
        .first()
    )
    if not project or not driver:
        raise ValueError("No generated Rust driver found for this job.")

    source = (
        db.query(CDriverSource)
        .filter(CDriverSource.project_id == project.project_id)
        .order_by(CDriverSource.uploaded_at.desc())
        .first()
    )
    svd_map = (
        db.query(SVDRegisterMapping)
        .filter(SVDRegisterMapping.job_id == job_id)
        .order_by(SVDRegisterMapping.resolved_at.desc())
        .first()
    )

    rust_code = Path(driver.file_path).read_text(encoding="utf-8", errors="replace")
    unsafe_before = source.unsafe_pointer_count if source else count_unsafe_pointer_ops("")["total_unsafe_pointer_ops"]
    map_payload = json.loads(svd_map.pac_symbols_json) if svd_map else {}

    res = run_stage6_verification(
        job_id=job_id,
        project_id=project.project_id,
        target_arch=project.target_architecture,
        rust_code=rust_code,
        unsafe_ops_before=unsafe_before,
        remaining_unsafe_blocks=driver.remaining_unsafe_blocks,
        mapped_registers_count=svd_map.mapped_registers_count if svd_map else 0,
        mapped_peripherals=map_payload.get("matched_peripherals", []),
        category_before_counts=map_payload.get("category_register_hits", {"GPIO": 0, "UART": 0, "SPI": 0, "TIMER": 0}),
    )

    # Remove old report rows for clean latest snapshot
    report = VerificationReport(
        output_id=driver.output_id,
        qemu_test_status=res.qemu_test_status,
        tests_passed_count=res.tests_passed_count,
        total_tests_count=res.total_tests_count,
        differential_register_match=res.differential_register_match,
        cycle_overhead_percent=res.cycle_overhead_percent,
        unsafe_code_audit_score=res.unsafe_code_audit_score,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
