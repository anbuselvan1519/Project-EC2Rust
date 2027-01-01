import React from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Cpu, LayoutDashboard, LogOut, ShieldCheck } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()

  const handleLogout = () => {
    logout()
    navigate('/auth/login')
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#0B1020] text-[#E2E8F0]">
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#1E293B] bg-[#0E1528]/95 px-5 backdrop-blur">
        <div className="flex items-center gap-6">
          <Link to="/dashboard" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-orange-500/40 bg-orange-500/15 text-orange-400">
              <Cpu className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-1.5 text-sm font-bold tracking-tight text-white">
                EC2<span className="text-orange-400">Rust</span>
              </div>
              <div className="font-mono text-[10px] leading-none text-slate-400">SVD-Guided Migration IDE</div>
            </div>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            <Link
              to="/dashboard"
              className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                location.pathname === '/dashboard'
                  ? 'bg-[#1A2642] text-white'
                  : 'text-slate-400 hover:bg-[#131C31] hover:text-slate-200'
              }`}
            >
              <LayoutDashboard className="h-3.5 w-3.5" />
              Dashboard
            </Link>
          </nav>
        </div>

        <div className="flex items-center gap-4">
          <div className="hidden items-center gap-1.5 rounded border border-cyan-500/25 bg-cyan-500/10 px-2 py-1 font-mono text-[10px] text-cyan-300 sm:flex">
            <ShieldCheck className="h-3 w-3" />
            no_std PAC Verified Workflow
          </div>
          {user && (
            <div className="flex items-center gap-3">
              <div className="text-right">
                <div className="text-xs font-medium text-slate-200">{user.username}</div>
                <div className="font-mono text-[10px] text-slate-500">{user.institution || user.email}</div>
              </div>
              <button
                onClick={handleLogout}
                title="Sign out"
                className="flex h-8 w-8 items-center justify-center rounded-md border border-[#1E293B] bg-[#131C31] text-slate-400 transition hover:border-rose-500/40 hover:text-rose-300"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>
      </header>
      <main className="flex-1">{children}</main>
    </div>
  )
}
