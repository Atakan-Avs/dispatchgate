import { useState } from 'react'

export type TimelinePoint = {
  minute: string
  event_count: number
  rejected_count: number
  analyzed_event_count: number | null
  is_anomaly: boolean | null
}

const time = new Intl.DateTimeFormat('en-GB', {
  hour: '2-digit',
  minute: '2-digit',
})

const dateTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'short',
  timeStyle: 'short',
})

function roundStep(value: number) {
  const magnitude = 10 ** Math.floor(Math.log10(value))
  const factor = [1, 2, 5].find((factor) => factor * magnitude >= value) ?? 10
  return factor * magnitude
}

export default function TimelineChart({
  points,
}: {
  points: TimelinePoint[]
}) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null)

  const width = 800
  const height = 240
  const left = 64
  const right = 780
  const top = 16
  const bottom = 204

  const maxEvents = Math.max(
    1,
    ...points.map((point) => point.event_count),
  )

  const step = roundStep(Math.max(1, maxEvents / 4))
  const intervals = Math.ceil(maxEvents / step)
  const maximum = step * intervals

  const x = (index: number) =>
    left + (index / Math.max(1, points.length - 1)) * (right - left)

  const y = (count: number) =>
    bottom - (count / maximum) * (bottom - top)

  const line = points
    .map((point, index) => `${x(index)},${y(point.event_count)}`)
    .join(' ')

  const ticks = Array.from(
    { length: intervals + 1 },
    (_, index) => index * step,
  )

  const timeIndices = [...new Set(
    Array.from(
      { length: 5 },
      (_, index) => Math.round(index * (points.length - 1) / 4),
    ),
  )]

  const activePoint = activeIndex === null
    ? undefined
    : points[activeIndex]

  return (
    <div className="timeline-chart">
      <div className="timeline-plot">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label="Minute-by-minute event traffic and detected anomalies"
          tabIndex={0}
          aria-describedby="timeline-detail"
          onFocus={() => setActiveIndex((current) => current ?? 0)}
          onBlur={() => setActiveIndex(null)}
          onKeyDown={(event) => {
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return

            event.preventDefault()
            const direction = event.key === 'ArrowRight' ? 1 : -1

            setActiveIndex((current) =>
              Math.max(0, Math.min(points.length - 1, (current ?? 0) + direction)),
            )
          }}
          onPointerMove={(event) => {
            const bounds = event.currentTarget.getBoundingClientRect()
            const position = (event.clientX - bounds.left) / bounds.width * width
            const index = Math.round(
              (position - left) / (right - left) * (points.length - 1),
            )

            setActiveIndex(
              Math.max(0, Math.min(points.length - 1, index)),
            )
          }}
          onPointerLeave={() => setActiveIndex(null)}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line
                className="timeline-grid"
                x1={left}
                x2={right}
                y1={y(tick)}
                y2={y(tick)}
              />
              <text
                className="timeline-axis"
                x={left - 10}
                y={y(tick) + 4}
                textAnchor="end"
              >
                {tick.toLocaleString('en-GB', {
                  notation: 'compact',
                })}
              </text>
            </g>
          ))}

          <polyline
            className="timeline-line"
            points={line}
            fill="none"
          />

          {points.map((point, index) =>
            point.is_anomaly === true ? (
              <circle
                key={point.minute}
                className="timeline-anomaly"
                cx={x(index)}
                cy={y(point.event_count)}
                r={3.5}
              />
            ) : point.is_anomaly === null ? (
              <line
                key={point.minute}
                className="timeline-unanalysed"
                x1={x(index)}
                x2={x(index)}
                y1={bottom + 3}
                y2={bottom + 8}
              />
            ) : null,
          )}

          {timeIndices.map((index) => (
            <text
              key={index}
              className="timeline-axis"
              x={x(index)}
              y={height - 8}
              textAnchor="middle"
            >
              {time.format(new Date(points[index].minute))}
            </text>
          ))}

          {activeIndex !== null && activePoint && (
            <g>
              <line
                className="timeline-crosshair"
                x1={x(activeIndex)}
                x2={x(activeIndex)}
                y1={top}
                y2={bottom}
              />
              <circle
                className="timeline-active-point"
                cx={x(activeIndex)}
                cy={y(activePoint.event_count)}
                r={4}
              />
            </g>
          )}
        </svg>
      </div>

      <div id="timeline-detail" className="timeline-detail">
        {activePoint ? (
          <>
            <strong>
              {dateTime.format(new Date(activePoint.minute))}
            </strong>
            <span>Events: {activePoint.event_count}</span>
            <span>Rate limited: {activePoint.rejected_count}</span>
            <span>
              Analyzed events: {activePoint.analyzed_event_count ?? '—'}
            </span>
            <span>
              {activePoint.is_anomaly === null
                ? 'Not analyzed'
                : activePoint.is_anomaly
                  ? 'Anomaly'
                  : 'Normal'}
            </span>
          </>
        ) : (
          <span>Hover, touch or use the arrow keys to inspect a minute.</span>
        )}
      </div>

      <div className="timeline-legend">
        <span><i className="legend-traffic" />Event traffic</span>
        <span><i className="legend-anomaly" />Anomaly</span>
        <span><i className="legend-unanalysed" />Not analyzed</span>
        <span>Times are local</span>
      </div>
    </div>
  )
}
