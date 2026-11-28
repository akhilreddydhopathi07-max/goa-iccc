import 'leaflet/dist/leaflet.css'
import type { ReactNode } from 'react'
import { CircleMarker, MapContainer, TileLayer, Tooltip } from 'react-leaflet'

export type Pt = { id: string | number; lat: number; lon: number; color: string; r?: number; label: ReactNode; onClick?: () => void; fill?: number }

export default function GoaMap({ points, height = 420 }: { points: Pt[]; height?: number }) {
  return (
    <div style={{ height }} className="rounded-2xl overflow-hidden border border-navy-100">
      <MapContainer center={[15.38, 74.0]} zoom={10} style={{ height: '100%', width: '100%' }} scrollWheelZoom={false}>
        <TileLayer attribution='&copy; OpenStreetMap contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {points.map((p) => (
          <CircleMarker key={p.id} center={[p.lat, p.lon]} radius={p.r || 9}
            pathOptions={{ color: '#fff', weight: 2, fillColor: p.color, fillOpacity: p.fill ?? 0.9 }}
            eventHandlers={p.onClick ? { click: p.onClick } : undefined}>
            <Tooltip direction="top">{p.label}</Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  )
}

export const RISK_COLOR: Record<string, string> = { very_low: '#5FC8BB', low: '#14A090', moderate: '#FBB21A', high: '#E53935', very_high: '#7F1717' }
export const READY_COLOR: Record<string, string> = { green: '#14A090', amber: '#F59E0B', red: '#C62828' }
