import React from 'react'

export type BadgeVariant =
  | 'REAL'
  | 'MEASURED'
  | 'SIMULATED'
  | 'SUCCESS'
  | 'WARNING'
  | 'ERROR'
  | 'RUNNING'
  | 'NOT AVAILABLE'
  | 'N/A'

interface StatusBadgeProps {
  label: string
  variant?: BadgeVariant
  className?: string
}

function inferVariant(label: string): BadgeVariant {
  const up = label.toUpperCase()
  if (up.includes('SIMULATED') || up.includes('MOCK')) return 'SIMULATED'
  if (up === 'REAL' || up === 'READY') return 'REAL'
  if (up === 'MEASURED') return 'MEASURED'
  if (up.includes('PASS') || up === 'COMPLETED' || up === 'SUCCESS') return 'SUCCESS'
  if (up.includes('WARN') || up === 'HYBRID') return 'WARNING'
  if (up.includes('FAIL') || up.includes('ERR')) return 'ERROR'
  if (up === 'RUNNING' || up === 'PENDING') return 'RUNNING'
  if (up.includes('NOT AVAILABLE') || up === 'NOT_AVAILABLE') return 'NOT AVAILABLE'
  return 'N/A'
}

const STYLES: Record<BadgeVariant, string> = {
  REAL: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  MEASURED: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/35',
  SIMULATED: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  SUCCESS: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  WARNING: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  ERROR: 'bg-rose-500/15 text-rose-300 border-rose-500/35',
  RUNNING: 'bg-sky-500/15 text-sky-300 border-sky-500/35 animate-pulse',
  'NOT AVAILABLE': 'bg-slate-500/15 text-slate-400 border-slate-500/30',
  'N/A': 'bg-slate-500/15 text-slate-400 border-slate-500/30',
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ label, variant, className = '' }) => {
  const v = variant || inferVariant(label)
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${STYLES[v]} ${className}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          v === 'REAL' || v === 'SUCCESS'
            ? 'bg-emerald-400'
            : v === 'MEASURED'
              ? 'bg-cyan-400'
              : v === 'SIMULATED' || v === 'WARNING'
                ? 'bg-amber-400'
                : v === 'ERROR'
                  ? 'bg-rose-400'
                  : v === 'RUNNING'
                    ? 'bg-sky-400'
                    : 'bg-slate-400'
        }`}
      />
      {label}
    </span>
  )
}
