import React, { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Cpu,
  FileCode2,
  FolderPlus,
  Play,
  RefreshCw,
  Trash2,
  Upload,
  Wrench,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import { StatusBadge } from '../components/StatusBadge'
import { AppShell } from '../layouts/AppShell'
import type { Project, SystemToolsResponse, TargetArchitecture, UserJobRow } from '../types'

interface CreateProjectModalProps {
  open: boolean
  onClose: () => void
  onCreated: (projectId: number) => void
}

const CreateProjectModal: React.FC<CreateProjectModalProps> = ({ open, onClose, onCreated }) => {
  const [name, setName] = useState('')
  const [arch, setArch] = useState<TargetArchitecture>('ARM_CORTEX_M')
  const [sourceFile, setSourceFile] = useState<File | null>(null)
  const [svdFile, setSvdFile] = useState<File | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [svdSummary, setSvdSummary] = useState<{
    device_name: string
    vendor: string
    cpu: string
    total_peripherals: number
    total_registers: number
    peripherals: Array<{ name: string; category: string; base_address_hex: string; registers_count: number }>
  } | null>(null)
  const [createdProjectId, setCreatedProjectId] = useState<number | null>(null)

  if (!open) return null

  const resetAndClose = () => {
    setName('')
    setArch('ARM_CORTEX_M')
    setSourceFile(null)
    setSvdFile(null)
    setError(null)
    setSvdSummary(null)
    setCreatedProjectId(null)
    onClose()
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      let pid = createdProjectId
      if (!pid) {
        const proj = await api.createProject({ project_name: name.trim(), target_architecture: arch })
        pid = proj.project_id
        setCreatedProjectId(pid)
      }
      if (sourceFile) {
        await api.uploadSource(pid, sourceFile)
      }
      if (svdFile) {
        const svdRes = await api.uploadSvd(pid, svdFile)
        setSvdSummary(svdRes.validation_summary)
        setSubmitting(false)
        return
      }
      onCreated(pid)
      resetAndClose()
    } catch (err: any) {
      setError(err?.message || 'Failed to create project.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-xl border border-[#1E293B] bg-[#10172A] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#1E293B] px-5 py-4">
          <div className="flex items-center gap-2">
            <FolderPlus className="h-4 w-4 text-orange-400" />
            <h2 className="text-sm font-semibold text-white">Create Migration Project</h2>
          </div>
          <button onClick={resetAndClose} className="text-slate-500 hover:text-slate-200">
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              {error}
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Project Name</label>
            <input
              required
              minLength={2}
              value={name}
              disabled={Boolean(createdProjectId)}
              onChange={(e) => setName(e.target.value)}
              placeholder="STM32F401 USART1 Driver"
              className="w-full rounded-lg border border-[#1E293B] bg-[#0B1020] px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-orange-500/60 focus:outline-none disabled:opacity-60"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Target Architecture</label>
            <div className="grid grid-cols-2 gap-2">
              {(['ARM_CORTEX_M', 'RISCV'] as TargetArchitecture[]).map((option) => (
                <button
                  key={option}
                  type="button"
                  disabled={Boolean(createdProjectId)}
                  onClick={() => setArch(option)}
                  className={`flex items-center justify-center gap-2 rounded-lg border px-3 py-2.5 font-mono text-xs transition ${
                    arch === option
                      ? 'border-orange-500/60 bg-orange-500/15 text-orange-300'
                      : 'border-[#1E293B] bg-[#0B1020] text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Cpu className="h-3.5 w-3.5" />
                  {option === 'ARM_CORTEX_M' ? 'ARM Cortex-M' : 'RISC-V'}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-[#2A3B5B] bg-[#0B1020] p-4 text-center transition hover:border-cyan-500/50">
              <FileCode2 className="mb-1.5 h-5 w-5 text-cyan-400" />
              <span className="text-xs font-medium text-slate-200">
                {sourceFile ? sourceFile.name : 'Upload C Driver (.c / .h)'}
              </span>
              <span className="mt-0.5 font-mono text-[10px] text-slate-500">
                {sourceFile ? `${(sourceFile.size / 1024).toFixed(1)} KB` : 'Max 2 MiB'}
              </span>
              <input
                type="file"
                accept=".c,.h"
                className="hidden"
                onChange={(e) => setSourceFile(e.target.files?.[0] || null)}
              />
            </label>

            <label className="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-[#2A3B5B] bg-[#0B1020] p-4 text-center transition hover:border-orange-500/50">
              <Upload className="mb-1.5 h-5 w-5 text-orange-400" />
              <span className="text-xs font-medium text-slate-200">
                {svdFile ? svdFile.name : 'Upload CMSIS-SVD (.svd)'}
              </span>
              <span className="mt-0.5 font-mono text-[10px] text-slate-500">
                {svdFile ? `${(svdFile.size / 1024).toFixed(1)} KB` : 'Max 10 MiB XML'}
              </span>
              <input
                type="file"
                accept=".svd,.xml"
                className="hidden"
                onChange={(e) => {
                  setSvdSummary(null)
                  setSvdFile(e.target.files?.[0] || null)
                }}
              />
            </label>
          </div>

          {svdSummary && (
            <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3.5 text-xs">
              <div className="flex items-center gap-2 font-semibold text-emerald-300">
                <CheckCircle2 className="h-4 w-4" />
                SVD Validated: {svdSummary.device_name} ({svdSummary.vendor})
              </div>
              <div className="mt-1 font-mono text-[11px] text-emerald-100/90">
                CPU: {svdSummary.cpu} | Peripherals: {svdSummary.total_peripherals} | Registers: {svdSummary.total_registers}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {svdSummary.peripherals.map((p) => (
                  <span
                    key={p.name}
                    className="rounded border border-emerald-500/30 bg-[#0B1020]/70 px-2 py-0.5 font-mono text-[10px] text-emerald-200"
                  >
                    {p.name} ({p.category}) @ {p.base_address_hex} · {p.registers_count} regs
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 border-t border-[#1E293B] pt-4">
            <button
              type="button"
              onClick={resetAndClose}
              className="rounded-lg border border-[#1E293B] px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-[#1A2642]"
            >
              Cancel
            </button>
            {svdSummary && createdProjectId ? (
              <button
                type="button"
                onClick={() => {
                  const pid = createdProjectId
                  resetAndClose()
                  onCreated(pid)
                }}
                className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                Open Workspace
              </button>
            ) : (
              <button
                type="submit"
                disabled={submitting}
                className="flex items-center gap-1.5 rounded-lg bg-orange-500 px-4 py-2 text-xs font-semibold text-white hover:bg-orange-400 disabled:opacity-60"
              >
                {submitting ? 'Creating & Validating...' : 'Create Project'}
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  )
}

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate()
  const [projects, setProjects] = useState<Project[]>([])
  const [jobs, setJobs] = useState<UserJobRow[]>([])
  const [toolsData, setToolsData] = useState<SystemToolsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [modalOpen, setModalOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    setError(null)
    try {
      const [p, j, t] = await Promise.all([api.listProjects(), api.listJobs(), api.getTools()])
      setProjects(p)
      setJobs(j)
      setToolsData(t)
    } catch (err: any) {
      setError(err?.message || 'Failed to load dashboard data.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const handleDelete = async (projectId: number) => {
    try {
      await api.deleteProject(projectId)
      setProjects((prev) => prev.filter((p) => p.project_id !== projectId))
      setJobs((prev) => prev.filter((j) => j.project_id !== projectId))
    } catch (err: any) {
      setError(err?.message || 'Unable to delete project.')
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-7xl space-y-6 p-5 lg:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white">Migration Dashboard</h1>
            <p className="mt-1 text-xs text-slate-400">
              Manage bare-metal C → Rust driver projects, inspect local toolchain health, and launch migrations.
            </p>
          </div>
          <div className="flex items-center gap-2.5">
            <button
              onClick={refresh}
              className="flex items-center gap-1.5 rounded-lg border border-[#1E293B] bg-[#10172A] px-3 py-2 text-xs font-medium text-slate-300 transition hover:bg-[#1A2642]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
            <button
              onClick={() => setModalOpen(true)}
              className="flex items-center gap-1.5 rounded-lg bg-orange-500 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-orange-400"
            >
              <FolderPlus className="h-3.5 w-3.5" />
              New Migration Project
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          {/* Main Left Column */}
          <div className="space-y-6 xl:col-span-8">
            {/* Projects Grid */}
            <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">Embedded Driver Projects</h2>
                <span className="font-mono text-[11px] text-slate-400">{projects.length} total</span>
              </div>

              {loading ? (
                <div className="py-10 text-center font-mono text-xs text-slate-500">Loading projects...</div>
              ) : projects.length === 0 ? (
                <div className="rounded-lg border border-dashed border-[#24324D] bg-[#0B1020] p-10 text-center">
                  <Cpu className="mx-auto mb-2.5 h-8 w-8 text-slate-600" />
                  <p className="text-sm font-medium text-slate-300">No migration projects yet</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Create a project and upload your bare-metal C driver (e.g. samples/uart_driver.c) and CMSIS-SVD file.
                  </p>
                  <button
                    onClick={() => setModalOpen(true)}
                    className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-orange-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-orange-400"
                  >
                    <FolderPlus className="h-3.5 w-3.5" />
                    Create First Project
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {projects.map((p) => (
                    <div
                      key={p.project_id}
                      className="flex flex-col justify-between rounded-lg border border-[#1E293B] bg-[#0D1426] p-4 transition hover:border-orange-500/40"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <h3 className="text-sm font-semibold text-white">{p.project_name}</h3>
                            <span className="mt-1 inline-block rounded border border-cyan-500/25 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                              {p.target_architecture}
                            </span>
                          </div>
                          <StatusBadge label={p.status} />
                        </div>
                        <div className="mt-3 flex items-center gap-4 font-mono text-[11px] text-slate-400">
                          <span>Sources: {p.sources_count}</span>
                          <span>SVD: {p.svds_count}</span>
                          <span>Job: {p.latest_job ? `#${p.latest_job.job_id}` : '—'}</span>
                        </div>
                      </div>

                      <div className="mt-4 flex items-center justify-between border-t border-[#1E293B] pt-3">
                        <div className="flex items-center gap-2">
                          <Link
                            to={`/workspace/${p.project_id}`}
                            className="inline-flex items-center gap-1 rounded-md bg-orange-500/15 px-2.5 py-1 text-xs font-medium text-orange-300 transition hover:bg-orange-500/25"
                          >
                            <Play className="h-3 w-3" />
                            Workspace
                          </Link>
                          {p.latest_job && p.latest_job.status === 'COMPLETED' && (
                            <Link
                              to={`/reports/${p.latest_job.job_id}`}
                              className="inline-flex items-center gap-1 rounded-md border border-[#1E293B] bg-[#131C31] px-2.5 py-1 text-xs font-medium text-slate-300 hover:text-white"
                            >
                              <BarChart3 className="h-3 w-3" />
                              Report
                            </Link>
                          )}
                        </div>
                        <button
                          onClick={() => handleDelete(p.project_id)}
                          title="Delete project"
                          className="rounded p-1 text-slate-500 transition hover:bg-rose-500/10 hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Migration Jobs Table */}
            <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Activity className="h-4 w-4 text-cyan-400" />
                  <h2 className="text-sm font-semibold text-white">Migration Jobs</h2>
                </div>
                <span className="font-mono text-[11px] text-slate-400">{jobs.length} runs</span>
              </div>

              {jobs.length === 0 ? (
                <p className="py-6 text-center font-mono text-xs text-slate-500">
                  No migration jobs executed yet.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#1E293B] font-mono text-[10px] uppercase text-slate-500">
                        <th className="pb-2.5 pr-3">Job</th>
                        <th className="pb-2.5 pr-3">Project</th>
                        <th className="pb-2.5 pr-3">Target</th>
                        <th className="pb-2.5 pr-3">Status</th>
                        <th className="pb-2.5 pr-3">Mode</th>
                        <th className="pb-2.5 pr-3">Unsafe</th>
                        <th className="pb-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1E293B]/70 font-mono">
                      {jobs.map((j) => (
                        <tr key={j.job_id} className="hover:bg-[#131C31]/70">
                          <td className="py-2.5 pr-3 text-slate-300">#{j.job_id}</td>
                          <td className="py-2.5 pr-3 font-sans font-medium text-white">{j.project_name}</td>
                          <td className="py-2.5 pr-3 text-cyan-300">{j.target_architecture}</td>
                          <td className="py-2.5 pr-3">
                            <StatusBadge label={j.status} />
                          </td>
                          <td className="py-2.5 pr-3">
                            <StatusBadge label={j.execution_mode} />
                          </td>
                          <td className="py-2.5 pr-3 text-slate-300">
                            {j.remaining_unsafe_blocks !== null ? j.remaining_unsafe_blocks : 'N/A'}
                          </td>
                          <td className="py-2.5 text-right">
                            {j.status === 'COMPLETED' ? (
                              <Link
                                to={`/reports/${j.job_id}`}
                                className="text-orange-400 hover:underline"
                              >
                                Report →
                              </Link>
                            ) : (
                              <Link
                                to={`/workspace/${j.project_id}`}
                                className="text-slate-400 hover:text-white"
                              >
                                View
                              </Link>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>

          {/* Right Sidebar: Toolchain Health & Activity */}
          <div className="space-y-6 xl:col-span-4">
            <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Wrench className="h-4 w-4 text-orange-400" />
                  <h2 className="text-sm font-semibold text-white">Toolchain Health</h2>
                </div>
                {toolsData && <StatusBadge label={toolsData.summary.default_execution_mode} />}
              </div>

              {toolsData && (
                <div className="mb-3 rounded-lg border border-[#1E293B] bg-[#0B1020] px-3 py-2 font-mono text-[10px] text-slate-400">
                  <div>
                    Detected binaries:{' '}
                    <span className="text-slate-200">
                      {toolsData.summary.available_count}/{toolsData.summary.total_count}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate">
                    LLM: <span className="text-cyan-300">{toolsData.summary.llm_provider}</span> ·{' '}
                    {toolsData.summary.llm_model}
                  </div>
                </div>
              )}

              <div className="space-y-2">
                {toolsData ? (
                  Object.values(toolsData.tools).map((t) => (
                    <div
                      key={t.tool}
                      className="flex items-center justify-between rounded-lg border border-[#1E293B] bg-[#0D1426] px-3 py-2"
                    >
                      <div className="min-w-0 pr-2">
                        <div className="font-mono text-xs font-medium text-slate-200">{t.tool}</div>
                        <div className="truncate font-mono text-[10px] text-slate-500">
                          {t.available ? t.version : 'Missing — runs [SIMULATED]'}
                        </div>
                      </div>
                      <StatusBadge label={t.available ? 'REAL' : 'NOT AVAILABLE'} />
                    </div>
                  ))
                ) : (
                  <p className="py-4 text-center font-mono text-xs text-slate-500">Probing toolchain...</p>
                )}
              </div>
            </section>

            <section className="rounded-xl border border-[#1E293B] bg-[#10172A] p-5">
              <h2 className="mb-3 text-sm font-semibold text-white">Recent Activity</h2>
              {jobs.length === 0 ? (
                <p className="font-mono text-xs text-slate-500">No recent migrations recorded.</p>
              ) : (
                <ul className="space-y-2.5 text-xs">
                  {jobs.slice(0, 5).map((j) => (
                    <li
                      key={j.job_id}
                      className="flex items-start justify-between gap-2 rounded-lg border border-[#1E293B] bg-[#0D1426] p-2.5"
                    >
                      <div>
                        <div className="font-medium text-slate-200">{j.project_name}</div>
                        <div className="font-mono text-[10px] text-slate-500">
                          Job #{j.job_id} · {j.execution_mode}
                        </div>
                      </div>
                      <StatusBadge label={j.status} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      </div>

      <CreateProjectModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onCreated={(pid) => navigate(`/workspace/${pid}`)}
      />
    </AppShell>
  )
}
