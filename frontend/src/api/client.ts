import type {
  CuratedCut,
  DeriveShortsPayload,
  EditorialProfileSummary,
  HealthResponse,
  Job,
  JobConfig,
  LLMOptionsResponse,
  MediaCategory,
  SourceMediaItem,
} from '../types/domain'

const TERMINAL_OR_PAUSED = new Set([
  'awaiting_review',
  'completed',
  'cancelled',
  'error',
])

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init)
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`
    try {
      const data = (await resp.json()) as { detail?: string }
      if (data.detail) detail = data.detail
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail)
  }
  return (await resp.json()) as T
}

export async function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/api/health')
}

export async function fetchEditorialProfiles(): Promise<{
  default_profile: string
  profiles: EditorialProfileSummary[]
}> {
  return requestJson<{
    default_profile: string
    profiles: EditorialProfileSummary[]
  }>('/api/profiles')
}

export async function fetchLLMOptions(): Promise<LLMOptionsResponse> {
  return requestJson<LLMOptionsResponse>('/api/llm/options')
}

export async function fetchMedia(): Promise<SourceMediaItem[]> {
  const res = await requestJson<{ items: SourceMediaItem[] }>('/api/media')
  return res.items
}

export function uploadMediaFile(
  file: File,
  onProgress?: (percent: number) => void,
): Promise<SourceMediaItem> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/media/upload')

    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && onProgress) {
        onProgress(Math.round((ev.loaded / ev.total) * 100))
      }
    }

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as SourceMediaItem)
        } catch {
          reject(new Error('Invalid upload response'))
        }
      } else {
        try {
          const parsed = JSON.parse(xhr.responseText) as { detail?: string }
          reject(new Error(parsed.detail || `Upload failed (${xhr.status})`))
        } catch {
          reject(new Error(`Upload failed (${xhr.status})`))
        }
      }
    }

    xhr.onerror = () => reject(new Error('Network error while uploading media'))

    const formData = new FormData()
    formData.append('file', file)
    xhr.send(formData)
  })
}

export async function fetchJobs(): Promise<Job[]> {
  const res = await requestJson<{ jobs: Job[] }>('/api/jobs')
  return res.jobs
}

export async function createJob(
  sourceName: string,
  sourceCategory: MediaCategory,
  config: JobConfig,
): Promise<Job> {
  return requestJson<Job>('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      source_name: sourceName,
      source_category: sourceCategory,
      config,
    }),
  })
}

export async function submitCuratedReview(
  jobId: string,
  curatedCuts: CuratedCut[],
  burnSubtitles: boolean,
  padSeconds: number,
): Promise<Job> {
  return requestJson<Job>(`/api/jobs/${encodeURIComponent(jobId)}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      curated_cuts: curatedCuts,
      burn_subtitles: burnSubtitles,
      pad_seconds: padSeconds,
    }),
  })
}

export async function cancelActiveJob(jobId: string): Promise<Job> {
  return requestJson<Job>(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: 'POST',
  })
}

export async function deriveShortsFromClip(
  jobId: string,
  clipName: string,
  payload: DeriveShortsPayload,
): Promise<Job> {
  return requestJson<Job>(
    `/api/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipName)}/derive-shorts`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
}

export function subscribeJobEvents(
  jobId: string,
  onSnapshot: (job: Job) => void,
  onStreamError?: () => void,
): () => void {
  const es = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`)

  es.addEventListener('snapshot', (ev) => {
    try {
      const snapshot = JSON.parse((ev as MessageEvent<string>).data) as Job
      onSnapshot(snapshot)
      if (TERMINAL_OR_PAUSED.has(snapshot.status)) {
        es.close()
      }
    } catch {
      // ignore malformed event
    }
  })

  es.onerror = () => {
    onStreamError?.()
  }

  return () => {
    es.close()
  }
}
