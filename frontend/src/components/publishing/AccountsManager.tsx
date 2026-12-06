import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  Plus,
  Settings2,
  Star,
  Trash2,
  Youtube,
} from 'lucide-react'
import {
  deleteAccount,
  startYouTubeOAuth,
  updateAccount,
} from '../../api/publishingClient'
import type {
  ChannelDefaults,
  ConnectedAccount,
  PrivacyStatus,
} from '../../types/publishing'

interface AccountsManagerProps {
  accounts: ConnectedAccount[]
  isConfigured: boolean
  onRefreshAccounts: () => Promise<void>
  onOpenSetup: () => void
}

export default function AccountsManager({
  accounts,
  isConfigured,
  onRefreshAccounts,
  onOpenSetup,
}: AccountsManagerProps) {
  const [connecting, setConnecting] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [draftDefaults, setDraftDefaults] = useState<ChannelDefaults | null>(
    null,
  )
  const [tagsInput, setTagsInput] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    const allowedOrigins = new Set([
      window.location.origin,
      'http://localhost:8000',
      'http://127.0.0.1:8000',
      'http://localhost:3000',
      'http://127.0.0.1:3000',
    ])
    const onMessage = (event: MessageEvent) => {
      if (!allowedOrigins.has(event.origin)) return
      const data = event.data as
        | { type?: string; ok?: boolean; error?: string; account?: ConnectedAccount }
        | undefined
      if (!data || data.type !== 'youtube_oauth_complete') return
      setConnecting(false)
      if (data.ok) {
        setNotice(
          `Canal "${data.account?.channel_title ?? 'YouTube'}" conectado com sucesso!`,
        )
        void onRefreshAccounts()
      } else {
        setError(data.error || 'Falha ao conectar conta do YouTube.')
      }
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [onRefreshAccounts])

  const handleConnect = async () => {
    setError(null)
    setNotice(null)
    setConnecting(true)
    try {
      const { auth_url } = await startYouTubeOAuth()
      const popup = window.open(
        auth_url,
        'youtube_oauth_popup',
        'width=560,height=720,menubar=no,toolbar=no',
      )
      if (!popup) {
        window.location.href = auth_url
      }
    } catch (err) {
      setConnecting(false)
      setError(
        err instanceof Error ? err.message : 'Erro ao iniciar autenticação OAuth',
      )
    }
  }

  const startEditing = (acc: ConnectedAccount) => {
    setEditingId(acc.account_id)
    setDraftDefaults({ ...acc.defaults })
    setTagsInput(acc.defaults.default_tags.join(', '))
  }

  const saveDefaults = async (accountId: string) => {
    if (!draftDefaults) return
    setError(null)
    const parsedTags = tagsInput
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)
    try {
      await updateAccount(accountId, {
        defaults: { ...draftDefaults, default_tags: parsedTags },
      })
      setEditingId(null)
      setDraftDefaults(null)
      setNotice('Padrões do canal atualizados.')
      await onRefreshAccounts()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao salvar padrões')
    }
  }

  const handleSetDefault = async (accountId: string) => {
    setError(null)
    try {
      await updateAccount(accountId, { is_default: true })
      await onRefreshAccounts()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao definir padrão')
    }
  }

  const handleDisconnect = async (accountId: string, title: string) => {
    setError(null)
    try {
      await deleteAccount(accountId)
      setNotice(`Canal "${title}" desconectado.`)
      await onRefreshAccounts()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao desconectar conta')
    }
  }

  return (
    <div className="space-y-6">
      <div className="panel p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-base font-bold text-void-50">
            Canais do YouTube Conectados ({accounts.length})
          </h3>
          <p className="text-xs text-void-400">
            Conecte múltiplas contas ou Brand Accounts usando o mesmo app OAuth.
            Tokens são renovados automaticamente.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {!isConfigured && (
            <button
              type="button"
              onClick={onOpenSetup}
              className="btn-secondary py-2 px-4 text-xs"
            >
              Configurar Credenciais OAuth
            </button>
          )}
          <button
            type="button"
            disabled={!isConfigured || connecting}
            onClick={() => void handleConnect()}
            className="btn-primary py-2.5 px-4 text-xs inline-flex items-center gap-2 disabled:opacity-50"
          >
            <Plus className="w-4 h-4" />
            <span>
              {connecting ? 'Aguardando Google...' : 'Conectar Conta do YouTube'}
            </span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 text-xs font-mono">
          {error}
        </div>
      )}
      {notice && (
        <div className="p-3.5 rounded-xl bg-cyber-500/10 border border-cyber-500/40 text-cyber-300 text-xs font-mono flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {accounts.length === 0 ? (
        <div className="panel p-10 text-center space-y-3">
          <Youtube className="w-10 h-10 text-void-500 mx-auto" />
          <h4 className="text-sm font-bold text-void-200">
            Nenhuma conta do YouTube conectada ainda
          </h4>
          <p className="text-xs text-void-400 max-w-md mx-auto">
            {isConfigured
              ? 'Clique em "Conectar Conta do YouTube" acima para autenticar seu primeiro canal em 1 clique.'
              : 'Importe seu client_secret.json na aba "Guia de Configuração" e depois conecte quantos canais quiser.'}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {accounts.map((acc) => {
            const isEditing = editingId === acc.account_id && draftDefaults !== null
            return (
              <div
                key={acc.account_id}
                className="panel p-5 space-y-4 border border-void-700/70"
              >
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3.5">
                    {acc.thumbnail_url ? (
                      <img
                        src={acc.thumbnail_url}
                        alt={acc.channel_title}
                        className="w-11 h-11 rounded-full border border-void-600 object-cover"
                      />
                    ) : (
                      <div className="w-11 h-11 rounded-full bg-red-500/15 border border-red-500/30 flex items-center justify-center">
                        <Youtube className="w-5 h-5 text-red-400" />
                      </div>
                    )}
                    <div>
                      <div className="flex items-center gap-2">
                        <h4 className="font-bold text-void-50 text-sm">
                          {acc.channel_title}
                        </h4>
                        {acc.is_default && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-cyber-500/15 text-cyber-400 border border-cyber-500/30">
                            PADRÃO
                          </span>
                        )}
                      </div>
                      <p className="text-xs font-mono text-void-400">
                        {acc.channel_handle || acc.channel_id} •{' '}
                        {acc.defaults.privacy_status.toUpperCase()} •{' '}
                        {acc.defaults.default_language}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {!acc.is_default && (
                      <button
                        type="button"
                        onClick={() => void handleSetDefault(acc.account_id)}
                        className="btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
                      >
                        <Star className="w-3.5 h-3.5" />
                        <span>Tornar Padrão</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        isEditing ? setEditingId(null) : startEditing(acc)
                      }
                      className="btn-secondary py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
                    >
                      <Settings2 className="w-3.5 h-3.5" />
                      <span>{isEditing ? 'Fechar' : 'Templates/Padrões'}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void handleDisconnect(acc.account_id, acc.channel_title)
                      }
                      className="btn-danger py-1.5 px-3 text-xs inline-flex items-center gap-1.5"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Desconectar</span>
                    </button>
                  </div>
                </div>

                {isEditing && draftDefaults && (
                  <div className="pt-4 border-t border-void-700/60 grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-mono text-void-400 mb-1">
                        Privacidade Padrão
                      </label>
                      <select
                        value={draftDefaults.privacy_status}
                        onChange={(e) =>
                          setDraftDefaults({
                            ...draftDefaults,
                            privacy_status: e.target.value as PrivacyStatus,
                          })
                        }
                        className="input-field py-2 text-xs"
                      >
                        <option value="private">Private (Privado)</option>
                        <option value="unlisted">Unlisted (Não listado)</option>
                        <option value="public">Public (Público)</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-mono text-void-400 mb-1">
                        Categoria ID (22=People/Blogs, 24=Entertainment, 28=Tech)
                      </label>
                      <input
                        type="text"
                        value={draftDefaults.category_id}
                        onChange={(e) =>
                          setDraftDefaults({
                            ...draftDefaults,
                            category_id: e.target.value,
                          })
                        }
                        className="input-field py-2 text-xs font-mono"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-mono text-void-400 mb-1">
                        Idioma Padrão
                      </label>
                      <input
                        type="text"
                        value={draftDefaults.default_language}
                        onChange={(e) =>
                          setDraftDefaults({
                            ...draftDefaults,
                            default_language: e.target.value,
                          })
                        }
                        className="input-field py-2 text-xs font-mono"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-mono text-void-400 mb-1">
                        Tags Padrão (separadas por vírgula)
                      </label>
                      <input
                        type="text"
                        value={tagsInput}
                        onChange={(e) => setTagsInput(e.target.value)}
                        placeholder="podcast, cortes, ia"
                        className="input-field py-2 text-xs font-mono"
                      />
                    </div>

                    <div className="md:col-span-2">
                      <label className="block text-xs font-mono text-void-400 mb-1">
                        Rodapé Fixo da Descrição
                      </label>
                      <textarea
                        rows={2}
                        value={draftDefaults.description_footer}
                        onChange={(e) =>
                          setDraftDefaults({
                            ...draftDefaults,
                            description_footer: e.target.value,
                          })
                        }
                        placeholder="Inscreva-se no canal! Cortes gerados com Cuts Maker AI."
                        className="input-field py-2 text-xs"
                      />
                    </div>

                    <div className="md:col-span-2 flex flex-wrap items-center justify-between gap-4">
                      <div className="flex flex-wrap items-center gap-6 text-xs text-void-300">
                        <label className="inline-flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={draftDefaults.auto_shorts_tag}
                            onChange={(e) =>
                              setDraftDefaults({
                                ...draftDefaults,
                                auto_shorts_tag: e.target.checked,
                              })
                            }
                          />
                          <span>Auto-tag #shorts (clipes ≤ 60s)</span>
                        </label>
                        <label className="inline-flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={draftDefaults.made_for_kids}
                            onChange={(e) =>
                              setDraftDefaults({
                                ...draftDefaults,
                                made_for_kids: e.target.checked,
                              })
                            }
                          />
                          <span>Conteúdo para crianças (madeForKids)</span>
                        </label>
                      </div>

                      <button
                        type="button"
                        onClick={() => void saveDefaults(acc.account_id)}
                        className="btn-primary py-2 px-5 text-xs"
                      >
                        Salvar Padrões
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
