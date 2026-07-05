import { usePolling } from '../hooks/usePolling'
import { api } from '../api'
import { Card, ErrorBanner, Section, Spinner } from '../components/ui'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend,
  BarChart, Bar,
} from 'recharts'

export default function Metrics() {
  const { data: latency, error: latErr } = usePolling(() => api.latency('1h'), 10000)
  const { data: throughput } = usePolling(() => api.throughput('1h'), 10000)
  const { data: optimizer } = usePolling(() => api.optimizerHistory(), 15000)

  return (
    <div className="space-y-6">
      {latErr && <ErrorBanner message={latErr} />}

      {/* Latency chart */}
      <Section title="Ingestion Latency — p95 / p99 (1h)">
        <Card>
          {!latency ? (
            <Spinner />
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={latency}>
                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                <XAxis dataKey="bucket" tickFormatter={v => new Date(v).toLocaleTimeString()} tick={{ fill: '#9ca3af', fontSize: 11 }} />
                <YAxis tick={{ fill: '#9ca3af', fontSize: 11 }} unit="ms" />
                <Tooltip
                  contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: 8 }}
                  labelFormatter={v => new Date(v).toLocaleTimeString()}
                />
                <Legend />
                <Line type="monotone" dataKey="p95_latency_ms" stroke="#0ea5e9" dot={false} name="p95 (ms)" strokeWidth={2} />
                <Line type="monotone" dataKey="p99_latency_ms" stroke="#f59e0b" dot={false} name="p99 (ms)" strokeWidth={2} />
                <Line type="monotone" dataKey="avg_latency_ms" stroke="#6b7280" dot={false} name="avg (ms)" strokeDasharray="4 4" />
              </LineChart>
            </ResponsiveContainer>
          )}
        </Card>
      </Section>

      {/* Throughput chart */}
      <Section title="Events Ingested per Minute (1h)">
        <Card>
          {!throughput ? (
            <Spinner />
          ) : (
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={throughput}>
                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                <XAxis dataKey="bucket" tickFormatter={v => new Date(v).toLocaleTimeString()} tick={{ fill: '#9ca3af', fontSize: 11 }} />
                <YAxis tick={{ fill: '#9ca3af', fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: 8 }}
                  labelFormatter={v => new Date(v).toLocaleTimeString()}
                />
                <Bar dataKey="events_per_minute" fill="#0ea5e9" name="Events/min" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </Card>
      </Section>

      {/* Optimizer results */}
      {optimizer && optimizer.length > 0 && (
        <Section title="Optimizer Runs">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-400 border-b border-gray-800">
                  <th className="text-left pb-2">Ran At</th>
                  <th className="text-right pb-2">Missions</th>
                  <th className="text-right pb-2">Late Before</th>
                  <th className="text-right pb-2">Late After</th>
                  <th className="text-right pb-2">Efficiency Gain</th>
                </tr>
              </thead>
              <tbody>
                {optimizer.map(run => (
                  <tr key={run.run_id} className="border-b border-gray-800/50 hover:bg-gray-800/30">
                    <td className="py-2 text-gray-300">{new Date(run.ran_at).toLocaleString()}</td>
                    <td className="text-right py-2">{run.missions_scheduled}</td>
                    <td className="text-right py-2 text-red-400">{run.late_dispatches_before}</td>
                    <td className="text-right py-2 text-green-400">{run.late_dispatches_after}</td>
                    <td className="text-right py-2 font-semibold text-brand-400">
                      {run.efficiency_gain_pct.toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}
    </div>
  )
}
