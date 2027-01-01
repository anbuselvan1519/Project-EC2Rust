export type TargetArchitecture = 'ARM_CORTEX_M' | 'RISCV'

export interface User {
  user_id: number
  username: string
  email: string
  role: string
  institution?: string | null
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user: User
}

export interface ToolStatus {
  tool: string
  binary: string
  available: boolean
  path: string | null
  version: string | null
  mode: 'REAL' | 'SIMULATED'
  status: string
  purpose: string
}

export interface SystemToolsResponse {
  tools: Record<string, ToolStatus>
  summary: {
    available_count: number
    total_count: number
    default_execution_mode: string
    llm_provider: string
    llm_model: string
  }
}

export interface MigrationJobSummary {
  job_id: number
  project_id: number
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | string
  start_time: string | null
  end_time: string | null
  target_rust_version: string
}

export interface CDriverSource {
  source_id: number
  project_id: number
  file_name: string
  file_size_bytes: number
  unsafe_pointer_count: number
  uploaded_at: string
}

export interface DeviceSVD {
  svd_id: number
  project_id: number
  device_name: string
  vendor: string | null
  total_peripherals: number
  total_registers: number
  uploaded_at: string
}

export interface Project {
  project_id: number
  user_id: number
  project_name: string
  target_architecture: TargetArchitecture
  created_at: string
  status: string
  sources_count: number
  svds_count: number
  latest_job: MigrationJobSummary | null
}

export interface ProjectDetail extends Project {
  sources: CDriverSource[]
  svds: DeviceSVD[]
  jobs: MigrationJobSummary[]
}

export interface SVDField {
  name: string
  description: string
  bit_offset: number
  bit_width: number
  access: string
}

export interface SVDRegister {
  name: string
  description: string
  offset_hex: string
  absolute_address_hex: string
  size_bits: number
  access: string
  reset_value: string
  pac_symbol: string
  fields: SVDField[]
}

export interface SVDPeripheral {
  name: string
  group_name: string
  category: string
  description: string
  base_address_hex: string
  registers_count: number
  registers: SVDRegister[]
}

export interface SVDRegistersResponse {
  device_name: string | null
  vendor?: string
  cpu?: string
  total_peripherals?: number
  total_registers?: number
  peripherals: SVDPeripheral[]
}

export interface CompilerFeedbackLoop {
  loop_id: number
  job_id: number
  iteration_number: number
  compilation_status: string
  rustc_errors_count: number
  clippy_warnings_count: number
  diagnostics_log: string
  repair_patch_code: string
  processed_at: string
}

export interface FinalRustDriver {
  output_id: number
  job_id: number
  file_name: string
  lines_of_code: number
  remaining_unsafe_blocks: number
  unsafe_percentage: number
  file_size_bytes: number
  generated_at: string
  code?: string | null
}

export interface VerificationReport {
  verification_id: number
  output_id: number
  qemu_test_status: string
  tests_passed_count: number
  total_tests_count: number
  differential_register_match: boolean
  cycle_overhead_percent: number | null
  unsafe_code_audit_score: number
  verified_at: string
  execution_mode: string
  timing_available: boolean
  details: Record<string, any>
}

export interface MigrationJobDetail {
  job_id: number
  project_id: number
  initiated_by: number
  status: string
  start_time: string | null
  end_time: string | null
  target_rust_version: string
  execution_mode: string
  stage_modes: Record<string, string>
  source_code?: string | null
  source_file_name?: string | null
  c2rust_translation?: {
    translation_id: number
    raw_ast_path: string
    generated_unsafe_rust_code: string
    conversion_status: string
  } | null
  svd_mapping?: {
    mapping_id: number
    mapped_peripherals_count: number
    mapped_registers_count: number
    pac_symbols_json: string
  } | null
  llm_session?: {
    session_id: number
    model_version: string
    prompt_token_count: number
    completion_token_count: number
    candidate_rust_code: string
  } | null
  repair_loops: CompilerFeedbackLoop[]
  final_driver?: FinalRustDriver | null
  verification?: VerificationReport | null
}

export interface UserJobRow {
  job_id: number
  project_id: number
  project_name: string
  target_architecture: string
  status: string
  execution_mode: string
  start_time: string | null
  end_time: string | null
  remaining_unsafe_blocks: number | null
  lines_of_code: number | null
}

export interface EvaluationReport {
  job_id: number
  project_id: number
  project_name: string
  target_architecture: string
  device_name: string
  source_file_name: string
  output_file_name: string
  execution_mode: string
  stage_modes: Record<string, string>
  kpis: {
    unsafe_ops_before: number
    remaining_unsafe_blocks: number
    unsafe_percentage: number
    unsafe_reduction_pct: number | null
    lines_of_code: number
    mapped_peripherals: number
    mapped_registers: number
    repair_iterations: number
    tests_passed: number
    tests_total: number
    differential_register_match: boolean
    cycle_overhead_percent: number | null
    timing_available: boolean
    unsafe_code_audit_score: number
    model_version: string
    prompt_tokens: number
    completion_tokens: number
    c2rust_status: string
  }
  charts: {
    unsafe_by_peripheral: Array<{ peripheral: string; before: number; after: number }>
    repair_convergence: Array<{
      iteration: string
      iteration_number: number
      rustc_errors: number
      clippy_warnings: number
      status: string
    }>
    execution_cycles: Array<{ label: string; cycles: number | null; status: string }>
  }
  verification: {
    qemu_test_status: string
    execution_mode: string
    timing_note: string
    equivalence_disclaimer: string
    test_cases: Array<{ name: string; category: string; passed: boolean; evidence: string }>
  }
  generated_at: string
}

export interface SSELogEvent {
  seq: number
  timestamp: string
  level: 'INFO' | 'WARN' | 'ERROR' | string
  stage: string
  message: string
  execution_mode?: string
  progress?: number
}
