import React, { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Cpu,
  Eye,
  EyeOff,
  Github,
  Layers,
  Lock,
  Mail,
  Play,
  Shield,
  Terminal,
  User as UserIcon,
  Wrench,
} from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../hooks/useAuth'

const PIPELINE_STEPS = [
  { num: '01', title: 'C2Rust Transpilation', desc: 'Syntactic unsafe Rust IR extraction', icon: Layers },
  { num: '02', title: 'CMSIS-SVD Mapping', desc: 'Raw hex → peripheral & register semantics', icon: Cpu },
  { num: '03', title: 'AST Slice + LLM Refactor', desc: 'Hardware-constrained safe Rust synthesis', icon: Shield },
  { num: '04', title: 'Compiler-in-the-Loop Repair', desc: 'rustc / clippy / cargo-geiger convergence', icon: Wrench },
  { num: '05', title: 'QEMU Bare-Metal Verification', desc: 'Register diff, safety audit & emulation', icon: Terminal },
]

export const AuthPage: React.FC = () => {
  const location = useLocation()
  const navigate = useNavigate()
  const { user, login, register, acceptToken } = useAuth()

  const initialTab = location.pathname.includes('register') ? 'register' : 'login'
  const [tab, setTab] = useState<'login' | 'register'>(initialTab)
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [institution, setInstitution] = useState('')
  const [remember, setRemember] = useState(true)
  const [showPass, setShowPass] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    setTab(location.pathname.includes('register') ? 'register' : 'login')
  }, [location.pathname])

  useEffect(() => {
    const params = new URLSearchParams(location.search)
    const token = params.get('token')
    if (token) {
      acceptToken(token)
        .then(() => navigate('/dashboard'))
        .catch(() => setError('GitHub authentication token was invalid.'))
    }
  }, [location.search, acceptToken, navigate])

  useEffect(() => {
    if (user) {
      navigate('/dashboard', { replace: true })
    }
  }, [user, navigate])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    setSubmitting(true)
    try {
      if (tab === 'login') {
        await login(email, password, remember)
      } else {
        await register(username, email, password, institution || undefined)
      }
      navigate('/dashboard')
    } catch (err: any) {
      setError(err?.message || 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleGithub = async () => {
    setError(null)
    setNotice(null)
    try {
      const res = await api.githubInfo()
      if (!res.configured) {
        setNotice(res.message || 'GitHub OAuth is not configured in this local environment.')
      } else {
        window.location.href = '/api/auth/github'
      }
    } catch (err: any) {
      setError(err?.message || 'Unable to query GitHub OAuth status.')
    }
  }

  const handleInstitutional = async () => {
    setError(null)
    setNotice(null)
    try {
      const res = await api.institutionalInfo()
      setNotice(`${res.message} Supported protocols: ${res.supported_protocols.join(', ')}.`)
    } catch (err: any) {
      setError(err?.message || 'Unable to query institutional SSO status.')
    }
  }

  return (
    <div className="grid min-h-screen grid-cols-1 bg-[#0B1020] md:grid-cols-12">
      {/* Left Navy Branding Panel */}
      <aside className="relative flex flex-col justify-between overflow-hidden border-b border-[#1E293B] bg-[#0D1426] p-8 md:col-span-6 md:border-b-0 md:border-r lg:p-12">
        <div
          className="pointer-events-none absolute inset-0 opacity-20"
          style={{
            backgroundImage:
              'radial-gradient(circle at 20% 20%, rgba(249,115,22,0.22), transparent 45%), radial-gradient(circle at 80% 80%, rgba(34,211,238,0.16), transparent 45%)',
          }}
        />
        <div className="relative z-10">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-orange-500/40 bg-orange-500/15 text-orange-400">
              <Cpu className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white">
                EC2<span className="text-orange-400">Rust</span>
              </h1>
              <p className="font-mono text-[11px] text-cyan-300">
                Hardware-Aware Embedded C → Rust Migration Platform
              </p>
            </div>
          </div>

          <h2 className="mt-8 max-w-lg text-3xl font-semibold leading-tight tracking-tight text-white">
            Migrate bare-metal C drivers to safer, SVD-grounded Rust.
          </h2>
          <p className="mt-3 max-w-lg text-sm leading-relaxed text-slate-400">
            Unlike raw syntactic transpilers, EC2Rust combines C2Rust IR with CMSIS-SVD register semantics,
            constrained LLM refactoring, compiler-in-the-loop repair, and QEMU verification.
          </p>

          <div className="mt-8 space-y-2.5">
            {PIPELINE_STEPS.map((step) => {
              const Icon = step.icon
              return (
                <div
                  key={step.num}
                  className="flex items-center gap-3.5 rounded-lg border border-[#1E293B] bg-[#10182E]/85 px-4 py-3 backdrop-blur"
                >
                  <span className="font-mono text-xs font-bold text-orange-400">{step.num}</span>
                  <div className="flex h-7 w-7 items-center justify-center rounded-md border border-cyan-500/20 bg-cyan-500/10 text-cyan-300">
                    <Icon className="h-3.5 w-3.5" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-100">{step.title}</div>
                    <div className="truncate font-mono text-[11px] text-slate-400">{step.desc}</div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        <div className="relative z-10 mt-8">
          <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#1E293B] bg-[#0B1020]/80 px-3.5 py-2.5 font-mono text-[11px] text-slate-300">
            <Play className="h-3 w-3 text-orange-400" />
            <span>C</span>
            <ArrowRight className="h-3 w-3 text-slate-600" />
            <span className="text-orange-300">Rust</span>
            <ArrowRight className="h-3 w-3 text-slate-600" />
            <span className="text-cyan-300">SVD</span>
            <ArrowRight className="h-3 w-3 text-slate-600" />
            <span>LLM</span>
            <ArrowRight className="h-3 w-3 text-slate-600" />
            <span className="text-emerald-300">rustc</span>
            <ArrowRight className="h-3 w-3 text-slate-600" />
            <span className="text-sky-300">QEMU</span>
          </div>
          <p className="mt-3 font-mono text-[10px] text-slate-500">
            Honest execution reporting: unmeasured metrics display N/A; missing local binaries run as [SIMULATED].
          </p>
        </div>
      </aside>

      {/* Right Auth Form Panel */}
      <section className="flex items-center justify-center p-6 sm:p-10 md:col-span-6">
        <div className="w-full max-w-md rounded-xl border border-[#1E293B] bg-[#10172A] p-7 shadow-2xl">
          <div className="grid grid-cols-2 gap-1 rounded-lg border border-[#1E293B] bg-[#0B1020] p-1">
            <button
              type="button"
              onClick={() => {
                setTab('login')
                setError(null)
                navigate('/auth/login', { replace: true })
              }}
              className={`rounded-md py-2 text-xs font-semibold transition ${
                tab === 'login' ? 'bg-orange-500 text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Log In
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('register')
                setError(null)
                navigate('/auth/register', { replace: true })
              }}
              className={`rounded-md py-2 text-xs font-semibold transition ${
                tab === 'register' ? 'bg-orange-500 text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Register
            </button>
          </div>

          <h3 className="mt-6 text-lg font-semibold text-white">
            {tab === 'login' ? 'Sign in to EC2Rust' : 'Create researcher account'}
          </h3>
          <p className="mt-1 text-xs text-slate-400">
            {tab === 'login'
              ? 'Access your embedded migration projects, SVD maps, and verification reports.'
              : 'Start migrating bare-metal STM32 / ARM Cortex-M and RISC-V C drivers.'}
          </p>

          {error && (
            <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
          )}

          {notice && (
            <div className="mt-4 rounded-lg border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-amber-200">
              {notice}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {tab === 'register' && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Username</label>
                <div className="relative">
                  <UserIcon className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                  <input
                    required
                    minLength={2}
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Dr. A. Sathish"
                    className="w-full rounded-lg border border-[#1E293B] bg-[#0B1020] py-2 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-orange-500/60 focus:outline-none"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Email Address</label>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="engineer@embedded-lab.org"
                  className="w-full rounded-lg border border-[#1E293B] bg-[#0B1020] py-2 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-orange-500/60 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  required
                  minLength={6}
                  type={showPass ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-[#1E293B] bg-[#0B1020] py-2 pl-9 pr-10 text-sm text-white placeholder-slate-500 focus:border-orange-500/60 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPass((v) => !v)}
                  className="absolute right-3 top-2.5 text-slate-500 hover:text-slate-300"
                  aria-label="Toggle password visibility"
                >
                  {showPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {tab === 'register' && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Institution <span className="text-slate-500">(optional)</span>
                </label>
                <div className="relative">
                  <Building2 className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                  <input
                    type="text"
                    value={institution}
                    onChange={(e) => setInstitution(e.target.value)}
                    placeholder="Saveetha Engineering College"
                    className="w-full rounded-lg border border-[#1E293B] bg-[#0B1020] py-2 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-orange-500/60 focus:outline-none"
                  />
                </div>
              </div>
            )}

            {tab === 'login' && (
              <div className="flex items-center justify-between text-xs">
                <label className="flex cursor-pointer items-center gap-2 text-slate-400">
                  <input
                    type="checkbox"
                    checked={remember}
                    onChange={(e) => setRemember(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-[#1E293B] bg-[#0B1020] accent-orange-500"
                  />
                  Remember me
                </label>
                <button
                  type="button"
                  onClick={() =>
                    setNotice('Password reset is handled locally by creating a new account or contacting your lab admin.')
                  }
                  className="text-cyan-400 hover:text-cyan-300"
                >
                  Forgot password?
                </button>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-orange-500 py-2.5 text-sm font-semibold text-white transition hover:bg-orange-400 disabled:opacity-60"
            >
              {submitting ? 'Authenticating...' : tab === 'login' ? 'Sign In' : 'Create Account'}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="my-5 flex items-center gap-3 text-[10px] uppercase tracking-wider text-slate-500">
            <div className="h-px flex-1 bg-[#1E293B]" />
            Or continue with
            <div className="h-px flex-1 bg-[#1E293B]" />
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={handleGithub}
              className="flex items-center justify-center gap-2 rounded-lg border border-[#1E293B] bg-[#0B1020] px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-600 hover:text-white"
            >
              <Github className="h-3.5 w-3.5" />
              GitHub OAuth
            </button>
            <button
              type="button"
              onClick={handleInstitutional}
              className="flex items-center justify-center gap-2 rounded-lg border border-[#1E293B] bg-[#0B1020] px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-600 hover:text-white"
            >
              <Building2 className="h-3.5 w-3.5" />
              Institutional
            </button>
          </div>
        </div>
      </section>
    </div>
  )
}
