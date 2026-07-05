/**
 * ControlIQ API Benchmark — k6 load test
 *
 * Usage:
 *   k6 run scripts/benchmark.js --out json=docs/benchmark-results.json
 *
 * Stages:
 *   0–30s:  ramp to 100 VUs
 *   30–90s: hold 100 VUs
 *   90–120s: ramp to 500 VUs
 *   120–180s: hold 500 VUs
 *   180–210s: ramp down
 *
 * Success criteria: p95 < 700ms at 500 VUs
 */
import http from 'k6/http'
import { check, sleep } from 'k6'
import { Rate, Trend } from 'k6/metrics'

const errorRate = new Rate('errors')
const fleetLatency = new Trend('fleet_health_latency', true)
const anomalyLatency = new Trend('anomaly_latency', true)

export const options = {
  stages: [
    { duration: '30s', target: 100 },
    { duration: '60s', target: 100 },
    { duration: '30s', target: 500 },
    { duration: '60s', target: 500 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    'http_req_duration{endpoint:fleet}': ['p(95)<700'],
    'http_req_duration{endpoint:anomalies}': ['p(95)<700'],
    'errors': ['rate<0.01'],
  },
}

const BASE = __ENV.API_URL || 'http://localhost:8000'

const ENDPOINTS = [
  { path: '/fleet/health', tag: 'fleet', weight: 40 },
  { path: '/anomalies?limit=20', tag: 'anomalies', weight: 20 },
  { path: '/metrics/summary', tag: 'metrics', weight: 20 },
  { path: '/metrics/latency?window=1h', tag: 'latency', weight: 10 },
  { path: '/metrics/throughput?window=1h', tag: 'throughput', weight: 10 },
]

function weightedPick() {
  const total = ENDPOINTS.reduce((s, e) => s + e.weight, 0)
  let r = Math.random() * total
  for (const e of ENDPOINTS) {
    if (r < e.weight) return e
    r -= e.weight
  }
  return ENDPOINTS[0]
}

export default function () {
  const endpoint = weightedPick()
  const res = http.get(`${BASE}${endpoint.path}`, {
    tags: { endpoint: endpoint.tag },
  })

  const ok = check(res, {
    'status 200': (r) => r.status === 200,
    'latency < 700ms': (r) => r.timings.duration < 700,
  })

  errorRate.add(!ok)

  if (endpoint.tag === 'fleet') fleetLatency.add(res.timings.duration)
  if (endpoint.tag === 'anomalies') anomalyLatency.add(res.timings.duration)

  sleep(Math.random() * 0.5 + 0.1)
}
