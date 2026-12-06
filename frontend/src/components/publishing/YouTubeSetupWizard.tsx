import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  FileJson,
  KeyRound,
  Upload,
} from 'lucide-react'
import { clsx } from 'clsx'
import {
  importYouTubeClientSecretFile,
  saveYouTubeConfig,
} from '../../api/publishingClient'
import type { YouTubeOAuthConfig } from '../../types/publishing'

interface YouTubeSetupWizardProps {
  config: YouTubeOAuthConfig | null
  onConfigUpdated: (cfg: YouTubeOAuthConfig) => void
  onGoToAccounts: () => void
}

const SOURCE_BADGES: Record<
  YouTubeOAuthConfig['source'],
  { label: string; className: string }
> = {
  env: {
    label: 'Configurado via .env',
    className: 'bg-cyber-500/15 text-cyber-400 border-cyber-500/30',
  },
  platform: {
    label: 'Salvo na Plataforma',
    className: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
  },
  unconfigured: {
    label: 'Não Configurado',
    className: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  },
}

const DEFAULT_REDIRECT_URI =
  'http://localhost:8000/api/publishing/youtube/oauth/callback'

export default function YouTubeSetupWizard({
  config,
  onConfigUpdated,
  onGoToAccounts,
}: YouTubeSetupWizardProps) {
  const [clientId, setClientId] = useState('')
  const [clientSecret, setClientSecret] = useState('')
  const [redirectUri, setRedirectUri] = useState(
    config?.redirect_uri || DEFAULT_REDIRECT_URI,
  )

  useEffect(() => {
    if (config?.redirect_uri) {
      setRedirectUri(config.redirect_uri)
    }
  }, [config?.redirect_uri])
  const [copiedUri, setCopiedUri] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)

  const links = config?.setup_links ?? {
    console_home: 'https://console.cloud.google.com/projectcreate',
    youtube_api:
      'https://console.cloud.google.com/apis/library/youtube.googleapis.com',
    oauth_consent: 'https://console.cloud.google.com/apis/credentials/consent',
    credentials: 'https://console.cloud.google.com/apis/credentials',
  }

  const effectiveRedirectUri = config?.redirect_uri || DEFAULT_REDIRECT_URI
  const sourceBadge =
    SOURCE_BADGES[config?.source ?? 'unconfigured'] ??
    SOURCE_BADGES.unconfigured

  const copyRedirectUri = async () => {
    await navigator.clipboard.writeText(effectiveRedirectUri)
    setCopiedUri(true)
    window.setTimeout(() => setCopiedUri(false), 1800)
  }

  const handleJsonFile = async (file: File) => {
    setError(null)
    setSuccessMsg(null)
    setSaving(true)
    try {
      const updated = await importYouTubeClientSecretFile(file)
      onConfigUpdated(updated)
      setSuccessMsg(
        'Arquivo client_secret.json importado com sucesso! Agora você já pode conectar suas contas.',
      )
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Falha ao importar JSON OAuth',
      )
    } finally {
      setSaving(false)
    }
  }

  const handleManualSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSuccessMsg(null)
    if (!clientId.trim()) {
      setError('Informe o Client ID do Google Cloud.')
      return
    }
    setSaving(true)
    try {
      const updated = await saveYouTubeConfig({
        client_id: clientId.trim(),
        client_secret: clientSecret.trim() || undefined,
        redirect_uri: redirectUri.trim() || effectiveRedirectUri,
      })
      onConfigUpdated(updated)
      setClientSecret('')
      setSuccessMsg('Credenciais salvas com segurança na plataforma.')
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Erro ao salvar credenciais',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Status Banner */}
      <div className="panel p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-xl bg-cyber-500/10 border border-cyber-500/30">
            <KeyRound className="w-5 h-5 text-cyber-400" />
          </div>
          <div>
            <h3 className="text-base font-bold text-void-50">
              Credencial OAuth do YouTube (Configuração Única)
            </h3>
            <p className="text-xs text-void-400 font-mono">
              {config?.client_id_masked
                ? `Client ID ativo: ${config.client_id_masked}`
                : 'Um único app OAuth permite conectar quantos canais você quiser.'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <span
            className={clsx(
              'px-3 py-1 rounded-full text-xs font-mono border',
              sourceBadge.className,
            )}
          >
            {sourceBadge.label}
          </span>
          {config?.has_client_secret && (
            <button
              type="button"
              onClick={onGoToAccounts}
              className="btn-primary py-2 px-4 text-xs"
            >
              Conectar Canal Agora →
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 text-xs font-mono">
          {error}
        </div>
      )}
      {successMsg && (
        <div className="p-3.5 rounded-xl bg-cyber-500/10 border border-cyber-500/40 text-cyber-300 text-xs font-mono flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Step-by-Step Guide */}
      <div className="panel p-6 space-y-5">
        <div>
          <h4 className="text-sm font-bold text-void-50 uppercase tracking-wider">
            Passo a Passo no Google Cloud (100% Gratuito)
          </h4>
          <p className="text-xs text-void-400 mt-1">
            Siga os 4 links diretos abaixo. Depois de baixar o JSON, basta
            arrastá-lo para a área de importação ao lado.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-4 rounded-xl bg-void-800/50 border border-void-700 space-y-2">
            <span className="text-[11px] font-mono text-cyber-400">
              PASSO 1 • PROJETO
            </span>
            <h5 className="text-sm font-bold text-void-100">
              Criar Projeto no Google Cloud
            </h5>
            <p className="text-xs text-void-400">
              Crie um projeto (ex: Cuts Maker AI) para hospedar sua cota
              gratuita de 10.000 unidades/dia.
            </p>
            <a
              href={links.console_home}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-mono text-cyber-400 hover:underline pt-1"
            >
              <span>Abrir Criação de Projeto</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>

          <div className="p-4 rounded-xl bg-void-800/50 border border-void-700 space-y-2">
            <span className="text-[11px] font-mono text-cyber-400">
              PASSO 2 • API
            </span>
            <h5 className="text-sm font-bold text-void-100">
              Ativar YouTube Data API v3
            </h5>
            <p className="text-xs text-void-400">
              Confirme o projeto selecionado no topo da página e clique em{' '}
              <strong className="text-void-200">Enable / Ativar</strong>.
            </p>
            <a
              href={links.youtube_api}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-mono text-cyber-400 hover:underline pt-1"
            >
              <span>Abrir YouTube Data API v3</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>

          <div className="p-4 rounded-xl bg-void-800/50 border border-void-700 space-y-2">
            <span className="text-[11px] font-mono text-cyber-400">
              PASSO 3 • TELA OAUTH &amp; CONTAS DE TESTE
            </span>
            <h5 className="text-sm font-bold text-void-100">
              Configurar Consentimento + Test Users
            </h5>
            <p className="text-xs text-void-400">
              Escolha <strong className="text-void-200">External</strong>,
              adicione os escopos{' '}
              <code className="text-cyber-400">youtube.upload</code>,{' '}
              <code className="text-cyber-400">youtube.readonly</code> e{' '}
              <code className="text-cyber-400">youtube.force-ssl</code>, e
              adicione os e-mails dos seus canais em{' '}
              <strong className="text-void-200">Test users</strong>.
            </p>
            <a
              href={links.oauth_consent}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-mono text-cyber-400 hover:underline pt-1"
            >
              <span>Abrir OAuth Consent Screen</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>

          <div className="p-4 rounded-xl bg-void-800/50 border border-void-700 space-y-2">
            <span className="text-[11px] font-mono text-cyber-400">
              PASSO 4 • CLIENT ID (WEB)
            </span>
            <h5 className="text-sm font-bold text-void-100">
              Criar Web Application &amp; Baixar JSON
            </h5>
            <p className="text-xs text-void-400">
              Em Credentials → Create Credentials → OAuth Client ID →{' '}
              <strong className="text-void-200">Web application</strong>. Cole o
              Redirect URI exato abaixo e baixe o JSON:
            </p>
            <div className="flex items-center gap-2 bg-void-950/80 border border-void-700 rounded-lg px-2.5 py-1.5">
              <code className="text-[11px] font-mono text-cyber-300 truncate flex-1">
                {effectiveRedirectUri}
              </code>
              <button
                type="button"
                onClick={() => void copyRedirectUri()}
                className="p-1 rounded bg-void-800 hover:bg-void-700 text-void-200"
                title="Copiar Redirect URI"
              >
                {copiedUri ? (
                  <Check className="w-3.5 h-3.5 text-cyber-400" />
                ) : (
                  <Copy className="w-3.5 h-3.5" />
                )}
              </button>
            </div>
            <a
              href={links.credentials}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-mono text-cyber-400 hover:underline pt-1"
            >
              <span>Abrir Credentials &amp; Baixar JSON</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </div>
        </div>
      </div>

      {/* Import JSON or Manual Form */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="panel p-6 space-y-4">
          <div className="flex items-center gap-2">
            <FileJson className="w-5 h-5 text-cyber-400" />
            <h4 className="text-sm font-bold text-void-50">
              Importar client_secret.json (Recomendado)
            </h4>
          </div>
          <label
            onDragOver={(e) => {
              e.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragOver(false)
              const file = e.dataTransfer.files?.[0]
              if (file) void handleJsonFile(file)
            }}
            className={clsx(
              'flex flex-col items-center justify-center p-8 rounded-xl border-2 border-dashed cursor-pointer transition-all text-center gap-2',
              dragOver
                ? 'border-cyber-400 bg-cyber-500/10'
                : 'border-void-600 bg-void-800/30 hover:border-cyber-500/50',
            )}
          >
            <Upload className="w-8 h-8 text-cyber-400" />
            <span className="text-sm font-medium text-void-100">
              {saving
                ? 'Importando...'
                : 'Arraste o client_secret_*.json aqui ou clique para selecionar'}
            </span>
            <span className="text-xs text-void-400 font-mono">
              Suporta formato Web Application e Desktop/Installed
            </span>
            <input
              type="file"
              accept=".json,application/json"
              className="hidden"
              disabled={saving}
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) void handleJsonFile(file)
              }}
            />
          </label>
        </div>

        <form onSubmit={(e) => void handleManualSave(e)} className="panel p-6 space-y-3">
          <h4 className="text-sm font-bold text-void-50">
            Ou Preencher Manualmente (Opcional se usar .env)
          </h4>
          <div>
            <label className="block text-xs font-mono text-void-400 mb-1">
              YOUTUBE_CLIENT_ID
            </label>
            <input
              type="text"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              placeholder="123456-abc.apps.googleusercontent.com"
              className="input-field py-2 text-xs font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-mono text-void-400 mb-1">
              YOUTUBE_CLIENT_SECRET
            </label>
            <input
              type="password"
              value={clientSecret}
              onChange={(e) => setClientSecret(e.target.value)}
              placeholder="GOCSPX-..."
              className="input-field py-2 text-xs font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-mono text-void-400 mb-1">
              Redirect URI
            </label>
            <input
              type="text"
              value={redirectUri}
              onChange={(e) => setRedirectUri(e.target.value)}
              className="input-field py-2 text-xs font-mono"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="btn-primary py-2.5 px-4 text-xs w-full"
          >
            {saving ? 'Salvando...' : 'Salvar Credenciais na Plataforma'}
          </button>
        </form>
      </div>

      {/* Testing mode & quota note */}
      <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-start gap-3 text-xs text-amber-200">
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-bold">Sobre Modo Testing &amp; Cota Diária:</p>
          <p className="text-amber-200/80">
            Apps novos no Google Cloud em modo <strong>Testing</strong> funcionam
            na hora para até 100 contas de teste, porém o YouTube força vídeos
            enviados via API a ficarem como <strong>private</strong> até você
            publicar/verificar o app no Google Cloud (você pode agendar{' '}
            <code>publishAt</code> ou alterar para público no YouTube Studio).
            Cada upload consome <strong>1.600 unidades</strong> da cota gratuita
            de <strong>10.000/dia</strong> (~6 envios/dia por projeto).
          </p>
        </div>
      </div>
    </div>
  )
}
