import { useState } from 'react'
import { usePolling } from '../hooks/usePolling'
import { api } from '../api'
import { Card, ErrorBanner, Section, SeverityBadge, Spinner } from '../components/ui'

const SEVERITIES = ['', 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW']

export default function Anomalies() {
  const [severity, setSeverity] = useState('')
  const { data, error, loading } = usePolling(
    () => api.anomalies(severity ? `?severity=${severity}&limit=50` : '?limit=50'),
    5000,
  )
  const { data: summary } = usePolling(() => api.anomalySummary(), 10000)

  return (
    <div className="space-y-6">
      {/* Summary by signal */}
      {summary && summary.length > 0 && (
        <Section title="Anomaly Summary (24h)">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {summary.map((row, i) => (
              <Card key={i}>
                <p className="text-sm font-mono text-gray-300">{row.signal}</p>
                <div className="flex justify-between items-center mt-1">
                  <SeverityBadge severity={row.severity} />
                  <span className="text-lg font-bold">{row.count}</span>
                </div>
                <p className="text-xs text-gray-500 mt-1">{row.affected_drones} drone(s)</p>
              </Card>
            ))}
          </div>
        </Section>
      )}

      {/* Filter */}
      <div className="flex gap-2 flex-wrap">
        {SEVERITIES.map(s => (
          <button
            key={s}
            onClick={() => setSeverity(s)}
            className={`px-3 py-1 rounded text-xs font-semibold border transition-colors ${
              severity === s
                ? 'bg-brand-600 border-brand-600 text-white'
                : 'border-gray-700 text-gray-400 hover:border-gray-500'
            }`}
          >
            {s || 'All'}
          </button>
        ))}
      </div>

      {loading && <Spinner />}
      {error && <ErrorBanner message={error} />}

      {data && (
        <Section title={`Anomaly Feed — ${data.total} total`}>
          <div className="space-y-2">
            {data.items.map(a => (
              <Card key={a.anomaly_id} className="flex justify-between items-start gap-4">
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-mono text-sm text-brand-400">{a.drone_id}</span>
                    <SeverityBadge severity={a.severity} />
                  </div>
                  <p className="text-sm text-gray-300">{a.signal}</p>
                  <p className="text-xs text-gray-500">
                    value: {a.value?.toFixed(2)} · score: {a.score?.toFixed(3)}
                  </p>
                </div>
                <p className="text-xs text-gray-500 whitespace-nowrap">
                  {new Date(a.detected_at).toLocaleString()}
                </p>
              </Card>
            ))}
            {data.items.length === 0 && (
              <p className="text-gray-500 text-sm text-center py-8">No anomalies detected.</p>
            )}
          </div>
        </Section>
      )}
    </div>
  )
}
