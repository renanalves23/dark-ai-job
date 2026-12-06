import type {
  ChannelDefaults,
  ConnectedAccount,
  LocalUploadFormPayload,
  PublishJob,
  PublishingStatus,
  QuotaSummary,
  UploadFromClipPayload,
  YouTubeOAuthConfig,
} from '../types/publishing'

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

export async function fetchPublishingStatus(): Promise<PublishingStatus> {
  return requestJson<PublishingStatus>('/api/publishing/status')
}

export async function fetchYouTubeConfig(): Promise<YouTubeOAuthConfig> {
  return requestJson<YouTubeOAuthConfig>('/api/publishing/config/youtube')
}

export async function saveYouTubeConfig(payload: {
  client_id: string
  client_secret?: string
  redirect_uri?: string
}): Promise<YouTubeOAuthConfig> {
  return requestJson<YouTubeOAuthConfig>('/api/publishing/config/youtube', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export async function importYouTubeClientSecretFile(
  file: File,
): Promise<YouTubeOAuthConfig> {
  const form = new FormData()
  form.append('file', file)
  return requestJson<YouTubeOAuthConfig>(
    '/api/publishing/config/youtube/import-json',
    {
      method: 'POST',
      body: form,
    },
  )
}

export async function startYouTubeOAuth(): Promise<{
  auth_url: string
  state: string
}> {
  return requestJson<{ auth_url: string; state: string }>(
    '/api/publishing/youtube/oauth/start',
    { method: 'POST' },
  )
}

export async function fetchAccounts(): Promise<ConnectedAccount[]> {
  const res = await requestJson<{ accounts: ConnectedAccount[] }>(
    '/api/publishing/accounts',
  )
  return res.accounts
}

export async function updateAccount(
  accountId: string,
  payload: { is_default?: boolean; defaults?: ChannelDefaults },
): Promise<ConnectedAccount> {
  return requestJson<ConnectedAccount>(
    `/api/publishing/accounts/${encodeURIComponent(accountId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
}

export async function deleteAccount(accountId: string): Promise<void> {
  await requestJson<{ deleted: boolean }>(
    `/api/publishing/accounts/${encodeURIComponent(accountId)}`,
    { method: 'DELETE' },
  )
}

export async function fetchUploads(): Promise<{
  uploads: PublishJob[]
  quota: QuotaSummary
}> {
  return requestJson<{ uploads: PublishJob[]; quota: QuotaSummary }>(
    '/api/publishing/uploads',
  )
}

export async function enqueueClipUpload(
  payload: UploadFromClipPayload,
): Promise<PublishJob> {
  return requestJson<PublishJob>('/api/publishing/uploads/from-clip', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function enqueueLocalFileUpload(
  payload: LocalUploadFormPayload,
  onTransferProgress?: (percent: number) => void,
): Promise<PublishJob> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/publishing/uploads/file')

    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && onTransferProgress) {
        onTransferProgress(Math.round((ev.loaded / ev.total) * 100))
      }
    }

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as PublishJob)
        } catch {
          reject(new Error('Resposta inválida do servidor'))
        }
      } else {
        try {
          const parsed = JSON.parse(xhr.responseText) as { detail?: string }
          reject(new Error(parsed.detail || `Erro no upload (${xhr.status})`))
        } catch {
          reject(new Error(`Erro no upload (${xhr.status})`))
        }
      }
    }

    xhr.onerror = () => reject(new Error('Erro de rede ao enviar arquivo'))

    const formData = new FormData()
    formData.append('file', payload.file)
    if (payload.thumbnail) {
      formData.append('thumbnail', payload.thumbnail)
    }
    const metadata = {
      account_id: payload.account_id ?? null,
      title: payload.title ?? null,
      description: payload.description ?? null,
      tags: payload.tags ?? [],
      category_id: payload.category_id ?? null,
      privacy_status: payload.privacy_status ?? null,
      publish_at: payload.publish_at ?? null,
      made_for_kids: payload.made_for_kids ?? null,
      default_language: payload.default_language ?? null,
      duration_seconds: payload.duration_seconds ?? null,
    }
    formData.append('metadata', JSON.stringify(metadata))
    xhr.send(formData)
  })
}

export async function cancelPublishUpload(
  publishId: string,
): Promise<PublishJob> {
  return requestJson<PublishJob>(
    `/api/publishing/uploads/${encodeURIComponent(publishId)}/cancel`,
    { method: 'POST' },
  )
}

export function subscribePublishingEvents(handlers: {
  onSnapshot: (data: { uploads: PublishJob[]; quota: QuotaSummary }) => void
  onUploadUpdate: (data: { upload: PublishJob; quota: QuotaSummary }) => void
}): () => void {
  const es = new EventSource('/api/publishing/events')

  es.addEventListener('snapshot', (ev) => {
    try {
      const data = JSON.parse((ev as MessageEvent<string>).data) as {
        uploads: PublishJob[]
        quota: QuotaSummary
      }
      handlers.onSnapshot(data)
    } catch {
      // ignore malformed SSE payload
    }
  })

  es.addEventListener('upload_update', (ev) => {
    try {
      const data = JSON.parse((ev as MessageEvent<string>).data) as {
        upload: PublishJob
        quota: QuotaSummary
      }
      handlers.onUploadUpdate(data)
    } catch {
      // ignore malformed SSE payload
    }
  })

  return () => {
    es.close()
  }
}
