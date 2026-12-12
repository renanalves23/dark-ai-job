import { useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  Eye,
  Play,
  Settings,
  SlidersHorizontal,
  Square,
  Zap,
} from 'lucide-react'
import { clsx } from 'clsx'
import type {
  ExecutionMode,
  JobConfig,
  JobStatus,
  SourceMediaItem,
  StageName,
} from '../types/domain'

const MODEL_OPTIONS = [
  { value: 'llama3.1:8b', label: 'Llama 3.1 8B', desc: 'Balanced quality & speed' },
  { value: 'qwen2.5:7b', label: 'Qwen 2.5 7B', desc: 'Fast, strong JSON reasoning' },
  { value: 'qwen2.5:3b', label: 'Qwen 2.5 3B', desc: 'Ultra fast local model' },
  { value: 'mistral:7b', label: 'Mistral 7B', desc: 'General purpose 7B' },
  { value: 'llama3.1:70b', label: 'Llama 3.1 70B', desc: 'Maximum quality (heavy)' },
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
  { value: 'transcribe', label: '2. Transcribe (Reuse Audio)' },
  { value: 'analyze', label: '3. Analyze (Reuse Cached Transcript)' },
  { value: 'cut', label: '4. Cut Only (Reuse Cached Cuts)' },
]

interface ControlPanelProps {
  activeStatus: JobStatus | null
  config: JobConfig
  selectedMedia: SourceMediaItem | null
  onConfigChange: <K extends keyof JobConfig>(key: K, value: JobConfig[K]) => void
  onStart: () => Promise<void>
  onCancel: () => Promise<void>
}

export default function ControlPanel({
  activeStatus,
  config,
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
              <p className="text-xs text-void-500 font-mono">EXECUTION &amp; CURATION</p>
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

        <p className="text-xs text-void-400">
          {config.execution_mode === 'review'
            ? 'Pauses after AI analysis so you can preview, trim, and approve cuts before FFmpeg renders clips.'
            : 'Runs all 4 stages unattended and renders every cut above minimum score.'}
        </p>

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
            <span>Pipeline Parameters</span>
          </div>

          <div className="space-y-1.5">
            <label className="flex justify-between text-xs font-mono text-void-400">
              <span>OLLAMA MODEL</span>
              <span className="text-cyber-400">{config.model}</span>
            </label>
            <select
              value={config.model}
              disabled={isBusy}
              onChange={(e) => onConfigChange('model', e.target.value)}
              className="input-field py-2 text-sm"
            >
              {MODEL_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label} — {opt.desc}
                </option>
              ))}
            </select>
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

          <div className="grid grid-cols-2 gap-3 pt-1">
            <div className="space-y-1">
              <label className="flex justify-between text-xs font-mono text-void-400">
                <span>MIN DUR</span>
                <span className="text-void-200">{config.min_duration}s</span>
              </label>
              <input
                type="range"
                min={5}
                max={60}
                step={5}
                disabled={isBusy}
                value={config.min_duration}
                onChange={(e) => onConfigChange('min_duration', Number(e.target.value))}
                className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
              />
            </div>

            <div className="space-y-1">
              <label className="flex justify-between text-xs font-mono text-void-400">
                <span>MAX DUR</span>
                <span className="text-void-200">{config.max_duration}s</span>
              </label>
              <input
                type="range"
                min={30}
                max={240}
                step={15}
                disabled={isBusy}
                value={config.max_duration}
                onChange={(e) => onConfigChange('max_duration', Number(e.target.value))}
                className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
              />
            </div>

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

            <div className="col-span-2 space-y-1">
              <label className="flex justify-between text-xs font-mono text-void-400">
                <span>MIN GUARANTEED CUTS</span>
                <span className="text-cyber-400">
                  {config.min_cuts === 0 ? 'OFF' : `${config.min_cuts} cuts`}
                </span>
              </label>
              <input
                type="range"
                min={0}
                max={10}
                step={1}
                disabled={isBusy}
                value={config.min_cuts}
                onChange={(e) => onConfigChange('min_cuts', Number(e.target.value))}
                className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
              />
            </div>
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
