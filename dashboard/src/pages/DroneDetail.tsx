import { useParams, Link } from 'react-router-dom'
import { usePolling } from '../hooks/usePolling'
import { api } from '../api'
import { BatteryBar, Card, ErrorBanner, Section, SeverityBadge, Spinner, StateBadge } from '../components/ui'
import { ArrowLeft } from 'lucide-react'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts'

export default function DroneDetail() {
  const { droneId } = useParams<{ droneId: string }>()
  const { data: status, error } = usePolling(() => api.droneStatus(droneId!), 3000)
  const { data: telemetry } = usePolling(() => api.telemetry(droneId!, '15m'), 5000)

  if (error) return <ErrorBanner message={error} />
  if (!status) return <Spinner />

  const latest = status.latest as Record<string, unknown>

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Link to="/" className="text-gray-400 hover:text-white">
          <ArrowLeft size={20} />
        </Link>
        <h1 className="text-xl font-bold font-mono">{droneId}</h1>
        <StateBadge state={String(latest.mission_state ?? 'IDLE')} />
      </div>

      {/* Latest snapshot */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card>
          <p className="text-xs text-gray-400 mb-1">Battery</p>
          <BatteryBar pct={latest.battery_pct as number} />
        </Card>
        <Card>
          <p className="text-xs text-gray-400 mb-1">CPU</p>
          <p className="text-2xl font-bold">{(latest.cpu_pct as number)?.toFixed(1) ?? '—'}%</p>
        </Card>
        <Card>
          <p className="text-xs text-gray-400 mb-1">Temp</p>
          <p className="text-2xl font-bold">{(latest.temp_c as number)?.toFixed(1) ?? '—'}°C</p>
        </Card>
        <Card>
          <p className="text-xs text-gray-400 mb-1">RSSI</p>
          <p className="text-2xl font-bold">{(latest.signal_rssi_db as number)?.toFixed(0) ?? '—'} dBm</p>
        </Card>
      </div>

      {/* Battery timeline */}
      {telemetry && telemetry.length > 0 && (
        <Section title="Battery & CPU (15m)">
          <Card>
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={telemetry}>
                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                <XAxis dataKey="bucket" tickFormatter={v => new Date(v).toLocaleTimeString()} tick={{ fill: '#9ca3af', fontSize: 11 }} />
                <YAxis yAxisId="left" domain={[0, 100]} tick={{ fill: '#9ca3af', fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: 8 }}
                  labelFormatter={v => new Date(v).toLocaleTimeString()}
                />
                <Line yAxisId="left" type="monotone" dataKey="battery_pct" stroke="#22c55e" dot={false} name="Battery %" strokeWidth={2} />
                <Line yAxisId="left" type="monotone" dataKey="cpu_pct" stroke="#f59e0b" dot={false} name="CPU %" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </Card>
        </Section>
      )}

      {/* Recent anomalies */}
      {status.recent_anomalies.length > 0 && (
        <Section title="Recent Anomalies">
          <div className="space-y-2">
            {status.recent_anomalies.map(a => (
              <Card key={a.anomaly_id} className="flex justify-between items-center">
                <div>
                  <p className="text-sm font-mono">{a.signal}</p>
                  <p className="text-xs text-gray-400">{new Date(a.detected_at).toLocaleString()}</p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-gray-300">score: {a.score?.toFixed(2)}</span>
                  <SeverityBadge severity={a.severity} />
                </div>
              </Card>
            ))}
          </div>
        </Section>
      )}
    </div>
  )
}
