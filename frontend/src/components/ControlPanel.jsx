import { 
  Play, Pause, Square, RotateCcw, Settings, 
  Brain, SlidersHorizontal, ToggleLeft, ToggleRight,
  ChevronDown, ChevronUp, Info, AlertTriangle
} from 'lucide-react'
import { clsx } from 'clsx'
import { useState } from 'react'
const MODEL_OPTIONS = [
  { value: 'llama3.1:8b', label: 'Llama 3.1 8B', desc: 'Balanced quality/speed' },
  { value: 'llama3.1:70b', label: 'Llama 3.1 70B', desc: 'Best quality, slower' },
  { value: 'qwen2.5:7b', label: 'Qwen 2.5 7B', desc: 'Fast, good reasoning' },
  { value: 'qwen2.5:3b', label: 'Qwen 2.5 3B', desc: 'Very fast, lower quality' },
  { value: 'mistral:7b', label: 'Mistral 7B', desc: 'Good general purpose' },
  { value: 'phi3:mini', label: 'Phi-3 Mini', desc: 'Tiny, very fast' },
]

const WHISPER_MODELS = [
  { value: './models/tiny', label: 'Tiny (39MB)', desc: 'Fastest, lowest accuracy' },
  { value: './models/base', label: 'Base (74MB)', desc: 'Fast, decent accuracy' },
  { value: './models/small', label: 'Small (244MB)', desc: 'Balanced' },
  { value: './models/medium', label: 'Medium (769MB)', desc: 'Good accuracy (default)' },
  { value: './models/large-v3', label: 'Large v3 (1.5GB)', desc: 'Best accuracy, slowest' },
]

export default function ControlPanel({ 
  status, 
  config, 
  onConfigChange, 
  onStart, 
  onPause, 
  onResume, 
  onStop, 
  onRetry,
  disabled,
  selectedFile
}) {
  const [showAdvanced, setShowAdvanced] = useState(false)

  const isRunning = status === 'running'
  const isPaused = status === 'paused'
  const isCompleted = status === 'completed'
  const isError = status === 'error'
  const canStart = !disabled && (status === 'idle' || status === 'error')
  const canPause = isRunning
  const canResume = isPaused
  const canStop = isRunning || isPaused

  const handleStart = () => {
    if (canStart) onStart()
  }

  const handlePause = () => {
    if (canPause) onPause()
  }

  const handleResume = () => {
    if (canResume) onResume()
  }

  const handleStop = () => {
    if (canStop) onStop()
  }

  const handleRetry = () => {
    if (isError) onRetry()
  }

  return (
    <div className="panel panel-glow">
      {/* Main Controls */}
      <div className="p-5 border-b border-void-700/50">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
              <SlidersHorizontal className="w-5 h-5 text-cyber-400" />
            </div>
            <h3 className="font-bold text-void-50">MISSION CONTROL</h3>
          </div>
          <button
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="btn-secondary text-sm px-3 py-1.5"
          >
            {showAdvanced ? <ChevronUp className="w-4 h-4 mr-1" /> : <ChevronDown className="w-4 h-4 mr-1" />}
            {showAdvanced ? 'HIDE' : 'ADVANCED'}
          </button>
        </div>

        {/* Primary Action Buttons */}
        <div className="flex flex-col sm:flex-row gap-3">
          {/* Start Button */}
          <button
            onClick={handleStart}
            disabled={!canStart}
            className={clsx(
              'flex-1 flex items-center justify-center gap-2 px-6 py-4 rounded-xl font-bold text-lg transition-all duration-200',
              canStart 
                ? 'bg-gradient-to-r from-cyber-500 to-cyber-600 text-void-950 hover:from-cyber-400 hover:to-cyber-500 hover:shadow-[0_0_30px_rgba(34,197,94,0.5)]'
                : 'bg-void-800 text-void-500 border border-void-600 cursor-not-allowed'
            )}
          >
            <Play className="w-5 h-5" />
            <span>{isError ? 'RETRY' : 'START PIPELINE'}</span>
          </button>

          {/* Pause/Resume */}
          <button
            onClick={isRunning ? handlePause : handleResume}
            disabled={!canPause && !canResume}
            className={clsx(
              'flex-1 flex items-center justify-center gap-2 px-6 py-4 rounded-xl font-bold text-lg transition-all duration-200',
              (canPause || canResume)
                ? 'bg-gradient-to-r from-yellow-500 to-yellow-600 text-void-950 hover:from-yellow-400 hover:to-yellow-500 hover:shadow-[0_0_30px_rgba(245,158,11,0.5)]'
                : 'bg-void-800 text-void-500 border border-void-600 cursor-not-allowed'
            )}
          >
            {isRunning ? <Pause className="w-5 h-5" /> : <Play className="w-5 h-5" />}
            <span>{isRunning ? 'PAUSE' : 'RESUME'}</span>
          </button>

          {/* Stop */}
          <button
            onClick={handleStop}
            disabled={!canStop}
            className={clsx(
              'flex-1 flex items-center justify-center gap-2 px-6 py-4 rounded-xl font-bold text-lg transition-all duration-200',
              canStop
                ? 'bg-gradient-to-r from-red-500 to-red-600 text-white hover:from-red-400 hover:to-red-500 hover:shadow-[0_0_30px_rgba(239,68,68,0.5)]'
                : 'bg-void-800 text-void-500 border border-void-600 cursor-not-allowed'
            )}
          >
            <Square className="w-5 h-5" />
            <span>STOP</span>
          </button>
        </div>

        {/* Status indicator */}
        <div className="mt-4 p-3 rounded-xl bg-void-800/50 border border-void-600">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className={clsx(
                'w-3 h-3 rounded-full',
                isRunning && 'bg-cyber-500 animate-pulse',
                isPaused && 'bg-yellow-500',
                isCompleted && 'bg-cyber-500',
                isError && 'bg-red-500',
                (!isRunning && !isPaused && !isCompleted && !isError) && 'bg-void-500',
              )} />
              <span className="font-mono text-sm text-void-400 capitalize">{status}</span>
            </div>
            {selectedFile && (
              <span className="text-xs text-void-500 font-mono">
                {selectedFile.name}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Advanced Configuration */}
      {showAdvanced && (
        <div className="p-5 space-y-6 animate-slide-up">
          <div className="border-t border-void-700/50 pt-4">
            <h4 className="font-bold text-void-50 mb-4 flex items-center gap-2">
              <Settings className="w-5 h-5 text-cyber-400" />
              PIPELINE CONFIGURATION
            </h4>

            {/* LLM Model */}
            <div className="space-y-2">
              <label className="flex items-center justify-between text-sm">
                <span className="text-void-400">LLM MODEL</span>
                <span className="text-xs text-void-500 font-mono">{config.model}</span>
              </label>
              <select
                value={config.model}
                onChange={(e) => onConfigChange('model', e.target.value)}
                className="input-field text-sm"
                disabled={isRunning}
              >
                {MODEL_OPTIONS.map(opt => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
              <p className="text-xs text-void-500">
                {MODEL_OPTIONS.find(o => o.value === config.model)?.desc}
              </p>
            </div>

            {/* Whisper Model */}
            <div className="space-y-2">
              <label className="flex items-center justify-between text-sm">
                <span className="text-void-400">WHISPER MODEL</span>
                <span className="text-xs text-void-500 font-mono">{config.whisperModel}</span>
              </label>
              <select
                value={config.whisperModel}
                onChange={(e) => onConfigChange('whisperModel', e.target.value)}
                className="input-field text-sm"
                disabled={isRunning}
              >
                {WHISPER_MODELS.map(opt => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
              <p className="text-xs text-void-500">
                {WHISPER_MODELS.find(o => o.value === config.whisperModel)?.desc}
              </p>
            </div>

            {/* Numeric Controls Grid */}
            <div className="grid grid-cols-2 gap-4">
              {/* Min Duration */}
              <div className="space-y-2">
                <label className="flex items-center justify-between text-sm">
                  <span className="text-void-400">MIN DURATION</span>
                  <span className="text-xs text-void-500 font-mono">{config.minDuration}s</span>
                </label>
                <input
                  type="range"
                  min="5"
                  max="60"
                  step="5"
                  value={config.minDuration}
                  onChange={(e) => onConfigChange('minDuration', parseInt(e.target.value))}
                  className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  disabled={isRunning}
                />
              </div>

              {/* Max Duration */}
              <div className="space-y-2">
                <label className="flex items-center justify-between text-sm">
                  <span className="text-void-400">MAX DURATION</span>
                  <span className="text-xs text-void-500 font-mono">{config.maxDuration}s</span>
                </label>
                <input
                  type="range"
                  min="30"
                  max="300"
                  step="15"
                  value={config.maxDuration}
                  onChange={(e) => onConfigChange('maxDuration', parseInt(e.target.value))}
                  className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  disabled={isRunning}
                />
              </div>

              {/* Min Score */}
              <div className="space-y-2">
                <label className="flex items-center justify-between text-sm">
                  <span className="text-void-400">MIN SCORE</span>
                  <span className="text-xs text-void-500 font-mono">{config.minScore}/10</span>
                </label>
                <input
                  type="range"
                  min="1"
                  max="10"
                  step="1"
                  value={config.minScore}
                  onChange={(e) => onConfigChange('minScore', parseInt(e.target.value))}
                  className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  disabled={isRunning}
                />
              </div>

              {/* Padding */}
              <div className="space-y-2">
                <label className="flex items-center justify-between text-sm">
                  <span className="text-void-400">PADDING</span>
                  <span className="text-xs text-void-500 font-mono">{config.pad || 0.5}s</span>
                </label>
                <input
                  type="range"
                  min="0"
                  max="5"
                  step="0.5"
                  value={config.pad || 0.5}
                  onChange={(e) => onConfigChange('pad', parseFloat(e.target.value))}
                  className="w-full h-2 bg-void-800 rounded-lg appearance-none accent-cyber-500"
                  disabled={isRunning}
                />
              </div>
            </div>

            {/* Toggles */}
            <div className="flex flex-wrap gap-4">
              <label className="flex items-center gap-3 cursor-pointer flex-1 min-w-[200px]">
                <input
                  type="checkbox"
                  checked={config.burnSubs}
                  onChange={(e) => onConfigChange('burnSubs', e.target.checked)}
                  className="w-5 h-5 rounded border-void-600 bg-void-800 text-cyber-500 focus:ring-cyber-500"
                  disabled={isRunning}
                />
                <div>
                  <p className="text-sm font-medium text-void-400">BURN SUBTITLES</p>
                  <p className="text-xs text-void-500">Embed SRT into video clips</p>
                </div>
              </label>

              <label className="flex items-center gap-3 cursor-pointer flex-1 min-w-[200px]">
                <input
                  type="checkbox"
                  checked={config.force}
                  onChange={(e) => onConfigChange('force', e.target.checked)}
                  className="w-5 h-5 rounded border-void-600 bg-void-800 text-cyber-500 focus:ring-cyber-500"
                  disabled={isRunning}
                />
                <div>
                  <p className="text-sm font-medium text-void-400">FORCE RE-RUN</p>
                  <p className="text-xs text-void-500">Ignore cached outputs</p>
                </div>
              </label>
            </div>
          </div>
        </div>
      )}

      {/* Quick Tips */}
      <div className="px-5 py-4 border-t border-void-700/50">
        <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-3">QUICK ACTIONS</p>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => onConfigChange('model', 'qwen2.5:3b')}
            onConfigChange={onConfigChange}
            disabled={isRunning}
            className="px-3 py-1.5 text-xs font-mono bg-void-800 hover:bg-void-700 border border-void-600 rounded-lg text-void-400 hover:text-cyber-400 transition-colors disabled:opacity-50"
          >
            FAST MODE (3B)
          </button>
          <button
            onClick={() => { onConfigChange('minDuration', 10); onConfigChange('minScore', 5); }}
            disabled={isRunning}
            className="px-3 py-1.5 text-xs font-mono bg-void-800 hover:bg-void-700 border border-void-600 rounded-lg text-void-400 hover:text-cyber-400 transition-colors disabled:opacity-50"
          >
            MORE CLIPS
          </button>
          <button
            onClick={() => { onConfigChange('minDuration', 30); onConfigChange('minScore', 8); }}
            disabled={isRunning}
            className="px-3 py-1.5 text-xs font-mono bg-void-800 hover:bg-void-700 border border-void-600 rounded-lg text-void-400 hover:text-cyber-400 transition-colors disabled:opacity-50"
          >
            HIGH QUALITY
          </button>
        </div>
      </div>
    </div>
  )
}