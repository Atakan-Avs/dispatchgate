import { useEffect, useState } from 'react'

const statusLabels = {
  pending: 'Bekliyor',
  delivered: 'Teslim edildi',
  failed: 'Başarısız',
}

type EventSummary = {
  event_id: string
  event_type: string
  received_at: string
  delivery_status: keyof typeof statusLabels | null
  attempt_count: number | null
  next_attempt_at: string | null
}

const dateTime = new Intl.DateTimeFormat('tr-TR', {
  dateStyle: 'short',
  timeStyle: 'medium',
})

function formatTime(value: string | null) {
  return value === null ? '—' : dateTime.format(new Date(value))
}

function EventDashboard({
  apiKey,
  onDisconnect,
}: {
  apiKey: string
  onDisconnect: () => void
}) {
  const [events, setEvents] = useState<EventSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)
  const [deliveryStatus, setDeliveryStatus] = useState('all')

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
            setError('API anahtarı geçersiz veya erişim yetkisi yok.')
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
          setError('Event’ler yüklenemedi. API bağlantısını kontrol et.')
        }
      }
    }

    void loadEvents()
    return () => controller.abort()
  }, [apiKey, deliveryStatus, refreshCount])

  return (
    <main>
      <h1>DispatchGate · Son event’ler</h1>

      <button type="button" onClick={onDisconnect}>
        Bağlantıyı kes
      </button>

      <button
        type="button"
        onClick={refreshEvents}
        disabled={events === null && !error}
      >
        Yenile
      </button>

      <label>
        Webhook durumu{' '}
        <select
          value={deliveryStatus}
          onChange={(event) => changeDeliveryStatus(event.currentTarget.value)}
        >
          <option value="all">Tümü</option>
          <option value="pending">Bekliyor</option>
          <option value="delivered">Teslim edildi</option>
          <option value="failed">Başarısız</option>
        </select>
      </label>

      {error && <p role="alert">{error}</p>}
      {!error && events === null && <p role="status">Event’ler yükleniyor…</p>}

      {events?.length === 0 && (
        <p>
          {deliveryStatus === 'all'
            ? 'Henüz event kaydı yok.'
            : 'Seçili durumda event yok.'}
        </p>
      )}

      {events && events.length > 0 && (
        <div className="table-wrap">
          <table aria-label="Son event’ler">
            <thead>
              <tr>
                <th scope="col">Event</th>
                <th scope="col">Alınma zamanı</th>
                <th scope="col">Webhook durumu</th>
                <th scope="col">Deneme</th>
                <th scope="col">Sonraki deneme</th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.event_id}>
                  <td>{event.event_type}</td>
                  <td>{formatTime(event.received_at)}</td>
                  <td data-status={event.delivery_status}>
                    {event.delivery_status === null
                      ? 'Teslimat kaydı yok'
                      : statusLabels[event.delivery_status]}
                  </td>
                  <td>{event.attempt_count ?? '—'}</td>
                  <td>{formatTime(event.next_attempt_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  )
}


export default function App() {
  const [apiKey, setApiKey] = useState('')
  const [draftKey, setDraftKey] = useState('')

  if (apiKey) {
    return (
      <EventDashboard
        apiKey={apiKey}
        onDisconnect={() => setApiKey('')}
      />
    )
  }

  return (
    <main>
      <h1>DispatchGate</h1>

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

        <button type="submit" disabled={!draftKey.trim()}>
          Bağlan
        </button>
      </form>
    </main>
  )
}
