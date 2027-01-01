import { useEffect, useState } from 'react'
import EventDetail from './EventDetail'
import SourceAnalyses from './SourceAnalyses'
import SourceAlerts from './SourceAlerts'

const statusLabels = {
  pending: 'Pending',
  delivered: 'Delivered',
  failed: 'Failed',
}

type EventSummary = {
  event_id: string
  event_type: string
  received_at: string
  delivery_status: keyof typeof statusLabels | null
  attempt_count: number | null
  next_attempt_at: string | null
}

const dateTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'short',
  timeStyle: 'medium',
})

function formatTime(value: string | null) {
  return value === null ? '—' : dateTime.format(new Date(value))
}

function EventDashboard({ apiKey }: { apiKey: string }) {
  const [events, setEvents] = useState<EventSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)
  const [deliveryStatus, setDeliveryStatus] = useState('all')
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null)

  function refreshEvents() {
    setError(null)
    setEvents(null)
    setRefreshCount((count) => count + 1)
  }

  function changeDeliveryStatus(nextStatus: string) {
    setDeliveryStatus(nextStatus)
    setError(null)
    setEvents(null)
  }

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({ delivery_status: deliveryStatus })

    async function loadEvents() {
      try {
        const response = await fetch(`/v1/events?${params}`, {
          signal: controller.signal,
          headers: { 'X-API-Key': apiKey },
          cache: 'no-store',
        })
        if (response.status === 401 || response.status === 403) {
          if (!controller.signal.aborted) {
            setError('Invalid API key or insufficient permissions.')
          }
          return
        }

        if (!response.ok) {
          throw new Error(`Request failed with HTTP ${response.status}`)
        }
        const rows: EventSummary[] = await response.json()
        if (!controller.signal.aborted) setEvents(rows)
      } catch {
        if (!controller.signal.aborted) {
          setError('Failed to load events. Check the API connection.')
        }
      }
    }

    void loadEvents()
    return () => controller.abort()
  }, [apiKey, deliveryStatus, refreshCount])

  if (selectedEventId !== null) {
    return (
      <EventDetail
        apiKey={apiKey}
        eventId={selectedEventId}
        onBack={() => {
          setSelectedEventId(null)
          refreshEvents()
        }}
      />
    )
  }

  return (
    <>
      <header className="page-header">
        <h1>Events</h1>
      </header>

      <div className="toolbar">
        <label>
          Webhook status{' '}
          <select
            value={deliveryStatus}
            onChange={(event) => changeDeliveryStatus(event.currentTarget.value)}
          >
            <option value="all">All</option>
            <option value="pending">Pending</option>
            <option value="delivered">Delivered</option>
            <option value="failed">Failed</option>
          </select>
        </label>

        <button
          className="toolbar-end"
          type="button"
          onClick={refreshEvents}
          disabled={events === null && !error}
        >
          Refresh
        </button>
      </div>

      {error && <p role="alert">{error}</p>}
      {!error && events === null && <p role="status">Loading events…</p>}

      {events?.length === 0 && (
        <p>
          {deliveryStatus === 'all'
            ? 'No events yet.'
            : 'No events match the selected status.'}
        </p>
      )}

      {events && events.length > 0 && (
        <div className="table-wrap">
          <table aria-label="Recent events">
            <thead>
              <tr>
                <th scope="col">Event</th>
                <th scope="col">Received at</th>
                <th scope="col">Webhook status</th>
                <th className="number" scope="col">Attempts</th>
                <th scope="col">Next attempt</th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.event_id}>
                  <td>
                    <button
                      className="event-link"
                      type="button"
                      onClick={() => setSelectedEventId(event.event_id)}
                    >
                      {event.event_type}
                    </button>
                  </td>
                  <td>{formatTime(event.received_at)}</td>
                  <td>
                    <span className="status" data-status={event.delivery_status}>
                      {event.delivery_status === null
                        ? 'No delivery record'
                        : statusLabels[event.delivery_status]}
                    </span>
                  </td>
                  <td className="number">{event.attempt_count ?? '—'}</td>
                  <td>{formatTime(event.next_attempt_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

function Dashboard({
  apiKey,
  onDisconnect,
}: {
  apiKey: string
  onDisconnect: () => void
}) {
  const [page, setPage] = useState<'events' | 'analyses' | 'alerts'>('events')

  return (
    <div className="dashboard">
      <aside className="sidebar">
        <div className="brand">
          <img src="/favicon.svg" alt="" />
          DispatchGate
        </div>

        <nav aria-label="Main navigation">
          <button
            className="nav-item"
            type="button"
            aria-current={page === 'events' ? 'page' : undefined}
            onClick={() => setPage('events')}
          >
            Events
          </button>
          <button
            className="nav-item"
            type="button"
            aria-current={page === 'analyses' ? 'page' : undefined}
            onClick={() => setPage('analyses')}
          >
            Analyses
          </button>
          <button
            className="nav-item"
            type="button"
            aria-current={page === 'alerts' ? 'page' : undefined}
            onClick={() => setPage('alerts')}
          >
            Alerts
          </button>
        </nav>

        <button className="disconnect" type="button" onClick={onDisconnect}>
          Disconnect
        </button>
      </aside>

      <main className="workspace">
        {page === 'events' && <EventDashboard apiKey={apiKey} />}
        {page === 'analyses' && <SourceAnalyses apiKey={apiKey} />}
        {page === 'alerts' && <SourceAlerts apiKey={apiKey} />}
      </main>
    </div>
  )
}

export default function App() {
  const [apiKey, setApiKey] = useState('')
  const [draftKey, setDraftKey] = useState('')

  if (apiKey) {
    return (
      <Dashboard
        apiKey={apiKey}
        onDisconnect={() => setApiKey('')}
      />
    )
  }

  return (
    <main className="login">
      <h1 className="brand">
        <img src="/favicon.svg" alt="" />
        DispatchGate
      </h1>

      <form
        onSubmit={(event) => {
          event.preventDefault()
          const key = draftKey.trim()
          if (!key) return

          setApiKey(key)
          setDraftKey('')
        }}
      >
        <label>
          Management API key{' '}
          <input
            type="password"
            autoComplete="off"
            value={draftKey}
            onChange={(event) => setDraftKey(event.currentTarget.value)}
            required
          />
        </label>

        <button className="primary" type="submit" disabled={!draftKey.trim()}>
          Connect
        </button>
      </form>
    </main>
  )
}
