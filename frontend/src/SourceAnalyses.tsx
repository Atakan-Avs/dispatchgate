import { useEffect, useState } from 'react'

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
    const params = new URLSearchParams({ limit: '25' })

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
          setAnalyses(rows)
        }
      } catch {
        if (!controller.signal.aborted) {
          setAnalysisError('Failed to load source analyses.')
        }
      }
    }

    void loadAnalyses()
    return () => controller.abort()
  }, [apiKey, sources, sourceId, status, refreshCount])

  function refresh() {
    setSources(null)
    setAnalyses(null)
    setSourceError(null)
    setAnalysisError(null)
    setRefreshCount((count) => count + 1)
  }

  function changeSource(nextSourceId: string) {
    setSourceId(nextSourceId)
    setAnalyses(null)
    setAnalysisError(null)
  }

  function changeStatus(nextStatus: string) {
    setStatus(nextStatus)
    setAnalyses(null)
    setAnalysisError(null)
  }

  return (
    <>
      <header className="page-header">
        <h1>Source analyses</h1>
        <p>Monitor event traffic and detected anomalies.</p>
      </header>

      <div className="toolbar">
        <button
          type="button"
          onClick={refresh}
          disabled={sources === null && !sourceError}
        >
          Refresh
        </button>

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
      </div>

      {sourceError && <p role="alert">{sourceError}</p>}
      {!sourceError && sources === null && (
        <p role="status">Loading sources…</p>
      )}
      {sources?.length === 0 && <p>No sources available.</p>}

      {analysisError && <p role="alert">{analysisError}</p>}
      {sourceId && sources && !analysisError && analyses === null && (
        <p role="status">Loading analyses…</p>
      )}

      {analyses?.length === 0 && (
        <p>
          {status === 'all'
            ? 'No analyses available for this source.'
            : 'No analyses match the selected status.'}
        </p>
      )}

      {analyses && analyses.length > 0 && (
        <>
          <div className="table-wrap">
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
                    <td data-status={analysis.is_anomaly ? 'anomaly' : 'normal'}>
                      {analysis.is_anomaly ? 'Anomaly' : 'Normal'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="table-summary">
            Showing {analyses.length} most recent matching analyses.
          </p>
        </>
      )}
    </>
  )
}
