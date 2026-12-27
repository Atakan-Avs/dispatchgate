import { useEffect, useState } from 'react'

type EventSource = {
  source_id: string
  name: string
  is_active: boolean
}

type SourceAlert = {
  alert_id: string
  source_id: string
  started_at: string
  last_anomaly_at: string
  resolved_at: string | null
  created_at: string
}

type AlertCursor = {
  started_at: string
  alert_id: string
}

const dateTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'short',
  timeStyle: 'short',
})

function formatTime(value: string | null) {
  return value === null ? '—' : dateTime.format(new Date(value))
}

export default function SourceAlerts({ apiKey }: { apiKey: string }) {
  const [sources, setSources] = useState<EventSource[] | null>(null)
  const [sourceId, setSourceId] = useState('')
  const [alerts, setAlerts] = useState<SourceAlert[] | null>(null)
  const [sourceError, setSourceError] = useState<string | null>(null)
  const [alertError, setAlertError] = useState<string | null>(null)
  const [status, setStatus] = useState('all')
  const [refreshCount, setRefreshCount] = useState(0)
  const [pageSize, setPageSize] = useState(25)
  const [cursors, setCursors] = useState<(AlertCursor | null)[]>([null])
  const [hasNextPage, setHasNextPage] = useState(false)

  const page = cursors.length
  const cursor = cursors[page - 1]

  useEffect(() => {
    const controller = new AbortController()

    async function loadSources() {
      try {
        const rows: EventSource[] = []
        const limit = 100
        let offset = 0

        while (!controller.signal.aborted) {
          const response = await fetch(
            `/v1/sources?limit=${limit}&offset=${offset}`,
            {
              signal: controller.signal,
              headers: { 'X-API-Key': apiKey },
              cache: 'no-store',
            },
          )

          if (response.status === 401 || response.status === 403) {
            if (!controller.signal.aborted) {
              setSourceError('Invalid API key or insufficient permissions.')
            }
            return
          }

          if (!response.ok) {
            throw new Error(`Request failed with HTTP ${response.status}`)
          }

          const batch: EventSource[] = await response.json()
          rows.push(...batch)

          if (batch.length < limit) break
          offset += limit
        }

        if (!controller.signal.aborted) {
          setSources(rows)
          setSourceId((current) =>
            rows.some((source) => source.source_id === current)
              ? current
              : rows[0]?.source_id ?? '',
          )
        }
      } catch {
        if (!controller.signal.aborted) {
          setSourceError('Failed to load sources. Check the API connection.')
        }
      }
    }

    void loadSources()
    return () => controller.abort()
  }, [apiKey, refreshCount])

  useEffect(() => {
    if (!sources || !sourceId) return

    const controller = new AbortController()
    const params = new URLSearchParams({
      limit: String(pageSize + 1),
      status,
    })

    if (cursor) {
      params.set('cursor_started_at', cursor.started_at)
      params.set('cursor_alert_id', cursor.alert_id)
    }

    async function loadAlerts() {
      try {
        const response = await fetch(
          `/v1/sources/${sourceId}/alerts?${params}`,
          {
            signal: controller.signal,
            headers: { 'X-API-Key': apiKey },
            cache: 'no-store',
          },
        )

        if (response.status === 401 || response.status === 403) {
          if (!controller.signal.aborted) {
            setAlertError('Invalid API key or insufficient permissions.')
          }
          return
        }

        if (!response.ok) {
          throw new Error(`Request failed with HTTP ${response.status}`)
        }

        const rows: SourceAlert[] = await response.json()

        if (!controller.signal.aborted) {
          setHasNextPage(rows.length > pageSize)
          setAlerts(rows.slice(0, pageSize))
        }
      } catch {
        if (!controller.signal.aborted) {
          setAlertError('Failed to load source alerts.')
        }
      }
    }

    void loadAlerts()
    return () => controller.abort()
  }, [apiKey, sources, sourceId, status, refreshCount, pageSize, cursor])

  function resetPagination() {
    setCursors([null])
    setAlerts(null)
    setAlertError(null)
    setHasNextPage(false)
  }

  function refresh() {
    setSources(null)
    setSourceError(null)
    resetPagination()
    setRefreshCount((count) => count + 1)
  }

  function changeSource(nextSourceId: string) {
    if (nextSourceId === sourceId) return

    setSourceId(nextSourceId)
    resetPagination()
  }

  function changeStatus(nextStatus: string) {
    if (nextStatus === status) return

    setStatus(nextStatus)
    resetPagination()
  }

  function changePageSize(nextPageSize: number) {
    if (nextPageSize === pageSize) return

    setPageSize(nextPageSize)
    resetPagination()
  }

  function previousPage() {
    if (page === 1 || (alerts === null && !alertError)) return

    setAlerts(null)
    setAlertError(null)
    setHasNextPage(false)
    setCursors((current) => current.slice(0, -1))
  }

  function nextPage() {
    if (!hasNextPage || !alerts?.length) return

    const lastAlert = alerts[alerts.length - 1]

    setAlerts(null)
    setAlertError(null)
    setHasNextPage(false)
    setCursors((current) => [
      ...current,
      {
        started_at: lastAlert.started_at,
        alert_id: lastAlert.alert_id,
      },
    ])
  }

  return (
    <>
      <header className="page-header">
        <h1>Alerts</h1>
        <p>Track detected anomalies and their resolution.</p>
      </header>

      <div className="toolbar analysis-toolbar">
        <label>
          Source
          <select
            value={sourceId}
            disabled={!sources?.length}
            onChange={(event) => changeSource(event.currentTarget.value)}
          >
            {!sources?.length && <option value="">No source selected</option>}
            {sources?.map((source) => (
              <option key={source.source_id} value={source.source_id}>
                {source.name}{source.is_active ? '' : ' (inactive)'}
              </option>
            ))}
          </select>
        </label>

        <label>
          Status
          <select
            value={status}
            disabled={!sources?.length}
            onChange={(event) => changeStatus(event.currentTarget.value)}
          >
            <option value="all">All</option>
            <option value="open">Open</option>
            <option value="resolved">Resolved</option>
          </select>
        </label>

        <button
          className="analysis-refresh"
          type="button"
          onClick={refresh}
          disabled={sources === null && !sourceError}
        >
          Refresh
        </button>
      </div>

      {sourceError && <p role="alert">{sourceError}</p>}
      {!sourceError && sources === null && (
        <p role="status">Loading sources…</p>
      )}
      {sources?.length === 0 && <p>No sources available.</p>}

      {sources && sourceId && (
        <section className="analysis-panel" aria-labelledby="alert-history">
          <header className="analysis-panel-header">
            <h2 id="alert-history">Alert history</h2>
          </header>

          {alertError && (
            <div className="analysis-message">
              <p role="alert">{alertError}</p>
            </div>
          )}

          {!alertError && alerts === null && (
            <p className="analysis-message" role="status">
              Loading alerts…
            </p>
          )}

          {alerts?.length === 0 && (
            <p className="analysis-message">
              {page > 1
                ? 'No alerts available on this page.'
                : status === 'all'
                  ? 'No alerts for this source.'
                  : 'No alerts match the selected status.'}
            </p>
          )}

          {alerts && alerts.length > 0 && (
            <div className="analysis-table">
              <table aria-label="Source alerts">
                <thead>
                  <tr>
                    <th scope="col">Status</th>
                    <th scope="col">Started at</th>
                    <th scope="col">Last anomaly</th>
                    <th scope="col">Resolved at</th>
                  </tr>
                </thead>
                <tbody>
                  {alerts.map((alert) => (
                    <tr key={alert.alert_id}>
                      <td>
                        <span
                          className="analysis-status"
                          data-status={alert.resolved_at === null ? 'open' : 'resolved'}
                        >
                          {alert.resolved_at === null ? 'Open' : 'Resolved'}
                        </span>
                      </td>
                      <td>{formatTime(alert.started_at)}</td>
                      <td>{formatTime(alert.last_anomaly_at)}</td>
                      <td>{formatTime(alert.resolved_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <footer className="analysis-pagination">
            <span className="pagination-summary" aria-live="polite">
              {alertError
                ? 'Unable to load records'
                : alerts === null
                  ? 'Loading records…'
                  : alerts.length === 0
                    ? 'No records'
                    : `Showing ${(page - 1) * pageSize + 1}–${(page - 1) * pageSize + alerts.length}`}
            </span>

            <div className="pagination-controls">
              <label>
                Rows per page
                <select
                  value={pageSize}
                  onChange={(event) =>
                    changePageSize(Number(event.currentTarget.value))
                  }
                >
                  <option value={25}>25</option>
                  <option value={50}>50</option>
                </select>
              </label>

              <nav className="pagination-navigation" aria-label="Alert pagination">
                <button
                  type="button"
                  onClick={previousPage}
                  disabled={page === 1 || (alerts === null && !alertError)}
                >
                  Previous
                </button>

                <span className="pagination-page" aria-current="page">
                  Page {page}
                </span>

                <button
                  type="button"
                  onClick={nextPage}
                  disabled={!hasNextPage || !alerts?.length}
                >
                  Next
                </button>
              </nav>
            </div>
          </footer>
        </section>
      )}
    </>
  )
}
