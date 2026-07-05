import clsx from 'clsx'

const STATE_COLORS: Record<string, string> = {
  IDLE: 'bg-gray-600 text-gray-200',
  TAKEOFF: 'bg-yellow-600 text-yellow-100',
  CRUISE: 'bg-brand-600 text-white',
  HOVER: 'bg-purple-600 text-white',
  RTL: 'bg-orange-500 text-white',
  LANDED: 'bg-green-700 text-green-100',
  FAULT: 'bg-red-600 text-white',
  ABORTED: 'bg-red-900 text-red-200',
}

const SEVERITY_COLORS: Record<string, string> = {
  LOW: 'bg-blue-800 text-blue-200',
  MEDIUM: 'bg-yellow-700 text-yellow-100',
  HIGH: 'bg-orange-600 text-white',
  CRITICAL: 'bg-red-600 text-white',
}

export function StateBadge({ state }: { state: string }) {
  return (
    <span className={clsx('px-2 py-0.5 rounded text-xs font-semibold', STATE_COLORS[state] ?? 'bg-gray-700')}>
      {state}
    </span>
  )
}

export function SeverityBadge({ severity }: { severity: string }) {
  return (
    <span className={clsx('px-2 py-0.5 rounded text-xs font-semibold', SEVERITY_COLORS[severity] ?? 'bg-gray-700')}>
      {severity}
    </span>
  )
}

export function BatteryBar({ pct }: { pct: number | null }) {
  if (pct === null) return <span className="text-gray-500 text-xs">—</span>
  const color = pct > 50 ? 'bg-green-500' : pct > 25 ? 'bg-yellow-500' : 'bg-red-500'
  return (
    <div className="flex items-center gap-2">
      <div className="w-20 h-2 bg-gray-700 rounded overflow-hidden">
        <div className={clsx('h-full rounded', color)} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-gray-300">{pct.toFixed(1)}%</span>
    </div>
  )
}

export function Spinner() {
  return (
    <div className="flex justify-center items-center py-16">
      <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
    </div>
  )
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="bg-red-900/30 border border-red-700 text-red-300 px-4 py-3 rounded-lg text-sm">
      {message}
    </div>
  )
}

export function Card({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={clsx('bg-gray-900 border border-gray-800 rounded-xl p-4', className)}>
      {children}
    </div>
  )
}

export function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="text-lg font-semibold text-gray-200 mb-4">{title}</h2>
      {children}
    </section>
  )
}
