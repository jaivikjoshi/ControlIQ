const BASE = import.meta.env.VITE_API_URL ?? '/api'

export async function apiFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(`API ${path} → ${res.status}`)
  return res.json()
}

export const api = {
  fleetHealth: () => apiFetch<FleetDrone[]>('/fleet/health'),
  droneStatus: (id: string) => apiFetch<DroneStatus>(`/fleet/${id}/status`),
  telemetry: (id: string, window = '5m') =>
    apiFetch<TelemetryBucket[]>(`/telemetry/${id}?window=${window}`),
  gpsTrack: (id: string, window = '5m') =>
    apiFetch<GPSPoint[]>(`/telemetry/${id}/track?window=${window}`),
  anomalies: (params = '') => apiFetch<AnomalyPage>(`/anomalies${params}`),
  anomalySummary: () => apiFetch<AnomalySummaryRow[]>('/anomalies/summary'),
  missions: (params = '') => apiFetch<Mission[]>(`/missions${params}`),
  missionBottlenecks: (id: string) => apiFetch<MissionBottleneck>(`/missions/${id}/bottlenecks`),
  latency: (window = '1h') => apiFetch<LatencyBucket[]>(`/metrics/latency?window=${window}`),
  throughput: (window = '1h') => apiFetch<ThroughputBucket[]>(`/metrics/throughput?window=${window}`),
  metricsSummary: () => apiFetch<MetricsSummary>('/metrics/summary'),
  optimizerHistory: () => apiFetch<OptimizerRun[]>('/metrics/optimizer'),
}

// ─── Types ─────────────────────────────────────────────────────────────────

export interface FleetDrone {
  drone_id: string
  last_seen: string
  mission_state: string
  battery_pct: number | null
  signal_rssi_db: number | null
  cpu_pct: number | null
  anomaly_count_1h: number
  readiness_score: number
}

export interface DroneStatus {
  latest: Record<string, unknown>
  recent_anomalies: AnomalyItem[]
}

export interface TelemetryBucket {
  bucket: string
  battery_pct: number
  velocity_ms: number
  cpu_pct: number
  temp_c: number
  alt_m: number
  avg_latency_ms: number
  event_count: number
}

export interface GPSPoint {
  time: string
  lat: number
  lon: number
  alt_m: number
  mission_state: string
}

export interface AnomalyItem {
  anomaly_id: string
  detected_at: string
  drone_id: string
  signal: string
  severity: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
  score: number
  value: number
  context: Record<string, unknown>
}

export interface AnomalyPage {
  total: number
  items: AnomalyItem[]
}

export interface AnomalySummaryRow {
  signal: string
  severity: string
  count: number
  affected_drones: number
}

export interface Mission {
  mission_id: string
  drone_id: string
  status: string
  scheduled_at: string
  dispatched_at: string | null
  completed_at: string | null
  estimated_duration_s: number | null
}

export interface MissionBottleneck {
  mission_id: string
  legs: LegTiming[]
}

export interface LegTiming {
  leg_name: string
  duration_s: number
  is_bottleneck: boolean
  p95_threshold_s: number | null
}

export interface LatencyBucket {
  bucket: string
  events_ingested: number
  avg_latency_ms: number
  p95_latency_ms: number
  p99_latency_ms: number
  max_latency_ms: number
}

export interface ThroughputBucket {
  bucket: string
  events_per_minute: number
  active_drones: number
}

export interface MetricsSummary {
  total_events: number
  total_drones: number
  p95_latency_ms: number
  avg_latency_ms: number
  earliest_event: string
  latest_event: string
}

export interface OptimizerRun {
  run_id: string
  ran_at: string
  missions_scheduled: number
  late_dispatches_before: number
  late_dispatches_after: number
  efficiency_gain_pct: number
}
