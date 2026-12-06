import { useState } from 'react'
import { ExternalLink, Loader2, Square, Upload, Youtube } from 'lucide-react'
import { clsx } from 'clsx'
import { cancelPublishUpload } from '../../api/publishingClient'
import type { PublishJob, UploadJobStatus } from '../../types/publishing'
import { formatFileSize } from '../../utils/formatters'

interface UploadQueuePanelProps {
  uploads: PublishJob[]
}

const STATUS_BADGE: Record<
  UploadJobStatus,
  { label: string; className: string }
> = {
  queued: {
    label: 'NA FILA',
    className: 'bg-void-800 text-void-300 border-void-600',
  },
  uploading: {
    label: 'ENVIANDO',
    className: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
  },
  processing: {
    label: 'PROCESSANDO',
    className: 'bg-purple-500/15 text-purple-400 border-purple-500/30',
  },
  completed: {
    label: 'CONCLUÍDO',
    className: 'bg-cyber-500/15 text-cyber-400 border-cyber-500/30',
  },
  error: {
    label: 'ERRO',
    className: 'bg-red-500/15 text-red-400 border-red-500/30',
  },
  cancelled: {
    label: 'CANCELADO',
    className: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  },
}

export default function UploadQueuePanel({ uploads }: UploadQueuePanelProps) {
  const [cancelError, setCancelError] = useState<string | null>(null)

  const handleCancel = async (publishId: string) => {
    setCancelError(null)
    try {
      await cancelPublishUpload(publishId)
    } catch (err) {
      setCancelError(
        err instanceof Error ? err.message : 'Erro ao cancelar upload',
      )
    }
  }

  if (uploads.length === 0) {
    return (
      <div className="panel p-10 text-center space-y-2">
        <Upload className="w-8 h-8 text-void-500 mx-auto" />
        <h4 className="text-sm font-bold text-void-200">
          Nenhum envio registrado ainda
        </h4>
        <p className="text-xs text-void-400">
          Envie um clipe do pipeline ou um vídeo local na aba Publicar para
          acompanhar o progresso em tempo real.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {cancelError && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 text-xs font-mono">
          {cancelError}
        </div>
      )}
      {uploads.map((item) => {
        const badge = STATUS_BADGE[item.status] ?? STATUS_BADGE.queued
        const isActive =
          item.status === 'queued' ||
          item.status === 'uploading' ||
          item.status === 'processing'

        return (
          <div
            key={item.publish_id}
            className="panel p-5 space-y-3 border border-void-700/70"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span
                    className={clsx(
                      'px-2.5 py-0.5 rounded-full text-[11px] font-mono border inline-flex items-center gap-1',
                      badge.className,
                    )}
                  >
                    {isActive && <Loader2 className="w-3 h-3 animate-spin" />}
                    <span>{badge.label}</span>
                  </span>
                  <span className="text-xs font-mono text-void-400">
                    {item.channel_title} • {item.privacy_status.toUpperCase()}
                  </span>
                </div>
                <h4 className="font-bold text-void-50 text-sm">{item.title}</h4>
                <p className="text-xs font-mono text-void-500">
                  {item.filename} ({formatFileSize(item.file_size_bytes)})
                </p>
              </div>

              <div className="flex items-center gap-2">
                {isActive && (
                  <button
                    type="button"
                    onClick={() => void handleCancel(item.publish_id)}
                    className="btn-danger py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
                  >
                    <Square className="w-3 h-3" />
                    <span>Cancelar</span>
                  </button>
                )}
                {item.video_url && (
                  <a
                    href={item.video_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
                  >
                    <Youtube className="w-3.5 h-3.5 text-red-400" />
                    <span>Ver Vídeo</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                )}
                {item.studio_url && (
                  <a
                    href={item.studio_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-primary py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
                  >
                    <span>YouTube Studio</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                )}
              </div>
            </div>

            {(item.status === 'uploading' || item.status === 'completed') && (
              <div className="space-y-1">
                <div className="flex justify-between text-[11px] font-mono text-void-400">
                  <span>
                    {formatFileSize(item.bytes_uploaded)} /{' '}
                    {formatFileSize(item.file_size_bytes)}
                  </span>
                  <span className="text-cyber-400">
                    {item.progress_percent.toFixed(1)}%
                  </span>
                </div>
                <div className="progress-track">
                  <div
                    className="progress-fill"
                    style={{ width: `${item.progress_percent}%` }}
                  />
                </div>
              </div>
            )}

            {item.error && (
              <p className="text-xs font-mono text-red-400 bg-red-500/10 border border-red-500/30 rounded-lg px-3 py-2">
                {item.error}
              </p>
            )}
          </div>
        )
      })}
    </div>
  )
}
