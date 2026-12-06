import { useCallback, useEffect, useState } from 'react'
import {
  BookOpen,
  ListChecks,
  Send,
  Users,
  Youtube,
} from 'lucide-react'
import { clsx } from 'clsx'
import {
  fetchAccounts,
  fetchUploads,
  fetchYouTubeConfig,
  subscribePublishingEvents,
} from '../../api/publishingClient'
import type { Job } from '../../types/domain'
import type {
  ConnectedAccount,
  PublishJob,
  QuotaSummary,
  YouTubeOAuthConfig,
} from '../../types/publishing'
import AccountsManager from './AccountsManager'
import UploadComposer from './UploadComposer'
import UploadQueuePanel from './UploadQueuePanel'
import YouTubeSetupWizard from './YouTubeSetupWizard'

export type PublishingTab = 'compose' | 'accounts' | 'queue' | 'setup'

interface PublishingHubProps {
  jobs: Job[]
  search?: string
}

function parseTabFromSearch(search: string): PublishingTab | null {
  const params = new URLSearchParams(search)
  const tab = params.get('tab')
  if (
    tab === 'compose' ||
    tab === 'accounts' ||
    tab === 'queue' ||
    tab === 'setup'
  ) {
    return tab
  }
  return null
}

export default function PublishingHub({
  jobs,
  search = '',
}: PublishingHubProps) {
  const [activeTab, setActiveTab] = useState<PublishingTab>(
    () => parseTabFromSearch(search) ?? 'compose',
  )
  const [config, setConfig] = useState<YouTubeOAuthConfig | null>(null)
  const [accounts, setAccounts] = useState<ConnectedAccount[]>([])
  const [uploads, setUploads] = useState<PublishJob[]>([])
  const [quota, setQuota] = useState<QuotaSummary>({
    date_utc: '',
    used_units: 0,
    daily_limit: 10000,
    remaining_units: 10000,
    estimated_uploads_left: 6,
  })
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const requested = parseTabFromSearch(search)
    if (requested) setActiveTab(requested)
  }, [search])

  const loadAll = useCallback(async () => {
    try {
      const [cfg, accs, ups] = await Promise.all([
        fetchYouTubeConfig(),
        fetchAccounts(),
        fetchUploads(),
      ])
      setConfig(cfg)
      setAccounts(accs)
      setUploads(ups.uploads)
      setQuota(ups.quota)
      setError(null)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Erro ao carregar dados de publicação',
      )
    }
  }, [])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  useEffect(() => {
    const unsub = subscribePublishingEvents({
      onSnapshot: (data) => {
        setUploads(data.uploads)
        setQuota(data.quota)
      },
      onUploadUpdate: (data) => {
        setQuota(data.quota)
        setUploads((prev) => {
          const idx = prev.findIndex(
            (u) => u.publish_id === data.upload.publish_id,
          )
          if (idx === -1) return [data.upload, ...prev]
          const next = [...prev]
          next[idx] = data.upload
          return next
        })
      },
    })
    return unsub
  }, [])

  const refreshAccounts = useCallback(async () => {
    const list = await fetchAccounts()
    setAccounts(list)
  }, [])

  const quotaPct = Math.min(
    100,
    Math.round((quota.used_units / Math.max(1, quota.daily_limit)) * 100),
  )

  const tabs: Array<{
    id: PublishingTab
    label: string
    icon: typeof Send
  }> = [
    { id: 'compose', label: 'Publicar', icon: Send },
    { id: 'accounts', label: `Contas (${accounts.length})`, icon: Users },
    { id: 'queue', label: `Fila & Histórico (${uploads.length})`, icon: ListChecks },
    { id: 'setup', label: 'Guia de Configuração', icon: BookOpen },
  ]

  return (
    <div className="space-y-6">
      {/* Platform selector + Daily Quota Bar */}
      <div className="panel p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="px-3.5 py-2 rounded-xl bg-red-500/15 border border-red-500/40 text-red-300 text-xs font-mono font-bold inline-flex items-center gap-2">
            <Youtube className="w-4 h-4 text-red-400" />
            <span>YouTube Data API v3</span>
          </div>
          <div className="px-3.5 py-2 rounded-xl bg-void-800/60 border border-void-700 text-void-500 text-xs font-mono inline-flex items-center gap-2">
            <span>TikTok</span>
            <span className="px-1.5 py-0.5 rounded bg-void-700 text-[10px] text-void-300">
              PRÓXIMO MVP
            </span>
          </div>
        </div>

        <div className="w-full sm:w-72 space-y-1.5">
          <div className="flex items-center justify-between text-[11px] font-mono">
            <span className="text-void-400">Cota Diária Estimada (UTC)</span>
            <span className="text-cyber-400">
              {quota.used_units.toLocaleString()} /{' '}
              {quota.daily_limit.toLocaleString()} (~{quota.estimated_uploads_left}{' '}
              envios)
            </span>
          </div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${quotaPct}%` }} />
          </div>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 text-xs font-mono">
          {error}
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2">
        {tabs.map((tab) => {
          const Icon = tab.icon
          const active = activeTab === tab.id
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={clsx(
                'px-4 py-2.5 rounded-xl text-xs font-mono font-semibold inline-flex items-center gap-2 border transition-all',
                active
                  ? 'bg-cyber-500/20 text-cyber-400 border-cyber-500/40'
                  : 'bg-void-900/70 text-void-400 border-void-700 hover:text-void-200',
              )}
            >
              <Icon className="w-4 h-4" />
              <span>{tab.label}</span>
            </button>
          )
        })}
      </div>

      {activeTab === 'compose' && (
        <UploadComposer
          jobs={jobs}
          accounts={accounts}
          onUploadQueued={() => setActiveTab('queue')}
          onOpenAccounts={() => setActiveTab('accounts')}
        />
      )}

      {activeTab === 'accounts' && (
        <AccountsManager
          accounts={accounts}
          isConfigured={Boolean(config?.has_client_secret)}
          onRefreshAccounts={refreshAccounts}
          onOpenSetup={() => setActiveTab('setup')}
        />
      )}

      {activeTab === 'queue' && <UploadQueuePanel uploads={uploads} />}

      {activeTab === 'setup' && (
        <YouTubeSetupWizard
          config={config}
          onConfigUpdated={(updated) => setConfig(updated)}
          onGoToAccounts={() => setActiveTab('accounts')}
        />
      )}
    </div>
  )
}
