import { useEffect, useState } from 'react'
import { Send, X, Youtube } from 'lucide-react'
import {
  enqueueClipUpload,
  fetchAccounts,
} from '../../api/publishingClient'
import type { RenderedClip } from '../../types/domain'
import type { ConnectedAccount, PrivacyStatus } from '../../types/publishing'

interface QuickPublishModalProps {
  jobId: string
  clip: RenderedClip
  onClose: () => void
  onSuccessGoToQueue: () => void
  onGoToAccounts: () => void
}

export default function QuickPublishModal({
  jobId,
  clip,
  onClose,
  onSuccessGoToQueue,
  onGoToAccounts,
}: QuickPublishModalProps) {
  const [accounts, setAccounts] = useState<ConnectedAccount[]>([])
  const [loadingAccounts, setLoadingAccounts] = useState(true)
  const [accountId, setAccountId] = useState('')
  const initialTitle = clip.youtube_title || clip.title
  const baseDescription = clip.description || clip.reason
  const initialDescription = clip.parent_clip_name
    ? `${baseDescription}\n\nCorte completo: ${clip.parent_clip_name}`.trim()
    : baseDescription

  const [title, setTitle] = useState(initialTitle)
  const [description, setDescription] = useState(initialDescription)
  const [privacy, setPrivacy] = useState<PrivacyStatus>('private')
  const [includeSubtitles, setIncludeSubtitles] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let mounted = true
    fetchAccounts()
      .then((list) => {
        if (!mounted) return
        setAccounts(list)
        const def = list.find((a) => a.is_default) ?? list[0]
        if (def) {
          setAccountId(def.account_id)
          setPrivacy(def.defaults.privacy_status)
        }
      })
      .catch((err) => {
        if (mounted) {
          setError(
            err instanceof Error ? err.message : 'Erro ao carregar contas',
          )
        }
      })
      .finally(() => {
        if (mounted) setLoadingAccounts(false)
      })
    return () => {
      mounted = false
    }
  }, [])

  const handlePublish = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!accountId) return
    setError(null)
    setSubmitting(true)
    try {
      await enqueueClipUpload({
        job_id: jobId,
        clip_name: clip.name,
        account_id: accountId,
        title: title.trim() || clip.title,
        description,
        privacy_status: privacy,
        include_subtitles: includeSubtitles,
      })
      onClose()
      onSuccessGoToQueue()
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Erro ao enfileirar publicação',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-void-950/90 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="panel w-full max-w-lg overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="p-4 border-b border-void-700/50 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-red-500/15 border border-red-500/30">
              <Youtube className="w-4 h-4 text-red-400" />
            </div>
            <div>
              <h3 className="font-bold text-void-50 text-sm">
                Publicação Rápida no YouTube{' '}
                {clip.cut_format === 'short' ? '(Short 9:16)' : '(Vídeo Corte 16:9)'}
              </h3>
              <p className="text-[11px] font-mono text-void-400">{clip.name}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl bg-void-800 hover:bg-void-700 text-void-300"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={(e) => void handlePublish(e)} className="p-5 space-y-4">
          {error && (
            <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 text-xs font-mono">
              {error}
            </div>
          )}

          {loadingAccounts ? (
            <p className="text-xs font-mono text-void-400">
              Carregando canais conectados...
            </p>
          ) : accounts.length === 0 ? (
            <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 space-y-3 text-xs text-amber-200">
              <p>Nenhuma conta do YouTube conectada ainda.</p>
              <button
                type="button"
                onClick={() => {
                  onClose()
                  onGoToAccounts()
                }}
                className="btn-primary py-2 px-4 text-xs"
              >
                Conectar Conta em /publishing
              </button>
            </div>
          ) : (
            <>
              <div>
                <label className="block text-xs font-mono text-void-400 mb-1">
                  Canal
                </label>
                <select
                  value={accountId}
                  onChange={(e) => setAccountId(e.target.value)}
                  className="input-field py-2 text-xs"
                >
                  {accounts.map((acc) => (
                    <option key={acc.account_id} value={acc.account_id}>
                      {acc.channel_title}
                      {acc.is_default ? ' (Padrão)' : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-mono text-void-400 mb-1">
                  Título
                </label>
                <input
                  type="text"
                  maxLength={100}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="input-field py-2 text-xs"
                />
              </div>

              <div>
                <label className="block text-xs font-mono text-void-400 mb-1">
                  Descrição
                </label>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="input-field py-2 text-xs"
                />
              </div>

              <div className="grid grid-cols-2 gap-3 items-center">
                <div>
                  <label className="block text-xs font-mono text-void-400 mb-1">
                    Privacidade
                  </label>
                  <select
                    value={privacy}
                    onChange={(e) => setPrivacy(e.target.value as PrivacyStatus)}
                    className="input-field py-2 text-xs"
                  >
                    <option value="private">Private</option>
                    <option value="unlisted">Unlisted</option>
                    <option value="public">Public</option>
                  </select>
                </div>

                <label className="inline-flex items-center gap-2 text-xs text-void-300 cursor-pointer pt-4">
                  <input
                    type="checkbox"
                    checked={includeSubtitles}
                    onChange={(e) => setIncludeSubtitles(e.target.checked)}
                  />
                  <span>Enviar .srt</span>
                </label>
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-void-700/50">
                <button
                  type="button"
                  onClick={onClose}
                  className="btn-secondary py-2 px-4 text-xs"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="btn-primary py-2 px-5 text-xs inline-flex items-center gap-1.5"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>{submitting ? 'Enviando...' : 'Publicar Agora'}</span>
                </button>
              </div>
            </>
          )}
        </form>
      </div>
    </div>
  )
}
