import { useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  Eye,
  Film,
  Layers,
  Play,
  Settings,
  SlidersHorizontal,
  Smartphone,
  Sparkles,
  Square,
  Zap,
} from 'lucide-react'
import { clsx } from 'clsx'
import type {
  EditorialProfileSummary,
  ExecutionMode,
  FramingMode,
  JobConfig,
  JobStatus,
  LLMOptionsResponse,
  LLMProviderName,
  OutputMode,
  SourceMediaItem,
  StageName,
} from '../types/domain'

const FALLBACK_OLLAMA_MODELS = [
  'gemma3:12b',
  'qwen2.5:14b',
  'llama3.1:8b',
  'qwen2.5:7b',
]

const FALLBACK_GEMINI_MODELS = [
  'gemini-2.5-flash',
  'gemini-2.5-pro',
]

const FALLBACK_OPENROUTER_MODELS = [
  'meta-llama/llama-3.3-70b-instruct:free',
  'deepseek/deepseek-chat-v3-0324:free',
  'google/gemini-2.5-flash',
]

const WHISPER_MODELS = [
  { value: './models/medium', label: 'Local Medium (./models/medium)' },
  { value: 'tiny', label: 'Whisper Tiny' },
  { value: 'base', label: 'Whisper Base' },
  { value: 'small', label: 'Whisper Small' },
  { value: 'medium', label: 'Whisper Medium' },
  { value: 'large-v3', label: 'Whisper Large v3' },
]

const STAGE_OPTIONS: { value: StageName; label: string }[] = [
  { value: 'ingest', label: '1. Ingest (Full Run)' },
  { value: 'preprocess', label: '2. Preprocess (16kHz Audio)' },
  { value: 'transcribe', label: '3. Transcribe (Reuse Audio)' },
  { value: 'analyze', label: '4. Analyze (Reuse Cached Transcript)' },
  { value: 'cut', label: '5. Cut Only (Reuse Cached Cuts)' },
]

const OUTPUT_MODE_OPTIONS: {
  value: OutputMode
  label: string
  sublabel: string
}[] = [
  { value: 'video_cut', label: 'Vídeo Corte', sublabel: '16:9 • 5-25m' },
  { value: 'short', label: 'Shorts', sublabel: '9:16 • 30-179s' },
  { value: 'both', label: 'Ambos', sublabel: '16:9 + 9:16' },
]

interface ControlPanelProps {
  activeStatus: JobStatus | null
  config: JobConfig
  profiles: EditorialProfileSummary[]
  llmOptions: LLMOptionsResponse | null
  selectedMedia: SourceMediaItem | null
  onConfigChange: <K extends keyof JobConfig>(key: K, value: JobConfig[K]) => void
  onStart: () => Promise<void>
  onCancel: () => Promise<void>
}

export default function ControlPanel({
  activeStatus,
  config,
  profiles,
  llmOptions,
  selectedMedia,
  onConfigChange,
  onStart,
  onCancel,
}: ControlPanelProps) {
  const [showAdvanced, setShowAdvanced] = useState(true)

  const isBusy = activeStatus === 'queued' || activeStatus === 'running'
  const canStart = Boolean(selectedMedia) && !isBusy

  const setExecutionMode = (mode: ExecutionMode) => {
    onConfigChange('execution_mode', mode)
  }

  const handleProviderChange = (provider: LLMProviderName) => {
    onConfigChange('llm_provider', provider)
    if (provider === 'gemini') {
      const nextModel = llmOptions?.gemini_models.recommended[0] ?? 'gemini-2.5-flash'
      onConfigChange('model', nextModel)
    } else if (provider === 'openrouter') {
      const nextModel =
        llmOptions?.openrouter_models?.recommended[0] ?? FALLBACK_OPENROUTER_MODELS[0]
      onConfigChange('model', nextModel)
    } else {
      const nextModel =
        llmOptions?.ollama_models.installed[0] ??
        llmOptions?.ollama_models.recommended[0] ??
        'llama3.1:8b'
      onConfigChange('model', nextModel)
    }
  }

  const ollamaChoices = Array.from(
    new Set([
      ...(llmOptions?.ollama_models.installed ?? []),
      ...(llmOptions?.ollama_models.recommended ?? FALLBACK_OLLAMA_MODELS),
      ...(config.llm_provider === 'ollama' ? [config.model] : []),
    ]),
  )

  const geminiChoices = Array.from(
    new Set([
      ...(llmOptions?.gemini_models.recommended ?? FALLBACK_GEMINI_MODELS),
      ...(config.llm_provider === 'gemini' ? [config.model] : []),
    ]),
  )

  const openrouterChoices = Array.from(
    new Set([
      ...(llmOptions?.openrouter_models?.recommended ?? FALLBACK_OPENROUTER_MODELS),
      ...(config.llm_provider === 'openrouter' ? [config.model] : []),
    ]),
  )

  const modelChoices =
    config.llm_provider === 'gemini'
      ? geminiChoices
      : config.llm_provider === 'openrouter'
        ? openrouterChoices
        : ollamaChoices
  const showVideoCutSliders = config.output_mode === 'video_cut' || config.output_mode === 'both'
  const showShortControls = config.output_mode === 'short' || config.output_mode === 'both'

  return (
    <div className="panel panel-glow">
      <div className="p-5 border-b border-void-700/50 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
              <SlidersHorizontal className="w-5 h-5 text-cyber-400" />
            </div>
            <div>
              <h3 className="font-bold text-void-50">MISSION CONTROL</h3>
              <p className="text-xs text-void-500 font-mono">DUAL FORMAT &amp; CURATION</p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="btn-secondary text-xs px-3 py-1.5 flex items-center gap-1"
          >
            {showAdvanced ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            <span>{showAdvanced ? 'LESS' : 'CONFIG'}</span>
          </button>
        </div>

        {/* Output Format Selector: Video Cut vs Shorts vs Both */}
        <div className="space-y-1.5">
          <p className="text-[11px] font-mono text-void-400 uppercase tracking-wider">
            Formato de Saída
          </p>
          <div className="grid grid-cols-3 gap-1.5 p-1 bg-void-800/70 rounded-xl border border-void-700">
            {OUTPUT_MODE_OPTIONS.map((opt) => {
              const active = config.output_mode === opt.value
              return (
                <button
                  key={opt.value}
                  type="button"
                  disabled={isBusy}
                  onClick={() => onConfigChange('output_mode', opt.value)}
                  className={clsx(
                    'flex flex-col items-center justify-center py-2 px-2 rounded-lg text-xs font-mono transition-all',
                    active
                      ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/40 font-bold'
                      : 'text-void-400 hover:text-void-200',
                  )}
                >
                  <span className="flex items-center gap-1">
                    {opt.value === 'video_cut' && <Film className="w-3.5 h-3.5" />}
                    {opt.value === 'short' && <Smartphone className="w-3.5 h-3.5" />}
                    {opt.value === 'both' && <Layers className="w-3.5 h-3.5" />}
                    <span>{opt.label}</span>
                  </span>
                  <span className="text-[10px] opacity-75">{opt.sublabel}</span>
                </button>
              )
            })}
          </div>
        </div>

        {/* Mode Switcher: Review Mode vs Auto-Cut Mode */}
        <div className="grid grid-cols-2 gap-2 p-1 bg-void-800/70 rounded-xl border border-void-700">
          <button
            type="button"
            disabled={isBusy}
            onClick={() => setExecutionMode('review')}
            className={clsx(
              'flex items-center justify-center gap-2 py-2.5 px-3 rounded-lg text-xs font-mono font-bold transition-all',
              config.execution_mode === 'review'
                ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/40'
                : 'text-void-400 hover:text-void-200',
            )}
          >
            <Eye className="w-4 h-4" />
            <span>REVIEW MODE</span>
          </button>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => setExecutionMode('auto_cut')}
            className={clsx(
              'flex items-center justify-center gap-2 py-2.5 px-3 rounded-lg text-xs font-mono font-bold transition-all',
              config.execution_mode === 'auto_cut'
                ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/40'
                : 'text-void-400 hover:text-void-200',
            )}
          >
            <Zap className="w-4 h-4" />
            <span>AUTO-CUT</span>
          </button>
        </div>

        {/* Action Buttons */}
        <div className="flex gap-3">
          <button
            type="button"
            onClick={() => void onStart()}
            disabled={!canStart}
            className={clsx(
              'flex-1 flex items-center justify-center gap-2 px-5 py-3.5 rounded-xl font-bold text-sm transition-all',
              canStart
                ? 'bg-gradient-to-r from-cyber-500 to-cyber-600 text-void-950 hover:from-cyber-400 hover:to-cyber-500 hover:shadow-[0_0_25px_rgba(34,197,94,0.45)]'
                : 'bg-void-800 text-void-500 border border-void-700 cursor-not-allowed',
            )}
          >
            <Play className="w-4 h-4" />
            <span>START JOB</span>
          </button>

          {isBusy && (
            <button
              type="button"
              onClick={() => void onCancel()}
              className="flex items-center justify-center gap-2 px-4 py-3.5 rounded-xl font-bold text-sm bg-red-500/20 hover:bg-red-500/30 text-red-400 border border-red-500/40 transition-all"
            >
              <Square className="w-4 h-4" />
              <span>CANCEL</span>
            </button>
          )}
        </div>
      </div>

      {showAdvanced && (
        <div className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-xs font-mono text-void-400 uppercase tracking-wider">
            <Settings className="w-4 h-4 text-cyber-400" />
            <span>Editorial &amp; AI Settings</span>
          </div>

          {/* Editorial Profile */}
          <div className="space-y-1.5">
            <label className="flex justify-between text-xs font-mono text-void-400">
              <span className="flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-cyber-400" />
                <span>PERFIL EDITORIAL</span>
              </span>
              <span className="text-cyber-400">{config.editorial_profile}</span>
            </label>
            <select
              value={config.editorial_profile}
              disabled={isBusy}
              onChange={(e) => onConfigChange('editorial_profile', e.target.value)}
              className="input-field py-2 text-sm"
            >
              {profiles.length > 0 ? (
                profiles.map((p) => (
                  <option key={p.slug} value={p.slug}>
                    {p.title} ({p.slug}.md)
                  </option>
                ))
              ) : (
                <option value="podcast-comedia-br">
                  Podcast &amp; Comédia Brasil (podcast-comedia-br.md)
                </option>
              )}
            </select>
          </div>

          {/* Hybrid LLM Provider */}
          <div className="space-y-1.5">
            <label className="flex justify-between text-xs font-mono text-void-400">
              <span>PROVEDOR DE IA</span>
              <span className="text-void-300 uppercase">{config.llm_provider}</span>
            </label>
            <div className="grid grid-cols-3 gap-1.5 p-1 bg-void-800/70 rounded-xl border border-void-700">
              <button
                type="button"
                disabled={isBusy}
                onClick={() => handleProviderChange('ollama')}
                className={clsx(
                  'py-1.5 px-2 rounded-lg text-xs font-mono transition-all',
                  config.llm_provider === 'ollama'
                    ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/40 font-bold'
                    : 'text-void-400 hover:text-void-200',
                )}
              >
                Ollama
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => handleProviderChange('gemini')}
                className={clsx(
                  'py-1.5 px-2 rounded-lg text-xs font-mono transition-all',
                  config.llm_provider === 'gemini'
                    ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40 font-bold'
                    : 'text-void-400 hover:text-void-200',
                )}
              >
                Gemini {llmOptions?.gemini_configured ? '✓' : '(env)'}
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => handleProviderChange('openrouter')}
                className={clsx(
                  'py-1.5 px-2 rounded-lg text-xs font-mono transition-all',
                  config.llm_provider === 'openrouter'
                    ? 'bg-sky-500/20 text-sky-300 border border-sky-500/40 font-bold'
                    : 'text-void-400 hover:text-void-200',
                )}
              >
                OpenRouter {llmOptions?.openrouter_configured ? '✓' : '(env)'}
              </button>
            </div>
          </div>

          {/* Model Selector */}
          <div className="space-y-1.5">
            <label className="flex justify-between text-xs font-mono text-void-400">
              <span>MODELO ({config.llm_provider.toUpperCase()})</span>
              <span className="text-cyber-400">{config.model}</span>
            </label>
            <select
              value={config.model}
              disabled={isBusy}
              onChange={(e) => onConfigChange('model', e.target.value)}
              className="input-field py-2 text-sm"
            >
              {modelChoices.map((m) => (
                <option key={m} value={m}>
                  {m}
                  {llmOptions?.ollama_models.installed.includes(m) ? ' (instalado)' : ''}
                </option>
              ))}
            </select>
          </div>

          {/* Framing Mode for Shorts */}
          {showShortControls && (
            <div className="space-y-1.5">
              <label className="flex justify-between text-xs font-mono text-void-400">
                <span>ENQUADRAMENTO SHORTS (9:16)</span>
              </label>
              <div className="grid grid-cols-2 gap-1.5 p-1 bg-void-800/70 rounded-xl border border-void-700">
                {(
                  [
                    { value: 'blur_background', label: '16:9 + Fundo Blur' },
                    { value: 'center_crop', label: 'Crop Central 9:16' },
                  ] as { value: FramingMode; label: string }[]
                ).map((preset) => (
                  <button
                    key={preset.value}
                    type="button"
                    disabled={isBusy}
                    onClick={() => onConfigChange('framing_mode', preset.value)}
                    className={clsx(
                      'py-1.5 px-2 rounded-lg text-[11px] font-mono transition-all',
                      config.framing_mode === preset.value
                        ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/40 font-bold'
                        : 'text-void-400 hover:text-void-200',
                    )}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Duration Sliders per Format */}
          {showVideoCutSliders && (
            <div className="p-3 rounded-xl bg-void-900/60 border border-void-700/60 space-y-2.5">
              <div className="flex items-center justify-between text-[11px] font-mono">
                <span className="text-blue-400 font-bold">VÍDEO CORTE (16:9)</span>
                <span className="text-void-400">Modo adaptativo ativo</span>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="flex justify-between text-xs font-mono text-void-400">
                    <span>MIN</span>
                    <span className="text-void-200">
                      {Math.round(config.video_cut_min_duration / 60)} min
                    </span>
                  </label>
                  <input
                    type="range"
                    min={180}
                    max={900}
                    step={60}
                    disabled={isBusy}
                    value={config.video_cut_min_duration}
                    onChange={(e) =>
                      onConfigChange('video_cut_min_duration', Number(e.target.value))
                    }
                    className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  />
                </div>
                <div className="space-y-1">
                  <label className="flex justify-between text-xs font-mono text-void-400">
                    <span>MAX</span>
                    <span className="text-void-200">
                      {Math.round(config.video_cut_max_duration / 60)} min
                    </span>
                  </label>
                  <input
                    type="range"
                    min={300}
                    max={1800}
                    step={60}
                    disabled={isBusy}
                    value={config.video_cut_max_duration}
                    onChange={(e) =>
                      onConfigChange('video_cut_max_duration', Number(e.target.value))
                    }
                    className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  />
                </div>
              </div>
            </div>
          )}

          {showShortControls && (
            <div className="p-3 rounded-xl bg-void-900/60 border border-void-700/60 space-y-2.5">
              <div className="flex items-center justify-between text-[11px] font-mono">
                <span className="text-purple-400 font-bold">YOUTUBE SHORTS (9:16)</span>
                <span className="text-void-400">Teto 179s</span>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="flex justify-between text-xs font-mono text-void-400">
                    <span>MIN</span>
                    <span className="text-void-200">{config.short_min_duration}s</span>
                  </label>
                  <input
                    type="range"
                    min={15}
                    max={90}
                    step={5}
                    disabled={isBusy}
                    value={config.short_min_duration}
                    onChange={(e) => {
                      const v = Number(e.target.value)
                      onConfigChange('short_min_duration', v)
                      onConfigChange('min_duration', v)
                    }}
                    className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  />
                </div>
                <div className="space-y-1">
                  <label className="flex justify-between text-xs font-mono text-void-400">
                    <span>MAX</span>
                    <span className="text-void-200">{config.short_max_duration}s</span>
                  </label>
                  <input
                    type="range"
                    min={30}
                    max={179}
                    step={1}
                    disabled={isBusy}
                    value={config.short_max_duration}
                    onChange={(e) => {
                      const v = Number(e.target.value)
                      onConfigChange('short_max_duration', v)
                      onConfigChange('max_duration', v)
                    }}
                    className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  />
                </div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 pt-1">
            <div className="space-y-1">
              <label className="flex justify-between text-xs font-mono text-void-400">
                <span>MIN SCORE</span>
                <span className="text-cyber-400">{config.min_score}/10</span>
              </label>
              <input
                type="range"
                min={1}
                max={10}
                step={1}
                disabled={isBusy}
                value={config.min_score}
                onChange={(e) => onConfigChange('min_score', Number(e.target.value))}
                className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
              />
            </div>

            <div className="space-y-1">
              <label className="flex justify-between text-xs font-mono text-void-400">
                <span>PADDING</span>
                <span className="text-void-200">{config.pad_seconds.toFixed(1)}s</span>
              </label>
              <input
                type="range"
                min={0}
                max={5}
                step={0.5}
                disabled={isBusy}
                value={config.pad_seconds}
                onChange={(e) => onConfigChange('pad_seconds', Number(e.target.value))}
                className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="flex justify-between text-xs font-mono text-void-400">
              <span>WHISPER MODEL</span>
            </label>
            <select
              value={config.whisper_model}
              disabled={isBusy}
              onChange={(e) => onConfigChange('whisper_model', e.target.value)}
              className="input-field py-2 text-sm"
            >
              {WHISPER_MODELS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="flex justify-between text-xs font-mono text-void-400">
              <span>START FROM STAGE</span>
            </label>
            <select
              value={config.from_stage}
              disabled={isBusy}
              onChange={(e) => onConfigChange('from_stage', e.target.value as StageName)}
              className="input-field py-2 text-sm"
            >
              {STAGE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2 pt-2 border-t border-void-700/50">
            <label className="flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={config.burn_subtitles}
                disabled={isBusy}
                onChange={(e) => onConfigChange('burn_subtitles', e.target.checked)}
                className="w-4 h-4 rounded border-void-600 bg-void-800 text-cyber-500"
              />
              <div>
                <p className="text-xs font-mono font-bold text-void-200">BURN SHIFTED SUBTITLES</p>
                <p className="text-[11px] text-void-500">Embeds clip-synced SRT captions into video</p>
              </div>
            </label>

            <label className="flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={config.force}
                disabled={isBusy}
                onChange={(e) => onConfigChange('force', e.target.checked)}
                className="w-4 h-4 rounded border-void-600 bg-void-800 text-cyber-500"
              />
              <div>
                <p className="text-xs font-mono font-bold text-void-200">FORCE RECOMPUTE</p>
                <p className="text-[11px] text-void-500">Ignore cached transcript.json &amp; cuts.json</p>
              </div>
            </label>
          </div>
        </div>
      )}
    </div>
  )
}
