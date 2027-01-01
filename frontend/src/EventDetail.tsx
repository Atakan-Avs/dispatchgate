import { useEffect, useState } from 'react'

const statusLabels = {
  pending: 'Pending',
  delivered: 'Delivered',
  failed: 'Failed',
}

type Delivery = {
  destination: string
  status: keyof typeof statusLabels
  attempt_count: number
  next_attempt_at: string | null
}

type Event = {
  event_id: string
  event_type: string
  occurred_at: string
  received_at: string
  delivery_status: keyof typeof statusLabels | null
  source_id: string | null
  payload: Record<string, unknown>
  deliveries: Delivery[]
}

type DeliveryAttempt = {
  destination: string
  replay_generation: number
  attempt_count: number
  started_at: string
  duration_ms: number
  is_successful: boolean
  http_status: number | null
  error_type: string | null
}

const dateTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'short',
  timeStyle: 'medium',
})

function formatTime(value: string | null) {
  return value === null ? '—' : dateTime.format(new Date(value))
}

export default function EventDetail({
  apiKey,
  eventId,
  onBack,
}: {
  apiKey: string
  eventId: string
  onBack: () => void
}) {
  const [event, setEvent] = useState<Event | null>(null)
  const [attempts, setAttempts] = useState<DeliveryAttempt[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [replayError, setReplayError] = useState<string | null>(null)
  const [isReplaying, setIsReplaying] = useState(false)
  const [refreshCount, setRefreshCount] = useState(0)

  const isLoading = !error && (event === null || attempts === null)

  useEffect(() => {
    const controller = new AbortController()

    async function load<T>(path: string): Promise<T | null> {
      const response = await fetch(path, {
        signal: controller.signal,
        headers: { 'X-API-Key': apiKey },
        cache: 'no-store',
      })

      if (response.status === 401 || response.status === 403) {
        if (!controller.signal.aborted) {
          setError('Invalid API key or insufficient permissions.')
        }
        return null
      }

      if (!response.ok) {
        throw new Error(`Request failed with HTTP ${response.status}`)
      }
      return response.json()
    }

    async function loadEvent() {
      try {
        const path = `/v1/events/${eventId}`
        const detail = await load<Event>(path)
        if (detail === null) return

        const rows: DeliveryAttempt[] = []
        const limit = 100

        while (true) {
          const batch = await load<DeliveryAttempt[]>(
            `${path}/attempts?limit=${limit}&offset=${rows.length}`,
          )
          if (batch === null) return

          rows.push(...batch)
          if (batch.length < limit) break
        }

        if (!controller.signal.aborted) {
          setEvent(detail)
          setAttempts(rows)
        }
      } catch {
        if (!controller.signal.aborted) {
          setError('Failed to load the event. Check the API connection.')
        }
      }
    }

    void loadEvent()
    return () => controller.abort()
  }, [apiKey, eventId, refreshCount])

  function refresh() {
    setEvent(null)
    setAttempts(null)
    setError(null)
    setReplayError(null)
    setRefreshCount((count) => count + 1)
  }

  async function replay() {
    setIsReplaying(true)
    setReplayError(null)

    try {
      const response = await fetch(`/v1/events/${eventId}/replay`, {
        method: 'POST',
        headers: { 'X-API-Key': apiKey },
      })

      if (response.status === 409) {
        setReplayError('No delivery is failed anymore. Refresh to see the current status.')
        return
      }

      if (!response.ok) {
        throw new Error(`Request failed with HTTP ${response.status}`)
      }
      refresh()
    } catch {
      setReplayError('Failed to replay the deliveries.')
    } finally {
      setIsReplaying(false)
    }
  }

  return (
    <>
      <header className="page-header">
        <h1>{event?.event_type ?? 'Event'}</h1>
        <p className="event-id">{eventId}</p>
      </header>

      <div className="toolbar">
        <button type="button" onClick={onBack}>
          Back to events
        </button>
        <button type="button" onClick={refresh} disabled={isLoading || isReplaying}>
          Refresh
        </button>
        {event?.delivery_status === 'failed' && (
          <button
            className="primary"
            type="button"
            onClick={() => void replay()}
            disabled={isReplaying}
          >
            {isReplaying ? 'Replaying…' : 'Replay failed deliveries'}
          </button>
        )}
      </div>

      {error && <p role="alert">{error}</p>}
      {isLoading && <p role="status">Loading event…</p>}

      {event && attempts && (
        <div className="event-detail">
          {replayError && <p role="alert">{replayError}</p>}

          <section className="analysis-panel" aria-labelledby="event-overview">
            <header className="analysis-panel-header">
              <h2 id="event-overview">Overview</h2>
            </header>

            <dl className="event-facts">
              <div>
                <dt>Webhook status</dt>
                <dd>
                  <span className="status" data-status={event.delivery_status}>
                    {event.delivery_status === null
                      ? 'No delivery record'
                      : statusLabels[event.delivery_status]}
                  </span>
                </dd>
              </div>
              <div>
                <dt>Occurred at</dt>
                <dd>{formatTime(event.occurred_at)}</dd>
              </div>
              <div>
                <dt>Received at</dt>
                <dd>{formatTime(event.received_at)}</dd>
              </div>
              <div>
                <dt>Source ID</dt>
                <dd>{event.source_id ? <code>{event.source_id}</code> : '—'}</dd>
              </div>
            </dl>
          </section>

          <section className="analysis-panel" aria-labelledby="event-deliveries">
            <header className="analysis-panel-header">
              <h2 id="event-deliveries">Deliveries</h2>
            </header>

            {event.deliveries.length === 0 ? (
              <p className="analysis-message">This event has no deliveries.</p>
            ) : (
              <div className="analysis-table">
                <table aria-label="Deliveries">
                  <thead>
                    <tr>
                      <th scope="col">Destination</th>
                      <th scope="col">Status</th>
                      <th className="number" scope="col">Attempts</th>
                      <th scope="col">Next attempt</th>
                    </tr>
                  </thead>
                  <tbody>
                    {event.deliveries.map((delivery) => (
                      <tr key={delivery.destination}>
                        <td>{delivery.destination}</td>
                        <td>
                          <span className="status" data-status={delivery.status}>
                            {statusLabels[delivery.status]}
                          </span>
                        </td>
                        <td className="number">{delivery.attempt_count}</td>
                        <td>{formatTime(delivery.next_attempt_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="analysis-panel" aria-labelledby="event-attempts">
            <header className="analysis-panel-header">
              <h2 id="event-attempts">Delivery attempts</h2>
            </header>

            {attempts.length === 0 ? (
              <p className="analysis-message">No delivery attempts yet.</p>
            ) : (
              <div className="analysis-table">
                <table aria-label="Delivery attempts">
                  <thead>
                    <tr>
                      <th scope="col">Destination</th>
                      <th scope="col">Delivery</th>
                      <th className="number" scope="col">Attempt</th>
                      <th scope="col">Result</th>
                      <th className="number" scope="col">HTTP status</th>
                      <th scope="col">Error</th>
                      <th scope="col">Started at</th>
                      <th className="number" scope="col">Duration</th>
                    </tr>
                  </thead>
                  <tbody>
                    {attempts.map((attempt) => (
                      <tr
                        key={`${attempt.destination}-${attempt.replay_generation}-${attempt.attempt_count}`}
                      >
                        <td>{attempt.destination}</td>
                        <td>
                          {attempt.replay_generation === 0
                            ? 'Original'
                            : `Replay ${attempt.replay_generation}`}
                        </td>
                        <td className="number">{attempt.attempt_count}</td>
                        <td>
                          <span
                            className="status"
                            data-status={attempt.is_successful ? 'delivered' : 'failed'}
                          >
                            {attempt.is_successful ? 'Delivered' : 'Failed'}
                          </span>
                        </td>
                        <td className="number">{attempt.http_status ?? '—'}</td>
                        <td>{attempt.error_type ?? '—'}</td>
                        <td>{formatTime(attempt.started_at)}</td>
                        <td className="number">{attempt.duration_ms} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="analysis-panel" aria-labelledby="event-payload">
            <header className="analysis-panel-header">
              <h2 id="event-payload">Payload</h2>
            </header>
            <pre className="event-payload">
              {JSON.stringify(event.payload, null, 2)}
            </pre>
          </section>
        </div>
      )}
    </>
  )
}
