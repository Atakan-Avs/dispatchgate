import { useEffect, useState } from 'react'
import TimelineChart, { type TimelinePoint } from './TimelineChart'

type TimelineProps = {
  apiKey: string
  sourceId: string
  refreshCount: number
  hours: number
  onHoursChange: (hours: number) => void
}

export default function SourceTimeline({
  apiKey,
  sourceId,
  refreshCount,
  hours,
  onHoursChange,
}: TimelineProps) {
  const [points, setPoints] = useState<TimelinePoint[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    const end = Math.floor(Date.now() / 60_000) * 60_000
    const start = end - hours * 60 * 60_000

    const params = new URLSearchParams({
      start_at: new Date(start).toISOString(),
      end_at: new Date(end).toISOString(),
    })

    async function loadTimeline() {
      try {
        const response = await fetch(
          `/v1/sources/${sourceId}/timeline?${params}`,
          {
            signal: controller.signal,
            headers: { 'X-API-Key': apiKey },
            cache: 'no-store',
          },
        )

        if (response.status === 401 || response.status === 403) {
          if (!controller.signal.aborted) {
            setError('Invalid API key or insufficient permissions.')
          }
          return
        }

        if (!response.ok) {
          throw new Error(`Request failed with HTTP ${response.status}`)
        }

        const rows: TimelinePoint[] = await response.json()

        if (!controller.signal.aborted) {
          setPoints(rows)
        }
      } catch {
        if (!controller.signal.aborted) {
          setError('Failed to load source timeline.')
        }
      }
    }

    void loadTimeline()
    return () => controller.abort()
  }, [apiKey, sourceId, refreshCount, hours])

  const totalEvents = points?.reduce(
    (total, point) => total + point.event_count,
    0,
  ) ?? 0

  const averageEvents = points?.length
    ? totalEvents / points.length
    : 0

  const anomalies = points?.filter(
    (point) => point.is_anomaly === true,
  ).length ?? 0

  const analyzedMinutes = points?.filter(
    (point) => point.is_anomaly !== null,
  ).length ?? 0

  return (
    <section className="analysis-panel timeline-panel" aria-labelledby="traffic-timeline">
      <header className="analysis-panel-header timeline-header">
        <div>
          <h2 id="traffic-timeline">Traffic &amp; Anomalies</h2>
          <p>Event volume and historical anomaly results.</p>
        </div>

        <div className="timeline-range" role="group" aria-label="Time range">
          {[1, 6, 24].map((range) => (
            <button
              key={range}
              type="button"
              aria-pressed={hours === range}
              onClick={() => onHoursChange(range)}
            >
              {range}h
            </button>
          ))}
        </div>
      </header>

      {error && (
        <div className="analysis-message">
          <p role="alert">{error}</p>
        </div>
      )}

      {!error && points === null && (
        <p className="analysis-message" role="status">
          Loading timeline…
        </p>
      )}

      {points?.length === 0 && (
        <p className="analysis-message">No timeline data available.</p>
      )}

      {points && points.length > 0 && (
        <div className="timeline-content">
          <div className="timeline-metrics">
            <div>
              <span>Total events</span>
              <strong>{totalEvents.toLocaleString('en-GB')}</strong>
            </div>
            <div>
              <span>Avg. events/min</span>
              <strong>{averageEvents.toFixed(1)}</strong>
            </div>
            <div>
              <span>Anomalies</span>
              <strong>{anomalies}</strong>
            </div>
            <div>
              <span>Analyzed minutes</span>
              <strong>{analyzedMinutes} / {points.length}</strong>
            </div>
          </div>

          <TimelineChart points={points} />
        </div>
      )}
    </section>
  )
}
