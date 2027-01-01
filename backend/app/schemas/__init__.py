from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Auth ----------
class UserRegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    institution: Optional[str] = Field(default=None, max_length=160)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    username: str
    email: EmailStr
    role: str
    institution: Optional[str] = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# ---------- Projects ----------
TargetArchitecture = Literal["ARM_CORTEX_M", "RISCV"]


class ProjectCreateRequest(BaseModel):
    project_name: str = Field(min_length=2, max_length=140)
    target_architecture: TargetArchitecture = "ARM_CORTEX_M"


class CDriverSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_id: int
    project_id: int
    file_name: str
    file_size_bytes: int
    unsafe_pointer_count: int
    uploaded_at: datetime


class DeviceSVDResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    svd_id: int
    project_id: int
    device_name: str
    vendor: Optional[str] = None
    total_peripherals: int
    total_registers: int
    uploaded_at: datetime


class MigrationJobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    project_id: int
    status: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    target_rust_version: str


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: int
    user_id: int
    project_name: str
    target_architecture: str
    created_at: datetime
    status: str
    sources_count: int = 0
    svds_count: int = 0
    latest_job: Optional[MigrationJobSummary] = None


class ProjectDetailResponse(ProjectResponse):
    sources: list[CDriverSourceResponse] = []
    svds: list[DeviceSVDResponse] = []
    jobs: list[MigrationJobSummary] = []


# ---------- Migration ----------
class C2RustTranslationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    translation_id: int
    job_id: int
    source_id: int
    raw_ast_path: str
    generated_unsafe_rust_code: str
    conversion_status: str
    timestamp: datetime


class SVDRegisterMappingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    mapping_id: int
    job_id: int
    svd_id: int
    mapped_peripherals_count: int
    mapped_registers_count: int
    pac_symbols_json: str
    resolved_at: datetime


class LLMRefactorSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: int
    job_id: int
    model_version: str
    prompt_token_count: int
    completion_token_count: int
    candidate_rust_code: str
    generated_at: datetime


class CompilerFeedbackLoopResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    loop_id: int
    job_id: int
    iteration_number: int
    compilation_status: str
    rustc_errors_count: int
    clippy_warnings_count: int
    diagnostics_log: str
    repair_patch_code: str
    processed_at: datetime


class FinalRustDriverResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    output_id: int
    job_id: int
    file_name: str
    lines_of_code: int
    remaining_unsafe_blocks: int
    unsafe_percentage: float
    file_size_bytes: int
    generated_at: datetime
    code: Optional[str] = None


class VerificationReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    verification_id: int
    output_id: int
    qemu_test_status: str
    tests_passed_count: int
    total_tests_count: int
    differential_register_match: bool
    cycle_overhead_percent: Optional[float] = None
    unsafe_code_audit_score: float
    verified_at: datetime
    execution_mode: str = "SIMULATED"
    timing_available: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class MigrationJobDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    project_id: int
    initiated_by: int
    status: str
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    target_rust_version: str
    execution_mode: str = "SIMULATED"
    stage_modes: dict[str, str] = Field(default_factory=dict)
    source_code: Optional[str] = None
    source_file_name: Optional[str] = None
    c2rust_translation: Optional[C2RustTranslationResponse] = None
    svd_mapping: Optional[SVDRegisterMappingResponse] = None
    llm_session: Optional[LLMRefactorSessionResponse] = None
    repair_loops: list[CompilerFeedbackLoopResponse] = []
    final_driver: Optional[FinalRustDriverResponse] = None
    verification: Optional[VerificationReportResponse] = None
