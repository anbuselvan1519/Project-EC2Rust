import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import Editor from '@monaco-editor/react'
import { FitAddon } from '@xterm/addon-fit'
import { Terminal as XTerm } from '@xterm/xterm'
import '@xterm/xterm/css/xterm.css'
import {
  BarChart3,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Cpu,
  Download,
  FileCode2,
  GitCompare,
  PanelLeftClose,
  PanelLeftOpen,
  Play,
  ShieldCheck,
  Terminal,
  Upload,
  Wand2,
} from 'lucide-react'
import { api, getStoredToken } from '../api/client'
import { StatusBadge } from '../components/StatusBadge'
import { AppShell } from '../layouts/AppShell'
import type { MigrationJobDetail, ProjectDetail, SSELogEvent, SVDRegistersResponse } from '../types'

const PIPELINE_STAGES = [
  { key: 'stage1_c2rust', label: '01 C2Rust IR' },
  { key: 'stage2_svd', label: '02 SVD Map' },
  { key: 'stage3_llm', label: '03 LLM Refactor' },
  { key: 'stage4_repair', label: '04 Compiler Loop' },
  { key: 'stage5_driver_gen', label: '05 Safe Driver' },
  { key: 'stage6_verification', label: '06 QEMU Verify' },
]

export const WorkspacePage: React.FC = () => {
  const { projectId } = useParams<{ projectId: string }>()
  const pid = Number(projectId)

  const [project, setProject] = useState<ProjectDetail | null>(null)
  const [sourceCode, setSourceCode] = useState<string>('// Upload a .c/.h driver file to begin.')
  const [sourceFileName, setSourceFileName] = useState<string>('No source')
  const [registers, setRegisters] = useState<SVDRegistersResponse | null>(null)
  const [job, setJob] = useState<MigrationJobDetail | null>(null)
  const [activeTab, setActiveTab] = useState<'terminal' | 'diagnostics' | 'pipeline'>('terminal')
  const [showAstModal, setShowAstModal] = useState(false)
  const [treeOpen, setTreeOpen] = useState(true)
  const [expandedPeriphs, setExpandedPeriphs] = useState<Record<string, boolean>>({})
  const [migrating, setMigrating] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [statusMsg, setStatusMsg] = useState<string | null>(null)
  const [rustFormattedOverride, setRustFormattedOverride] = useState<string | null>(null)

  const xtermHostRef = useRef<HTMLDivElement | null>(null)
  const xtermRef = useRef<XTerm | null>(null)
  const fitRef = useRef<FitAddon | null>(null)
  const sseRef = useRef<EventSource | null>(null)

  const appendTerminalLine = useCallback((text: string, colorCode = '') => {
    const term = xtermRef.current
    if (!term) return
    const reset = colorCode ? '\x1b[0m' : ''
    term.writeln(`${colorCode}${text}${reset}`)
  }, [])

  // Mount xterm.js once
  useEffect(() => {
    if (!xtermHostRef.current || xtermRef.current) return
    const term = new XTerm({
      theme: {
        background: '#080C18',
        foreground: '#CBD5E1',
        cursor: '#F97316',
        selectionBackground: '#334155',
      },
      fontFamily: '"JetBrains Mono", "Fira Code", monospace',
      fontSize: 12,
      lineHeight: 1.35,
      convertEol: true,
    })
    const fit = new FitAddon()
    term.loadAddon(fit)
    const safeFit = () => {
      try {
        const el = xtermHostRef.current
        if (el && el.clientWidth > 0 && el.clientHeight > 0) {
          fit.fit()
        }
      } catch {
        // xterm renderer dimensions not ready yet
      }
    }

    term.open(xtermHostRef.current)
    requestAnimationFrame(safeFit)
    term.writeln('\x1b[38;5;208m[EC2Rust]\x1b[0m Live SSE terminal ready. Click \x1b[1mRun Migration\x1b[0m to stream pipeline logs.')
    xtermRef.current = term
    fitRef.current = fit

    const onResize = () => requestAnimationFrame(safeFit)
    window.addEventListener('resize', onResize)
    return () => {
      window.removeEventListener('resize', onResize)
      sseRef.current?.close()
      term.dispose()
      xtermRef.current = null
    }
  }, [])

  const loadWorkspace = useCallback(async () => {
    if (!pid) return
    setError(null)
    try {
      const p = await api.getProject(pid)
      setProject(p)

      if (p.sources_count > 0) {
        try {
          const src = await api.getSourceContent(pid)
          setSourceCode(src.content)
          setSourceFileName(src.file_name)
        } catch {
          // ignore if missing
        }
      }

      if (p.svds_count > 0) {
        try {
          const regs = await api.getRegisters(pid)
          setRegisters(regs)
          const initial: Record<string, boolean> = {}
          regs.peripherals.slice(0, 2).forEach((pr) => {
            initial[pr.name] = true
          })
          setExpandedPeriphs(initial)
        } catch {
          // ignore if missing
        }
      }

      if (p.latest_job) {
        const detail = await api.getMigrationJob(p.latest_job.job_id)
        setJob(detail)
        setRustFormattedOverride(null)
      }
    } catch (err: any) {
      setError(err?.message || 'Unable to load workspace.')
    }
  }, [pid])

  useEffect(() => {
    loadWorkspace()
  }, [loadWorkspace])

  const openLogStream = useCallback(
    (jobId: number) => {
      sseRef.current?.close()
      const token = getStoredToken()
      const url = `/api/migration/${jobId}/logs?token=${encodeURIComponent(token || '')}`
      const es = new EventSource(url)
      sseRef.current = es

      es.addEventListener('log', (ev: MessageEvent) => {
        try {
          const data: SSELogEvent = JSON.parse(ev.data)
          const color =
            data.level === 'ERROR'
              ? '\x1b[31m'
              : data.level === 'WARN' || data.execution_mode === 'SIMULATED'
                ? '\x1b[33m'
                : data.execution_mode === 'REAL' || data.execution_mode === 'MEASURED'
                  ? '\x1b[32m'
                  : '\x1b[36m'
          appendTerminalLine(`[${data.stage}] ${data.message}`, color)
        } catch {
          appendTerminalLine(ev.data)
        }
      })

      es.addEventListener('complete', async () => {
        es.close()
        sseRef.current = null
        setMigrating(false)
        try {
          const fresh = await api.getMigrationJob(jobId)
          setJob(fresh)
          setRustFormattedOverride(null)
          const p = await api.getProject(pid)
          setProject(p)
        } catch (err: any) {
          setError(err?.message || 'Failed to reload job results.')
        }
      })

      es.onerror = () => {
        es.close()
        sseRef.current = null
        setMigrating(false)
      }
    },
    [appendTerminalLine, pid],
  )

  const handleRunMigration = async () => {
    if (!pid) return
    setError(null)
    setStatusMsg(null)
    setActiveTab('terminal')
    setMigrating(true)
    xtermRef.current?.clear()
    appendTerminalLine(`[EC2Rust] Starting 6-stage migration for project #${pid}...`, '\x1b[38;5;208m')
    try {
      const created = await api.startMigration(pid)
      openLogStream(created.job_id)
    } catch (err: any) {
      setMigrating(false)
      setError(err?.message || 'Could not start migration.')
      appendTerminalLine(`[ERROR] ${err?.message || 'Migration start failed'}`, '\x1b[31m')
    }
  }

  const handleVerify = async () => {
    if (!job) return
    setVerifying(true)
    setError(null)
    try {
      await api.verifyJob(job.job_id)
      const fresh = await api.getMigrationJob(job.job_id)
      setJob(fresh)
      setStatusMsg('Verification re-executed and persisted.')
      appendTerminalLine(`[VERIFY] Stage 6 re-run finished (${fresh.verification?.qemu_test_status}).`, '\x1b[32m')
    } catch (err: any) {
      setError(err?.message || 'Verification failed.')
    } finally {
      setVerifying(false)
    }
  }

  const handleQuickUpload = async (kind: 'source' | 'svd', file: File) => {
    setError(null)
    setStatusMsg(null)
    try {
      if (kind === 'source') {
        await api.uploadSource(pid, file)
        setStatusMsg(`Uploaded C driver: ${file.name}`)
      } else {
        const res = await api.uploadSvd(pid, file)
        setStatusMsg(
          `Validated SVD ${res.validation_summary.device_name}: ${res.validation_summary.total_peripherals} peripherals, ${res.validation_summary.total_registers} registers.`,
        )
      }
      await loadWorkspace()
    } catch (err: any) {
      setError(err?.message || `Failed to upload ${kind}.`)
    }
  }

  const outputRust = useMemo(() => {
    if (rustFormattedOverride !== null) return rustFormattedOverride
    if (job?.final_driver?.code) return job.final_driver.code
    if (job?.llm_session?.candidate_rust_code) return job.llm_session.candidate_rust_code
    return '// Run migration to synthesize SVD-grounded #![no_std] Rust driver.'
  }, [job, rustFormattedOverride])

  const handleCopyRust = async () => {
    await navigator.clipboard.writeText(outputRust)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  const handleFormatRust = () => {
    const cleaned = outputRust
      .split('\n')
      .map((line) => line.replace(/\s+$/, ''))
      .join('\n')
      .replace(/\n{3,}/g, '\n\n')
    setRustFormattedOverride(cleaned)
    setStatusMsg('Whitespace formatted locally.')
  }

  return (
    <AppShell>
      <div className="flex h-[calc(100vh-3.5rem)] flex-col overflow-hidden bg-[#0B1020]">
        {/* Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1E293B] bg-[#0F1629] px-3 py-2">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setTreeOpen((v) => !v)}
              title="Toggle Hardware Mapping Tree"
              className="rounded-md border border-[#1E293B] bg-[#131C31] p-1.5 text-slate-300 hover:text-white"
            >
              {treeOpen ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
            </button>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold text-white">
                  {project?.project_name || `Project #${pid}`}
                </span>
                {project && (
                  <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                    {project.target_architecture}
                  </span>
                )}
                <StatusBadge label={job?.status || project?.status || 'IDLE'} />
                {job && <StatusBadge label={job.execution_mode} />}
              </div>
              <div className="font-mono text-[10px] text-slate-500">
                {sourceFileName} · {registers?.device_name ? `SVD: ${registers.device_name}` : 'No SVD attached'}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="flex cursor-pointer items-center gap-1 rounded-md border border-[#1E293B] bg-[#131C31] px-2.5 py-1.5 text-xs text-slate-300 hover:border-cyan-500/40 hover:text-white">
              <FileCode2 className="h-3.5 w-3.5 text-cyan-400" />
              .c/.h
              <input
                type="file"
                accept=".c,.h"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) handleQuickUpload('source', f)
                }}
              />
            </label>
            <label className="flex cursor-pointer items-center gap-1 rounded-md border border-[#1E293B] bg-[#131C31] px-2.5 py-1.5 text-xs text-slate-300 hover:border-orange-500/40 hover:text-white">
              <Upload className="h-3.5 w-3.5 text-orange-400" />
              .svd
              <input
                type="file"
                accept=".svd,.xml"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) handleQuickUpload('svd', f)
                }}
              />
            </label>
            <button
              onClick={handleRunMigration}
              disabled={migrating}
              className="flex items-center gap-1.5 rounded-md bg-orange-500 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-orange-400 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              {migrating ? 'Migrating...' : 'Run Migration'}
            </button>
            <button
              onClick={handleVerify}
              disabled={!job?.final_driver || verifying}
              className="flex items-center gap-1.5 rounded-md border border-emerald-500/35 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-300 transition hover:bg-emerald-500/25 disabled:opacity-40"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {verifying ? 'Verifying...' : 'Verify Code'}
            </button>
            <button
              onClick={() => setShowAstModal(true)}
              disabled={!job?.c2rust_translation}
              className="flex items-center gap-1.5 rounded-md border border-[#1E293B] bg-[#131C31] px-3 py-1.5 text-xs font-medium text-slate-300 hover:text-white disabled:opacity-40"
            >
              <GitCompare className="h-3.5 w-3.5" />
              Compare AST
            </button>
            {job?.final_driver && (
              <Link
                to={`/reports/${job.job_id}`}
                className="flex items-center gap-1.5 rounded-md border border-cyan-500/35 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-300 hover:bg-cyan-500/25"
              >
                <BarChart3 className="h-3.5 w-3.5" />
                Report
              </Link>
            )}
          </div>
        </div>

        {(error || statusMsg) && (
          <div
            className={`border-b border-[#1E293B] px-4 py-1.5 font-mono text-[11px] ${
              error ? 'bg-rose-500/10 text-rose-200' : 'bg-emerald-500/10 text-emerald-200'
            }`}
          >
            {error || statusMsg}
          </div>
        )}

        {/* Compact Metrics Strip */}
        <div className="flex flex-wrap items-center gap-5 border-b border-[#1E293B] bg-[#0B1020] px-4 py-2 font-mono text-[11px]">
          <div className="flex items-center gap-2">
            <span className="text-slate-500">LOC:</span>
            <span className="text-white">{job?.final_driver?.lines_of_code ?? 'N/A'}</span>
            <StatusBadge label={job?.final_driver ? 'MEASURED' : 'N/A'} />
          </div>
          <div className="flex items-center gap-2">
            <span className="text-slate-500">Unsafe Blocks:</span>
            <span className="text-amber-300">{job?.final_driver?.remaining_unsafe_blocks ?? 'N/A'}</span>
            <StatusBadge label={job?.final_driver ? 'MEASURED' : 'N/A'} />
          </div>
          <div className="flex items-center gap-2">
            <span className="text-slate-500">Unsafe %:</span>
            <span className="text-white">
              {job?.final_driver ? `${job.final_driver.unsafe_percentage}%` : 'N/A'}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-slate-500">Mapped Regs:</span>
            <span className="text-cyan-300">{job?.svd_mapping?.mapped_registers_count ?? 'N/A'}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-slate-500">Cycle Overhead:</span>
            <span className="text-slate-300">
              {job?.verification?.timing_available && job.verification.cycle_overhead_percent !== null
                ? `${job.verification.cycle_overhead_percent}%`
                : 'N/A'}
            </span>
            <StatusBadge label={job?.verification?.timing_available ? 'MEASURED' : 'N/A'} />
          </div>
        </div>

        {/* Main Workspace Split */}
        <div className="flex min-h-0 flex-1 overflow-hidden">
          {/* Collapsible Hardware Mapping Tree */}
          {treeOpen && (
            <aside className="w-64 shrink-0 overflow-y-auto border-r border-[#1E293B] bg-[#0D1426] p-3">
              <div className="mb-2.5 flex items-center gap-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <Cpu className="h-3.5 w-3.5 text-cyan-400" />
                Hardware Map (SVD)
              </div>

              {!registers || registers.peripherals.length === 0 ? (
                <p className="font-mono text-[11px] text-slate-500">
                  Upload a CMSIS-SVD file to inspect peripherals, offsets, and register permissions.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {registers.peripherals.map((p) => {
                    const isOpen = !!expandedPeriphs[p.name]
                    return (
                      <div key={p.name} className="rounded-lg border border-[#1E293B] bg-[#0B1020]">
                        <button
                          onClick={() => setExpandedPeriphs((prev) => ({ ...prev, [p.name]: !prev[p.name] }))}
                          className="flex w-full items-center justify-between px-2.5 py-2 text-left hover:bg-[#131C31]"
                        >
                          <div className="flex items-center gap-1.5">
                            {isOpen ? (
                              <ChevronDown className="h-3.5 w-3.5 text-slate-500" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5 text-slate-500" />
                            )}
                            <span className="font-mono text-xs font-semibold text-cyan-300">{p.name}</span>
                          </div>
                          <span className="font-mono text-[10px] text-slate-500">{p.base_address_hex}</span>
                        </button>
                        {isOpen && (
                          <div className="space-y-1 border-t border-[#1E293B] px-2.5 py-2">
                            {p.registers.map((r) => (
                              <div key={r.name} className="rounded bg-[#10172A] px-2 py-1 font-mono text-[10px]">
                                <div className="flex items-center justify-between">
                                  <span className="font-semibold text-slate-200">{r.name}</span>
                                  <span className="text-orange-300">{r.offset_hex}</span>
                                </div>
                                <div className="mt-0.5 flex items-center justify-between text-[9px] text-slate-500">
                                  <span>{r.access}</span>
                                  <span>{r.fields.length} fields</span>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </aside>
          )}

          {/* Side-by-Side Monaco Editors */}
          <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-2">
            <div className="flex min-h-0 flex-col border-b border-[#1E293B] md:border-b-0 md:border-r">
              <div className="flex h-9 items-center justify-between border-b border-[#1E293B] bg-[#10172A] px-3">
                <span className="font-mono text-[11px] font-semibold text-cyan-300">
                  INPUT · {sourceFileName} (C)
                </span>
                <span className="font-mono text-[10px] text-slate-500">read-only</span>
              </div>
              <div className="min-h-0 flex-1">
                <Editor
                  height="100%"
                  defaultLanguage="c"
                  value={sourceCode}
                  theme="vs-dark"
                  options={{
                    readOnly: true,
                    minimap: { enabled: false },
                    fontSize: 12,
                    fontFamily: '"JetBrains Mono", monospace',
                    scrollBeyondLastLine: false,
                  }}
                />
              </div>
            </div>

            <div className="flex min-h-0 flex-col">
              <div className="flex h-9 items-center justify-between border-b border-[#1E293B] bg-[#10172A] px-3">
                <span className="font-mono text-[11px] font-semibold text-orange-300">
                  OUTPUT · {job?.final_driver?.file_name || 'driver_safe.rs'} (Rust)
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={handleCopyRust}
                    className="flex items-center gap-1 rounded border border-[#1E293B] bg-[#0B1020] px-2 py-0.5 font-mono text-[10px] text-slate-300 hover:text-white"
                  >
                    {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                    {copied ? 'Copied' : 'Copy'}
                  </button>
                  <button
                    onClick={handleFormatRust}
                    className="flex items-center gap-1 rounded border border-[#1E293B] bg-[#0B1020] px-2 py-0.5 font-mono text-[10px] text-slate-300 hover:text-white"
                  >
                    <Wand2 className="h-3 w-3" />
                    Format
                  </button>
                  <button
                    disabled={!job?.final_driver}
                    onClick={() => job && api.downloadRust(job.job_id, job.final_driver?.file_name)}
                    className="flex items-center gap-1 rounded border border-[#1E293B] bg-[#0B1020] px-2 py-0.5 font-mono text-[10px] text-slate-300 hover:text-white disabled:opacity-40"
                  >
                    <Download className="h-3 w-3" />
                    Download
                  </button>
                </div>
              </div>
              <div className="min-h-0 flex-1">
                <Editor
                  height="100%"
                  defaultLanguage="rust"
                  value={outputRust}
                  theme="vs-dark"
                  options={{
                    readOnly: true,
                    minimap: { enabled: false },
                    fontSize: 12,
                    fontFamily: '"JetBrains Mono", monospace',
                    scrollBeyondLastLine: false,
                  }}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Bottom Panel: xterm.js SSE Terminal, Compiler Diagnostics, Pipeline */}
        <div className="flex h-56 shrink-0 flex-col border-t border-[#1E293B] bg-[#080C18]">
          <div className="flex h-9 items-center gap-1 border-b border-[#1E293B] bg-[#0F1629] px-3">
            {[
              { id: 'terminal', label: 'Terminal (SSE)', icon: Terminal },
              { id: 'diagnostics', label: 'Compiler Diagnostics', icon: ShieldCheck },
              { id: 'pipeline', label: 'Pipeline Stages', icon: Cpu },
            ].map((t) => {
              const Icon = t.icon
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id as any)}
                  className={`flex items-center gap-1.5 rounded-t px-3 py-1.5 font-mono text-[11px] transition ${
                    activeTab === t.id
                      ? 'bg-[#080C18] text-orange-300'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                </button>
              )
            })}
          </div>

          <div className={`min-h-0 flex-1 overflow-hidden ${activeTab === 'terminal' ? 'block' : 'hidden'}`}>
            <div ref={xtermHostRef} className="h-full w-full" />
          </div>

          {activeTab === 'diagnostics' && (
            <div className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3 font-mono text-xs">
              {!job || job.repair_loops.length === 0 ? (
                <div className="text-slate-500">No compiler-in-the-loop diagnostics recorded yet.</div>
              ) : (
                job.repair_loops.map((loop) => (
                  <div key={loop.loop_id} className="rounded-lg border border-[#1E293B] bg-[#0D1426] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">Iteration {loop.iteration_number}</span>
                      <div className="flex items-center gap-2">
                        <StatusBadge label={loop.compilation_status} />
                        <span className="text-rose-300">Errors: {loop.rustc_errors_count}</span>
                        <span className="text-amber-300">Warnings: {loop.clippy_warnings_count}</span>
                      </div>
                    </div>
                    <pre className="mt-2 whitespace-pre-wrap text-[11px] text-slate-300">{loop.diagnostics_log}</pre>
                    <div className="mt-2 border-t border-[#1E293B] pt-2 text-[11px] text-cyan-300">
                      Patch: {loop.repair_patch_code}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === 'pipeline' && (
            <div className="grid min-h-0 flex-1 grid-cols-2 gap-2.5 overflow-y-auto p-3 sm:grid-cols-3 lg:grid-cols-6">
              {PIPELINE_STAGES.map((st) => {
                const mode = job?.stage_modes?.[st.key]
                return (
                  <div
                    key={st.key}
                    className="flex flex-col justify-between rounded-lg border border-[#1E293B] bg-[#0D1426] p-3"
                  >
                    <div className="font-mono text-xs font-semibold text-slate-200">{st.label}</div>
                    <div className="mt-3">
                      <StatusBadge label={mode || (job?.status === 'RUNNING' ? 'RUNNING' : 'N/A')} />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {/* Compare AST / C2Rust IR Modal */}
      {showAstModal && job?.c2rust_translation && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="flex h-[80vh] w-full max-w-5xl flex-col rounded-xl border border-[#1E293B] bg-[#10172A] shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#1E293B] px-5 py-3">
              <div className="flex items-center gap-2">
                <GitCompare className="h-4 w-4 text-orange-400" />
                <span className="text-sm font-semibold text-white">
                  C2Rust Intermediate Representation (Unsafe IR) vs. Final Driver
                </span>
                <StatusBadge label={job.c2rust_translation.conversion_status} />
              </div>
              <button
                onClick={() => setShowAstModal(false)}
                className="rounded border border-[#1E293B] px-2.5 py-1 text-xs text-slate-300 hover:text-white"
              >
                Close
              </button>
            </div>
            <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-2">
              <div className="flex min-h-0 flex-col border-b border-[#1E293B] lg:border-b-0 lg:border-r">
                <div className="bg-[#0B1020] px-3 py-1.5 font-mono text-[10px] text-amber-300">
                  Stage 1 · C2Rust Raw Unsafe IR (Intermediate Only)
                </div>
                <div className="min-h-0 flex-1">
                  <Editor
                    height="100%"
                    defaultLanguage="rust"
                    value={job.c2rust_translation.generated_unsafe_rust_code}
                    theme="vs-dark"
                    options={{ readOnly: true, minimap: { enabled: false }, fontSize: 11 }}
                  />
                </div>
              </div>
              <div className="flex min-h-0 flex-col">
                <div className="bg-[#0B1020] px-3 py-1.5 font-mono text-[10px] text-emerald-300">
                  Stage 5 · Final SVD-Grounded Rust Driver
                </div>
                <div className="min-h-0 flex-1">
                  <Editor
                    height="100%"
                    defaultLanguage="rust"
                    value={outputRust}
                    theme="vs-dark"
                    options={{ readOnly: true, minimap: { enabled: false }, fontSize: 11 }}
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  )
}
