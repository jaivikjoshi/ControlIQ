import { usePolling } from '../hooks/usePolling'
import { api, FleetDrone } from '../api'
import { BatteryBar, Card, ErrorBanner, Section, Spinner, StateBadge } from '../components/ui'
import { Link } from 'react-router-dom'
import { Activity, AlertTriangle, CheckCircle } from 'lucide-react'

export default function FleetOverview() {
  const { data: drones, error, loading } = usePolling(() => api.fleetHealth(), 3000)
  const { data: summary } = usePolling(() => api.metricsSummary(), 5000)

  if (loading) return <Spinner />
  if (error) return <ErrorBanner message={error} />

  const healthy = drones?.filter(d => d.readiness_score > 0.6).length ?? 0
  const critical = drones?.filter(d => d.anomaly_count_1h > 0).length ?? 0

  return (
    <div className="space-y-6">
      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card className="flex items-center gap-3">
          <Activity className="text-brand-500 shrink-0" />
          <div>
            <p className="text-2xl font-bold">{summary?.total_events?.toLocaleString() ?? '—'}</p>
            <p className="text-xs text-gray-400">Total Events</p>
          </div>
        </Card>
        <Card className="flex items-center gap-3">
          <CheckCircle className="text-green-500 shrink-0" />
          <div>
            <p className="text-2xl font-bold">{drones?.length ?? '—'}</p>
            <p className="text-xs text-gray-400">Active Drones</p>
          </div>
        </Card>
        <Card className="flex items-center gap-3">
          <Activity className="text-yellow-500 shrink-0" />
          <div>
            <p className="text-2xl font-bold">{summary?.p95_latency_ms?.toFixed(0) ?? '—'} ms</p>
            <p className="text-xs text-gray-400">p95 Latency</p>
          </div>
        </Card>
        <Card className="flex items-center gap-3">
          <AlertTriangle className="text-red-500 shrink-0" />
          <div>
            <p className="text-2xl font-bold">{critical}</p>
            <p className="text-xs text-gray-400">Drones w/ Anomalies (1h)</p>
          </div>
        </Card>
      </div>

      {/* Fleet grid */}
      <Section title={`Fleet Status — ${drones?.length ?? 0} drones`}>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
          {drones?.map(drone => (
            <DroneCard key={drone.drone_id} drone={drone} />
          ))}
        </div>
      </Section>
    </div>
  )
}

function DroneCard({ drone }: { drone: FleetDrone }) {
  const readinessColor =
    drone.readiness_score > 0.7
      ? 'border-green-800'
      : drone.readiness_score > 0.4
      ? 'border-yellow-800'
      : 'border-red-800'

  return (
    <Link to={`/drone/${drone.drone_id}`}>
      <Card className={`hover:border-brand-600 transition-colors cursor-pointer border ${readinessColor}`}>
        <div className="flex justify-between items-start mb-2">
          <p className="font-mono text-sm font-semibold text-gray-200">{drone.drone_id}</p>
          <StateBadge state={drone.mission_state} />
        </div>
        <div className="space-y-1.5">
          <BatteryBar pct={drone.battery_pct} />
          <div className="flex justify-between text-xs text-gray-400">
            <span>CPU: {drone.cpu_pct?.toFixed(0) ?? '—'}%</span>
            <span>RSSI: {drone.signal_rssi_db?.toFixed(0) ?? '—'} dBm</span>
          </div>
          <div className="flex justify-between text-xs">
            <span className="text-gray-500">Readiness</span>
            <span className={drone.readiness_score > 0.6 ? 'text-green-400' : 'text-yellow-400'}>
              {(drone.readiness_score * 100).toFixed(0)}%
            </span>
          </div>
          {drone.anomaly_count_1h > 0 && (
            <p className="text-xs text-red-400 flex items-center gap-1">
              <AlertTriangle size={12} />
              {drone.anomaly_count_1h} anomal{drone.anomaly_count_1h === 1 ? 'y' : 'ies'} (1h)
            </p>
          )}
        </div>
      </Card>
    </Link>
  )
}
