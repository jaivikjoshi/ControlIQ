import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import FleetOverview from './pages/FleetOverview'
import DroneDetail from './pages/DroneDetail'
import Anomalies from './pages/Anomalies'
import Metrics from './pages/Metrics'
import { Activity, AlertTriangle, BarChart2, Zap } from 'lucide-react'

const NAV = [
  { to: '/', label: 'Fleet', icon: <Activity size={16} />, end: true },
  { to: '/anomalies', label: 'Anomalies', icon: <AlertTriangle size={16} />, end: false },
  { to: '/metrics', label: 'Metrics', icon: <BarChart2 size={16} />, end: false },
]

export default function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen flex flex-col">
        {/* Top nav */}
        <header className="border-b border-gray-800 bg-gray-950 sticky top-0 z-50">
          <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Zap className="text-brand-500" size={22} />
              <span className="font-bold text-lg tracking-tight">ControlIQ</span>
              <span className="text-gray-500 text-xs ml-1 hidden sm:inline">
                Robotics Telemetry Platform
              </span>
            </div>
            <nav className="flex gap-1">
              {NAV.map(n => (
                <NavLink
                  key={n.to}
                  to={n.to}
                  end={n.end}
                  className={({ isActive }) =>
                    `flex items-center gap-1.5 px-3 py-1.5 rounded text-sm transition-colors ${
                      isActive
                        ? 'bg-brand-600 text-white'
                        : 'text-gray-400 hover:text-white hover:bg-gray-800'
                    }`
                  }
                >
                  {n.icon}
                  {n.label}
                </NavLink>
              ))}
            </nav>
          </div>
        </header>

        {/* Main */}
        <main className="flex-1 max-w-7xl mx-auto w-full px-4 py-6">
          <Routes>
            <Route path="/" element={<FleetOverview />} />
            <Route path="/drone/:droneId" element={<DroneDetail />} />
            <Route path="/anomalies" element={<Anomalies />} />
            <Route path="/metrics" element={<Metrics />} />
          </Routes>
        </main>

        <footer className="border-t border-gray-800 text-center text-xs text-gray-600 py-3">
          ControlIQ · Jaivik Joshi · Built with FastAPI, TimescaleDB, MQTT, OpenTelemetry
        </footer>
      </div>
    </BrowserRouter>
  )
}
