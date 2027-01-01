from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False, default="researcher")
    institution: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    projects: Mapped[list[Project]] = relationship(
        "Project",
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    migration_jobs: Mapped[list[MigrationJob]] = relationship(
        "MigrationJob",
        back_populates="initiator",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Project(Base):
    __tablename__ = "projects"

    project_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_name: Mapped[str] = mapped_column(String(140), nullable=False)
    target_architecture: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ARM_CORTEX_M",
    )  # ARM_CORTEX_M | RISCV
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="CREATED")

    owner: Mapped[User] = relationship("User", back_populates="projects")
    svds: Mapped[list[DeviceSVD]] = relationship(
        "DeviceSVD",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    sources: Mapped[list[CDriverSource]] = relationship(
        "CDriverSource",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    jobs: Mapped[list[MigrationJob]] = relationship(
        "MigrationJob",
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DeviceSVD(Base):
    __tablename__ = "device_svds"

    svd_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("projects.project_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_name: Mapped[str] = mapped_column(String(120), nullable=False)
    vendor: Mapped[str | None] = mapped_column(String(120), nullable=True)
    svd_file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    total_peripherals: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_registers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped[Project] = relationship("Project", back_populates="svds")
    register_mappings: Mapped[list[SVDRegisterMapping]] = relationship(
        "SVDRegisterMapping",
        back_populates="svd",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class CDriverSource(Base):
    __tablename__ = "c_driver_sources"

    source_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("projects.project_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(String(180), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unsafe_pointer_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped[Project] = relationship("Project", back_populates="sources")
    translations: Mapped[list[C2RustTranslation]] = relationship(
        "C2RustTranslation",
        back_populates="source",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class MigrationJob(Base):
    __tablename__ = "migration_jobs"

    job_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("projects.project_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    initiated_by: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING",
    )  # PENDING | RUNNING | COMPLETED | FAILED
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    target_rust_version: Mapped[str] = mapped_column(String(40), nullable=False, default="1.82.0-no_std")

    project: Mapped[Project] = relationship("Project", back_populates="jobs")
    initiator: Mapped[User] = relationship("User", back_populates="migration_jobs")

    c2rust_translations: Mapped[list[C2RustTranslation]] = relationship(
        "C2RustTranslation",
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    svd_mappings: Mapped[list[SVDRegisterMapping]] = relationship(
        "SVDRegisterMapping",
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    llm_sessions: Mapped[list[LLMRefactorSession]] = relationship(
        "LLMRefactorSession",
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    repair_loops: Mapped[list[CompilerFeedbackLoop]] = relationship(
        "CompilerFeedbackLoop",
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    final_drivers: Mapped[list[FinalRustDriver]] = relationship(
        "FinalRustDriver",
        back_populates="job",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class C2RustTranslation(Base):
    __tablename__ = "c2rust_translations"

    translation_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("migration_jobs.job_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("c_driver_sources.source_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    raw_ast_path: Mapped[str] = mapped_column(String(512), nullable=False)
    generated_unsafe_rust_code: Mapped[str] = mapped_column(Text, nullable=False)
    conversion_status: Mapped[str] = mapped_column(String(40), nullable=False, default="SIMULATED")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    job: Mapped[MigrationJob] = relationship("MigrationJob", back_populates="c2rust_translations")
    source: Mapped[CDriverSource] = relationship("CDriverSource", back_populates="translations")


class SVDRegisterMapping(Base):
    __tablename__ = "svd_register_mappings"

    mapping_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("migration_jobs.job_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    svd_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("device_svds.svd_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mapped_peripherals_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mapped_registers_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pac_symbols_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    job: Mapped[MigrationJob] = relationship("MigrationJob", back_populates="svd_mappings")
    svd: Mapped[DeviceSVD] = relationship("DeviceSVD", back_populates="register_mappings")


class LLMRefactorSession(Base):
    __tablename__ = "llm_refactor_sessions"

    session_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("migration_jobs.job_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_version: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    candidate_rust_code: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    job: Mapped[MigrationJob] = relationship("MigrationJob", back_populates="llm_sessions")


class CompilerFeedbackLoop(Base):
    __tablename__ = "compiler_feedback_loops"

    loop_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("migration_jobs.job_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    iteration_number: Mapped[int] = mapped_column(Integer, nullable=False)
    compilation_status: Mapped[str] = mapped_column(String(40), nullable=False)
    rustc_errors_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clippy_warnings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    diagnostics_log: Mapped[str] = mapped_column(Text, nullable=False, default="")
    repair_patch_code: Mapped[str] = mapped_column(Text, nullable=False, default="")
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    job: Mapped[MigrationJob] = relationship("MigrationJob", back_populates="repair_loops")


class FinalRustDriver(Base):
    __tablename__ = "final_rust_drivers"

    output_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("migration_jobs.job_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(String(180), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    lines_of_code: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remaining_unsafe_blocks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unsafe_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    job: Mapped[MigrationJob] = relationship("MigrationJob", back_populates="final_drivers")
    verification_reports: Mapped[list[VerificationReport]] = relationship(
        "VerificationReport",
        back_populates="output",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class VerificationReport(Base):
    __tablename__ = "verification_reports"

    verification_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    output_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("final_rust_drivers.output_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    qemu_test_status: Mapped[str] = mapped_column(String(40), nullable=False, default="SIMULATED_PASS")
    tests_passed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tests_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    differential_register_match: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cycle_overhead_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    unsafe_code_audit_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    output: Mapped[FinalRustDriver] = relationship("FinalRustDriver", back_populates="verification_reports")
