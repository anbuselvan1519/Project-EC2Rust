import type {
  EvaluationReport,
  MigrationJobDetail,
  MigrationJobSummary,
  Project,
  ProjectDetail,
  SVDRegistersResponse,
  SystemToolsResponse,
  TargetArchitecture,
  TokenResponse,
  User,
  UserJobRow,
  VerificationReport,
} from '../types'

const TOKEN_KEY = 'ec2rust_token'

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token: string, remember = true): void {
  localStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(TOKEN_KEY)
  if (remember) {
    localStorage.setItem(TOKEN_KEY, token)
  } else {
    sessionStorage.setItem(TOKEN_KEY, token)
  }
}

export function clearStoredToken(): void {
  localStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(TOKEN_KEY)
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken()
  const headers = new Headers(options.headers || {})
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const res = await fetch(path, { ...options, headers })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (typeof data?.detail === 'string') {
        detail = data.detail
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail.map((d: any) => d?.msg || JSON.stringify(d)).join(', ')
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail)
  }

  if (res.status === 204) {
    return undefined as T
  }
  return res.json() as Promise<T>
}

export const api = {
  // System
  getTools: () => request<SystemToolsResponse>('/api/system/tools'),

  // Auth
  register: (body: { username: string; email: string; password: string; institution?: string }) =>
    request<TokenResponse>('/api/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) =>
    request<TokenResponse>('/api/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  me: () => request<User>('/api/auth/me'),
  githubInfo: () => request<{ configured: boolean; message?: string }>('/api/auth/github'),
  institutionalInfo: () => request<{ configured: boolean; status: string; message: string; supported_protocols: string[] }>('/api/auth/institutional'),

  // Projects
  listProjects: () => request<Project[]>('/api/projects'),
  createProject: (body: { project_name: string; target_architecture: TargetArchitecture }) =>
    request<Project>('/api/projects', { method: 'POST', body: JSON.stringify(body) }),
  getProject: (projectId: number) => request<ProjectDetail>(`/api/projects/${projectId}`),
  deleteProject: (projectId: number) => request<void>(`/api/projects/${projectId}`, { method: 'DELETE' }),
  getSourceContent: (projectId: number) =>
    request<{ source_id: number; file_name: string; unsafe_pointer_count: number; content: string }>(
      `/api/projects/${projectId}/source/content`,
    ),
  getRegisters: (projectId: number) => request<SVDRegistersResponse>(`/api/projects/${projectId}/registers`),

  // Uploads
  uploadSource: (projectId: number, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return request<any>(`/api/projects/${projectId}/source`, { method: 'POST', body: fd })
  },
  uploadSvd: (projectId: number, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return request<{
      svd: any
      validation_summary: {
        valid: boolean
        device_name: string
        vendor: string
        cpu: string
        total_peripherals: number
        total_registers: number
        peripherals: Array<{ name: string; category: string; base_address_hex: string; registers_count: number }>
      }
    }>(`/api/projects/${projectId}/svd`, { method: 'POST', body: fd })
  },

  // Migration & Jobs
  listJobs: () => request<UserJobRow[]>('/api/jobs'),
  startMigration: (projectId: number) =>
    request<MigrationJobSummary>(`/api/projects/${projectId}/migrate`, { method: 'POST' }),
  getMigrationJob: (jobId: number) => request<MigrationJobDetail>(`/api/migration/${jobId}`),
  downloadRust: async (jobId: number, fallbackName = 'driver_safe.rs') => {
    const token = getStoredToken()
    const res = await fetch(`/api/migration/${jobId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) throw new Error('Download failed.')
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = fallbackName
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  },

  // Verification & Reports
  verifyJob: (jobId: number) => request<VerificationReport>(`/api/migration/${jobId}/verify`, { method: 'POST' }),
  getReport: (jobId: number) => request<EvaluationReport>(`/api/reports/${jobId}`),
}
