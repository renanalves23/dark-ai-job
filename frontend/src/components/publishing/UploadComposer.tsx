import { useEffect, useMemo, useState } from 'react'
import { Film, Send, UploadCloud } from 'lucide-react'
import { clsx } from 'clsx'
import {
  enqueueClipUpload,
  enqueueLocalFileUpload,
} from '../../api/publishingClient'
import type { Job, RenderedClip } from '../../types/domain'
import type { ConnectedAccount, PrivacyStatus } from '../../types/publishing'

interface UploadComposerProps {
  jobs: Job[]
  accounts: ConnectedAccount[]
  onUploadQueued: () => void
  onOpenAccounts: () => void
}

interface ClipOption {
  jobId: string
  sourceName: string
  clip: RenderedClip
}

export default function UploadComposer({
  jobs,
  accounts,
  onUploadQueued,
  onOpenAccounts,
}: UploadComposerProps) {
  const clipOptions = useMemo<ClipOption[]>(() => {
    const items: ClipOption[] = []
    for (const job of jobs) {
      for (const clip of job.rendered_clips) {
        if (clip.media_type === 'video') {
          items.push({ jobId: job.job_id, sourceName: job.source_name, clip })
        }
      }
    }
    return items
  }, [jobs])

  const defaultAccount = useMemo(
    () => accounts.find((a) => a.is_default) ?? accounts[0] ?? null,
    [accounts],
  )

  const [sourceMode, setSourceMode] = useState<'clip' | 'local'>(() =>
    clipOptions.length > 0 ? 'clip' : 'local',
  )
  const [selectedClipKey, setSelectedClipKey] = useState<string>(() =>
    clipOptions[0]
      ? `${clipOptions[0].jobId}::${clipOptions[0].clip.name}`
      : '',
  )
  const [localFile, setLocalFile] = useState<File | null>(null)
  const [thumbnailFile, setThumbnailFile] = useState<File | null>(null)
  const [accountId, setAccountId] = useState<string>(
    defaultAccount?.account_id ?? '',
  )
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [tagsText, setTagsText] = useState('')
  const [privacyStatus, setPrivacyStatus] = useState<PrivacyStatus>('private')
  const [publishAt, setPublishAt] = useState('')
  const [categoryId, setCategoryId] = useState('22')
  const [language, setLanguage] = useState('pt-BR')
  const [madeForKids, setMadeForKids] = useState(false)
  const [includeSubtitles, setIncludeSubtitles] = useState(true)
  const [transferPct, setTransferPct] = useState<number | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!accountId && defaultAccount) {
      setAccountId(defaultAccount.account_id)
    }
  }, [accountId, defaultAccount])

  const selectedAccount = useMemo(
    () => accounts.find((a) => a.account_id === accountId) ?? defaultAccount,
    [accounts, accountId, defaultAccount],
  )

  useEffect(() => {
    if (!selectedAccount) return
    setPrivacyStatus(selectedAccount.defaults.privacy_status)
    setCategoryId(selectedAccount.defaults.category_id)
    setLanguage(selectedAccount.defaults.default_language)
    setMadeForKids(selectedAccount.defaults.made_for_kids)
    if (selectedAccount.defaults.default_tags.length > 0 && !tagsText) {
      setTagsText(selectedAccount.defaults.default_tags.join(', '))
    }
  }, [selectedAccount])

  useEffect(() => {
    if (clipOptions.length === 0) return
    const exists = clipOptions.some(
      (c) => `${c.jobId}::${c.clip.name}` === selectedClipKey,
    )
    if (!selectedClipKey || !exists) {
      const first = clipOptions[0]
      setSelectedClipKey(`${first.jobId}::${first.clip.name}`)
      if (!localFile) {
        setSourceMode('clip')
      }
    }
  }, [clipOptions, selectedClipKey, localFile])

  const selectedClipOption = useMemo(
    () =>
      clipOptions.find(
        (c) => `${c.jobId}::${c.clip.name}` === selectedClipKey,
      ) ?? null,
    [clipOptions, selectedClipKey],
  )

  useEffect(() => {
    if (sourceMode === 'clip' && selectedClipOption) {
      setTitle(selectedClipOption.clip.title)
      setDescription(selectedClipOption.clip.reason)
    }
  }, [sourceMode, selectedClipOption])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!selectedAccount) {
      setError('Conecte uma conta do YouTube primeiro.')
      return
    }
    const parsedTags = tagsText
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)
    const isoPublishAt = publishAt
      ? new Date(publishAt).toISOString()
      : undefined

    setSubmitting(true)
    try {
      if (sourceMode === 'clip') {
        if (!selectedClipOption) {
          setError('Selecione um clipe renderizado.')
          return
        }
        await enqueueClipUpload({
          job_id: selectedClipOption.jobId,
          clip_name: selectedClipOption.clip.name,
          account_id: selectedAccount.account_id,
          title: title.trim() || selectedClipOption.clip.title,
          description,
          tags: parsedTags,
          category_id: categoryId,
          privacy_status: isoPublishAt ? 'private' : privacyStatus,
          publish_at: isoPublishAt ?? null,
          made_for_kids: madeForKids,
          default_language: language,
          include_subtitles: includeSubtitles,
        })
      } else {
        if (!localFile) {
          setError('Selecione um arquivo de vídeo local.')
          return
        }
        await enqueueLocalFileUpload(
          {
            file: localFile,
            thumbnail: thumbnailFile,
            account_id: selectedAccount.account_id,
            title: title.trim() || localFile.name.replace(/\.[^/.]+$/, ''),
            description,
            tags: parsedTags,
            category_id: categoryId,
            privacy_status: isoPublishAt ? 'private' : privacyStatus,
            publish_at: isoPublishAt ?? null,
            made_for_kids: madeForKids,
            default_language: language,
          },
          (pct) => setTransferPct(pct),
        )
        setLocalFile(null)
        setThumbnailFile(null)
      }
      onUploadQueued()
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Erro ao enviar vídeo para a fila',
      )
    } finally {
      setSubmitting(false)
      setTransferPct(null)
    }
  }

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="panel p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-bold text-void-50">
            Enviar Vídeo para o YouTube
          </h3>
          <p className="text-xs text-void-400">
            Publique clipes gerados pelo pipeline ou qualquer vídeo do seu
            computador.
          </p>
        </div>

        <div className="flex items-center gap-1 p-1 rounded-xl bg-void-800/70 border border-void-700">
          <button
            type="button"
            onClick={() => setSourceMode('clip')}
            className={clsx(
              'px-3 py-1.5 rounded-lg text-xs font-mono flex items-center gap-1.5 transition-colors',
              sourceMode === 'clip'
                ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30'
                : 'text-void-400 hover:text-void-200',
            )}
          >
            <Film className="w-3.5 h-3.5" />
            <span>Clipes do Pipeline ({clipOptions.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setSourceMode('local')}
            className={clsx(
              'px-3 py-1.5 rounded-lg text-xs font-mono flex items-center gap-1.5 transition-colors',
              sourceMode === 'local'
                ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30'
                : 'text-void-400 hover:text-void-200',
            )}
          >
            <UploadCloud className="w-3.5 h-3.5" />
            <span>Vídeo Avulso</span>
          </button>
        </div>
      </div>

      {accounts.length === 0 && (
        <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-between gap-3 text-xs text-amber-200">
          <span>Você precisa conectar pelo menos 1 conta do YouTube antes de enviar.</span>
          <button
            type="button"
            onClick={onOpenAccounts}
            className="btn-primary py-1.5 px-3 text-xs shrink-0"
          >
            Conectar Conta
          </button>
        </div>
      )}

      {error && (
        <div className="p-3.5 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 text-xs font-mono">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label className="block text-xs font-mono text-void-400 mb-1">
            Canal de Destino
          </label>
          <select
            value={selectedAccount?.account_id ?? ''}
            onChange={(e) => setAccountId(e.target.value)}
            className="input-field py-2.5 text-xs"
            disabled={accounts.length === 0}
          >
            {accounts.map((acc) => (
              <option key={acc.account_id} value={acc.account_id}>
                {acc.channel_title}
                {acc.is_default ? ' (Padrão)' : ''}
              </option>
            ))}
          </select>
        </div>

        {sourceMode === 'clip' ? (
          <div>
            <label className="block text-xs font-mono text-void-400 mb-1">
              Clipe Renderizado
            </label>
            <select
              value={selectedClipKey}
              onChange={(e) => setSelectedClipKey(e.target.value)}
              className="input-field py-2.5 text-xs"
            >
              {clipOptions.length === 0 && (
                <option value="">Nenhum clipe de vídeo disponível</option>
              )}
              {clipOptions.map((item) => {
                const key = `${item.jobId}::${item.clip.name}`
                return (
                  <option key={key} value={key}>
                    [{item.clip.score}/10] {item.clip.title} ({item.clip.duration.toFixed(0)}s)
                  </option>
                )
              })}
            </select>
          </div>
        ) : (
          <div>
            <label className="block text-xs font-mono text-void-400 mb-1">
              Arquivo de Vídeo (.mp4, .mov, .mkv)
            </label>
            <input
              type="file"
              accept="video/*"
              onChange={(e) => {
                const file = e.target.files?.[0] ?? null
                setLocalFile(file)
                if (file && !title) {
                  setTitle(file.name.replace(/\.[^/.]+$/, ''))
                }
              }}
              className="input-field py-2 text-xs"
            />
          </div>
        )}
      </div>

      <div>
        <label className="block text-xs font-mono text-void-400 mb-1">
          Título do Vídeo (máx. 100 caracteres)
        </label>
        <input
          type="text"
          maxLength={100}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Título chamativo do corte..."
          className="input-field py-2.5 text-sm"
        />
      </div>

      <div>
        <label className="block text-xs font-mono text-void-400 mb-1">
          Descrição (rodapé padrão do canal será aplicado automaticamente)
        </label>
        <textarea
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Resumo / contexto do corte..."
          className="input-field py-2.5 text-xs"
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <label className="block text-xs font-mono text-void-400 mb-1">
            Privacidade
          </label>
          <select
            value={publishAt ? 'private' : privacyStatus}
            disabled={Boolean(publishAt)}
            onChange={(e) => setPrivacyStatus(e.target.value as PrivacyStatus)}
            className="input-field py-2 text-xs"
          >
            <option value="private">Private (Privado)</option>
            <option value="unlisted">Unlisted (Não listado)</option>
            <option value="public">Public (Público)</option>
          </select>
        </div>

        <div>
          <label className="block text-xs font-mono text-void-400 mb-1">
            Agendar Publicação (opcional)
          </label>
          <input
            type="datetime-local"
            value={publishAt}
            onChange={(e) => setPublishAt(e.target.value)}
            className="input-field py-2 text-xs font-mono"
          />
        </div>

        <div>
          <label className="block text-xs font-mono text-void-400 mb-1">
            Tags (separadas por vírgula)
          </label>
          <input
            type="text"
            value={tagsText}
            onChange={(e) => setTagsText(e.target.value)}
            placeholder="podcast, cortes"
            className="input-field py-2 text-xs font-mono"
          />
        </div>
      </div>

      {sourceMode === 'local' ? (
        <div>
          <label className="block text-xs font-mono text-void-400 mb-1">
            Thumbnail Customizada (opcional, .jpg/.png)
          </label>
          <input
            type="file"
            accept="image/jpeg,image/png"
            onChange={(e) => setThumbnailFile(e.target.files?.[0] ?? null)}
            className="input-field py-2 text-xs"
          />
        </div>
      ) : (
        <label className="inline-flex items-center gap-2 text-xs text-void-300 cursor-pointer">
          <input
            type="checkbox"
            checked={includeSubtitles}
            onChange={(e) => setIncludeSubtitles(e.target.checked)}
          />
          <span>
            Enviar legendas .srt do clipe para o YouTube (quando disponível)
          </span>
        </label>
      )}

      {transferPct !== null && (
        <div className="space-y-1">
          <div className="flex justify-between text-xs font-mono text-cyber-400">
            <span>Enviando arquivo para fila local...</span>
            <span>{transferPct}%</span>
          </div>
          <div className="progress-track">
            <div
              className="progress-fill"
              style={{ width: `${transferPct}%` }}
            />
          </div>
        </div>
      )}

      <div className="flex justify-end pt-2 border-t border-void-700/50">
        <button
          type="submit"
          disabled={submitting || accounts.length === 0}
          className="btn-primary py-2.5 px-6 text-xs inline-flex items-center gap-2 disabled:opacity-50"
        >
          <Send className="w-4 h-4" />
          <span>{submitting ? 'Enfileirando...' : 'Publicar no YouTube'}</span>
        </button>
      </div>
    </form>
  )
}
