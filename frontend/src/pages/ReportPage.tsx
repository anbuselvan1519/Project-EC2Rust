import React, { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertTriangle, ArrowLeft, CheckCircle2, Clock, ShieldCheck } from 'lucide-react'
import { api } from '../api/client'
import { StatusBadge } from '../components/StatusBadge'
import { AppShell } from '../layouts/AppShell'
import type { EvaluationReport } from '../types'

export const ReportPage: React.FC = () => {
  const { jobId } = useParams<{ jobId: string }>()
  const [report, setReport] = useState<EvaluationReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!jobId) return
    api
      .getReport(Number(jobId))
      .then((res) => setReport(res))
      .catch((err) => setError(err?.message || 'Failed to load evaluation report.'))
      .finally(() => setLoading(false))
  }, [jobId])

  return (
    <AppShell>
      <div className="mx-auto max-w-7xl space-y-6 p-5 lg:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <Link
              to={report ? `/workspace/${report.project_id}` : '/dashboard'}
              className="inline-flex items-center gap-1 font-mono text-xs text-slate-400 hover:text-white"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Workspace
            </Link>
            <div className="mt-2 flex flex-wrap items-center gap-2.5">
              <h1 className="text-xl font-bold text-white">
                Evaluation Report {report ? `— Job #${report.job_id}` : ''}
              </h1>
              {report && <StatusBadge label={report.execution_mode} />}
              {report && <StatusBadge label={report.verification.qemu_test_status} />}
            </div>
            {report && (
              <p className="mt-1 font-mono text-xs text-slate-400">
                {report.project_name} · {report.device_name} ({report.target_architecture}) · {report.source_file_name} →{' '}
                {report.output_file_name}
              </p>
            )}
          </div>
        </div>

        {loading && <div className="py-16 text-center font-mono text-xs text-slate-500">Loading evaluation metrics...</div>}
        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
        )}

        {report && (
          <>
            {/* Research Integrity Disclaimer */}
            <div className="flex items-start gap-3 rounded-xl border border-amber-500/35 bg-amber-500/10 p-4 text-xs text-amber-100">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                <div className="font-semibold text-amber-300">Research Integrity & Verification Scope</div>
                <p className="mt-0.5 leading-relaxed text-amber-100/85">{report.verification.equivalence_disclaimer}</p>
              </div>
            </div>

            {/* KPI Strip */}
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
              <div className="rounded-xl border border-[#1E293B] bg-[#10172A] p-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase text-slate-400">Unsafe Before → After</span>
                  <StatusBadge label="MEASURED" />
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-white">
                  {report.kpis.unsafe_ops_before} →{' '}
                  <span className="text-emerald-400">{report.kpis.remaining_unsafe_blocks}</span>
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">
                  {report.kpis.unsafe_reduction_pct !== null
                    ? `${report.kpis.unsafe_reduction_pct}% reduction`
                    : 'N/A'}
                </div>
              </div>

              <div className="rounded-xl border border-[#1E293B] bg-[#10172A] p-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase text-slate-400">Unsafe Density</span>
                  <StatusBadge label="MEASURED" />
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-orange-300">
                  {report.kpis.unsafe_percentage}%
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">{report.kpis.lines_of_code} LOC</div>
              </div>

              <div className="rounded-xl border border-[#1E293B] bg-[#10172A] p-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase text-slate-400">SVD Mapped Regs</span>
                  <StatusBadge label="REAL" />
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-cyan-300">{report.kpis.mapped_registers}</div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">
                  {report.kpis.mapped_peripherals} peripherals
                </div>
              </div>

              <div className="rounded-xl border border-[#1E293B] bg-[#10172A] p-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase text-slate-400">QEMU Checks</span>
                  <StatusBadge label={report.verification.execution_mode} />
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-emerald-300">
                  {report.kpis.tests_passed}/{report.kpis.tests_total}
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">
                  Diff match: {report.kpis.differential_register_match ? 'YES' : 'NO'}
                </div>
              </div>

              <div className="rounded-xl border border-[#1E293B] bg-[#10172A] p-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase text-slate-400">Cycle Overhead</span>
                  <StatusBadge label={report.kpis.timing_available ? 'MEASURED' : 'N/A'} />
                </div>
                <div className="mt-2 font-mono text-xl font-bold text-slate-300">
                  {report.kpis.timing_available && report.kpis.cycle_overhead_percent !== null
                    ? `${report.kpis.cycle_overhead_percent}%`
                    : 'N/A'}
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-500">
                  {report.kpis.repair_iterations} repair iters
                </div>
              </div>
            </div>

            {/* Charts Grid */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {/* Chart A: Unsafe operations Before vs After */}
              <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
                <div className="mb-4 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-semibold text-white">
                      Chart A · Unsafe Operations Before vs. After
                    </h2>
                    <p className="font-mono text-[10px] text-slate-500">
                      Grouped by peripheral class (GPIO, UART, SPI, TIMER)
                    </p>
                  </div>
                  <StatusBadge label="MEASURED" />
                </div>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={report.charts.unsafe_by_peripheral}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="peripheral" stroke="#94A3B8" fontSize={11} />
                      <YAxis stroke="#94A3B8" fontSize={11} allowDecimals={false} />
                      <Tooltip
                        cursor={{ fill: 'rgba(148, 163, 184, 0.08)' }}
                        contentStyle={{ backgroundColor: '#0B1020', borderColor: '#334155', fontSize: 12 }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="before" name="Legacy C (Raw Ptrs)" fill="#F97316" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="after" name="Safe Rust (Isolated Boundary)" fill="#22D3EE" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>

              {/* Chart B: Compiler Repair Convergence */}
              <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
                <div className="mb-4 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-semibold text-white">
                      Chart B · Compiler-in-the-Loop Convergence
                    </h2>
                    <p className="font-mono text-[10px] text-slate-500">
                      Iteration vs. remaining rustc errors & clippy warnings
                    </p>
                  </div>
                  <StatusBadge label={report.stage_modes.stage4_repair || 'SIMULATED'} />
                </div>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={report.charts.repair_convergence}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="iteration" stroke="#94A3B8" fontSize={11} />
                      <YAxis stroke="#94A3B8" fontSize={11} allowDecimals={false} />
                      <Tooltip
                        cursor={{ fill: 'rgba(148, 163, 184, 0.08)' }}
                        contentStyle={{ backgroundColor: '#0B1020', borderColor: '#334155', fontSize: 12 }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line type="monotone" dataKey="rustc_errors" name="rustc Errors" stroke="#FB7185" strokeWidth={2.5} />
                      <Line type="monotone" dataKey="clippy_warnings" name="clippy Warnings" stroke="#FBBF24" strokeWidth={2.5} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>

            {/* Chart C: Execution Cycle Comparison (Honest N/A if unmeasured) */}
            <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-white">
                    Chart C · Execution Cycle Comparison (Legacy C vs. Safe Rust)
                  </h2>
                  <p className="font-mono text-[10px] text-slate-500">{report.verification.timing_note}</p>
                </div>
                <StatusBadge label={report.kpis.timing_available ? 'SIMULATED' : 'N/A'} />
              </div>

              {!report.kpis.timing_available ? (
                <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-[#2A3B5B] bg-[#0B1020] py-12 text-center">
                  <Clock className="mb-2 h-8 w-8 text-slate-500" />
                  <div className="font-mono text-sm font-semibold text-slate-300">
                    Cycle Count: N/A (Not Hardware-Measured)
                  </div>
                  <p className="mt-1 max-w-md text-xs text-slate-500">
                    EC2Rust does not fabricate benchmark timings. Connect a physical STM32/RISC-V target or run an
                    instrumented QEMU ELF image to populate cycle counts.
                  </p>
                </div>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={report.charts.execution_cycles}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="label" stroke="#94A3B8" fontSize={11} />
                      <YAxis stroke="#94A3B8" fontSize={11} />
                      <Tooltip />
                      <Bar dataKey="cycles" fill="#22D3EE" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            {/* Verification Checklist Table */}
            <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
              <div className="mb-4 flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                <h2 className="text-sm font-semibold text-white">Verification Evidence Checklist</h2>
              </div>
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {report.verification.test_cases.map((tc) => (
                  <div
                    key={tc.name}
                    className="flex items-start gap-2.5 rounded-lg border border-[#1E293B] bg-[#0D1426] p-3"
                  >
                    <CheckCircle2
                      className={`mt-0.5 h-4 w-4 shrink-0 ${tc.passed ? 'text-emerald-400' : 'text-rose-400'}`}
                    />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-slate-200">{tc.name}</span>
                        <span className="rounded bg-[#1A2642] px-1.5 py-0.5 font-mono text-[9px] text-cyan-300">
                          {tc.category}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-slate-400">{tc.evidence}</p>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </AppShell>
  )
}
