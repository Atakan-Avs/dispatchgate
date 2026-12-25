import { useEffect, useState } from 'react'
import SourceTimeline from './SourceTimeline'

type EventSource = {
  source_id: string
  name: string
  is_active: boolean
}

type SourceAnalysis = {
  minute: string
  event_count: number
  score: number
  threshold: number
  is_anomaly: boolean
}

const dateTime = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'short',
  timeStyle: 'short',
})

export default function SourceAnalyses({ apiKey }: { apiKey: string }) {
  const [sources, setSources] = useState<EventSource[] | null>(null)
  const [sourceId, setSourceId] = useState('')
  const [analyses, setAnalyses] = useState<SourceAnalysis[] | null>(null)
  const [sourceError, setSourceError] = useState<string | null>(null)
  const [analysisError, setAnalysisError] = useState<string | null>(null)
  const [status, setStatus] = useState('all')
  const [refreshCount, setRefreshCount] = useState(0)
  const [timelineHours, setTimelineHours] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [cursors, setCursors] = useState<(string | null)[]>([null])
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

          const page: EventSource[] = await response.json()
          rows.push(...page)

          if (page.length < limit) break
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
    })

    if (cursor) {
      params.set('cursor_minute', cursor)
    }

    if (status !== 'all') {
      params.set('is_anomaly', status === 'anomaly' ? 'true' : 'false')
    }

    async function loadAnalyses() {
      try {
        const response = await fetch(
          `/v1/sources/${sourceId}/analyses?${params}`,
          {
            signal: controller.signal,
            headers: { 'X-API-Key': apiKey },
            cache: 'no-store',
          },
        )

        if (response.status === 401 || response.status === 403) {
          if (!controller.signal.aborted) {
            setAnalysisError('Invalid API key or insufficient permissions.')
          }
          return
        }

        if (!response.ok) {
          throw new Error(`Request failed with HTTP ${response.status}`)
        }

        const rows: SourceAnalysis[] = await response.json()

        if (!controller.signal.aborted) {
          setHasNextPage(rows.length > pageSize)
          setAnalyses(rows.slice(0, pageSize))
        }
      } catch {
        if (!controller.signal.aborted) {
          setAnalysisError('Failed to load source analyses.')
        }
      }
    }

    void loadAnalyses()
    return () => controller.abort()
  }, [apiKey, sources, sourceId, status, refreshCount, pageSize, cursor])

  function resetPagination() {
    setCursors([null])
    setAnalyses(null)
    setAnalysisError(null)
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
    if (page === 1 || (analyses === null && !analysisError)) return

    setAnalyses(null)
    setAnalysisError(null)
    setHasNextPage(false)
    setCursors((current) => current.slice(0, -1))
  }

  function nextPage() {
    if (!hasNextPage || !analyses?.length) return

    const lastAnalysis = analyses[analyses.length - 1]

    setAnalyses(null)
    setAnalysisError(null)
    setHasNextPage(false)
    setCursors((current) => [...current, lastAnalysis.minute])
  }

  return (
    <>
      <header className="page-header">
        <h1>Source analyses</h1>
        <p>Monitor event traffic and detected anomalies.</p>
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
            <option value="normal">Normal</option>
            <option value="anomaly">Anomaly</option>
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
        <SourceTimeline
          key={`${sourceId}:${timelineHours}:${refreshCount}`}
          apiKey={apiKey}
          sourceId={sourceId}
          refreshCount={refreshCount}
          hours={timelineHours}
          onHoursChange={setTimelineHours}
        />
      )}

      {sources && sourceId && (
        <section className="analysis-panel" aria-labelledby="analysis-history">
          <header className="analysis-panel-header">
            <h2 id="analysis-history">Analysis history</h2>
            <p>Historical analysis results for the selected source.</p>
          </header>

          {analysisError && (
            <div className="analysis-message">
              <p role="alert">{analysisError}</p>
            </div>
          )}

          {!analysisError && analyses === null && (
            <p className="analysis-message" role="status">
              Loading analyses…
            </p>
          )}

          {analyses?.length === 0 && (
            <p className="analysis-message">
              {page > 1
                ? 'No analyses available on this page.'
                : status === 'all'
                  ? 'No analyses available for this source.'
                  : 'No analyses match the selected status.'}
            </p>
          )}

          {analyses && analyses.length > 0 && (
            <div className="analysis-table">
              <table aria-label="Source analyses">
                <thead>
                  <tr>
                    <th scope="col">Minute</th>
                    <th scope="col">Events</th>
                    <th scope="col">Score</th>
                    <th scope="col">Threshold</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {analyses.map((analysis) => (
                    <tr key={analysis.minute}>
                      <td>{dateTime.format(new Date(analysis.minute))}</td>
                      <td>{analysis.event_count}</td>
                      <td>{analysis.score.toFixed(4)}</td>
                      <td>{analysis.threshold.toFixed(4)}</td>
                      <td>
                        <span
                          className="analysis-status"
                          data-status={analysis.is_anomaly ? 'anomaly' : 'normal'}
                        >
                          {analysis.is_anomaly ? 'Anomaly' : 'Normal'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <footer className="analysis-pagination">
            <span className="pagination-summary" aria-live="polite">
              {analysisError
                ? 'Unable to load records'
                : analyses === null
                  ? 'Loading records…'
                  : analyses.length === 0
                    ? 'No records'
                    : `Showing ${(page - 1) * pageSize + 1}–${(page - 1) * pageSize + analyses.length}`}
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

              <nav className="pagination-navigation" aria-label="Analysis pagination">
                <button
                  type="button"
                  onClick={previousPage}
                  disabled={page === 1 || (analyses === null && !analysisError)}
                >
                  Previous
                </button>

                <span className="pagination-page" aria-current="page">
                  Page {page}
                </span>

                <button
                  type="button"
                  onClick={nextPage}
                  disabled={!hasNextPage || !analyses?.length}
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
