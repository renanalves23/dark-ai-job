import { 
  Clock, FileAudio, Mic, BrainCircuit, Scissors, 
  CheckCircle, TrendingUp, Database, Zap, Timer
} from 'lucide-react'
import { clsx } from 'clsx'

const STAT_CARDS = [
  { key: 'duration', label: 'DURATION', icon: Clock, color: 'cyan', format: (v) => `${Math.floor(v/60)}m ${v%60}s` },
  { key: 'segments', label: 'SEGMENTS', icon: Mic, color: 'blue', format: (v) => v.toLocaleString() },
  { key: 'cutsFound', label: 'CUTS FOUND', icon: BrainCircuit, color: 'purple', format: (v) => v.toString() },
  { key: 'clipsCreated', label: 'CLIPS MADE', icon: Scissors, color: 'green', format: (v) => v.toString() },
]

export default function StatsPanel({ stats, elapsedTime, status }) {
  const processingSpeed = stats.duration && elapsedTime > 0 
    ? (stats.duration / (elapsedTime / 1000)).toFixed(1) 
    : 0

  return (
    <div className="panel panel-glow">
      <div className="p-5 border-b border-void-700/50 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
            <TrendingUp className="w-5 h-5 text-cyber-400" />
          </div>
          <div>
            <h3 className="font-bold text-void-50">PIPELINE METRICS</h3>
            <p className="text-xs text-void-500">REAL-TIME PERFORMANCE DATA</p>
          </div>
        </div>
        <div className={clsx(
          'px-3 py-1 rounded-full text-xs font-mono font-medium',
          status === 'running' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30 animate-pulse',
          status === 'completed' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30',
          status === 'error' && 'bg-red-500/20 text-red-400 border border-red-500/30',
          status === 'idle' && 'bg-void-800 text-void-500 border border-void-600',
        )}>
          {status.toUpperCase()}
        </div>
      </div>

      <div className="p-5 space-y-4">
        {/* Main Stats Grid */}
        <div className="grid grid-cols-2 gap-4">
          {STAT_CARDS.map(({ key, label, icon: Icon, color, format }) => (
            <div key={key} className="stat-card relative overflow-hidden">
              <div className="absolute inset-0 bg-gradient-to-br from-cyber-500/5 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
              <div className="relative flex items-start justify-between">
                <div>
                  <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-1">{label}</p>
                  <p className="text-3xl font-bold font-mono text-void-50 text-gradient">
                    {format(stats[key] || 0)}
                  </p>
                </div>
                <div className={clsx('p-3 rounded-xl', `bg-${color}-500/10 border border-${color}-500/20`)}>
                  <Icon className={clsx('w-6 h-6', `text-${color}-400`)} />
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Processing Speed */}
        <div className="stat-card border border-cyber-500/20 bg-cyber-500/5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="p-3 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
                <Zap className="w-5 h-5 text-cyber-400" />
              </div>
              <div>
                <p className="text-xs text-void-500 font-mono uppercase tracking-wider">PROCESSING SPEED</p>
                <p className="text-2xl font-bold font-mono text-cyber-400">
                  {processingSpeed > 0 ? `${processingSpeed}x` : '—'}
                </p>
              </div>
            </div>
            <div className="text-right">
              <p className="text-xs text-void-500 font-mono">REALTIME FACTOR</p>
              <p className="text-lg font-bold font-mono text-void-400">
                {elapsedTime > 0 ? `${(elapsedTime / 1000).toFixed(1)}s` : '0.0s'}
              </p>
            </div>
          </div>
        </div>

        {/* Pipeline Stage Timings */}
        <div className="stat-card">
          <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-3">STAGE TIMINGS</p>
          <div className="space-y-2">
            {[
              { name: 'INGEST', key: 'ingest', icon: FileAudio, color: 'cyan' },
              { name: 'TRANSCRIBE', key: 'transcribe', icon: Mic, color: 'blue' },
              { name: 'ANALYZE', key: 'analyze', icon: BrainCircuit, color: 'purple' },
              { name: 'CUT', key: 'cut', icon: Scissors, color: 'green' },
            ].map(({ name, key, icon: Icon, color }) => (
              <div key={key} className="flex items-center justify-between p-2 rounded-lg bg-void-800/50">
                <div className="flex items-center gap-3">
                  <div className={clsx('p-2 rounded-lg', `bg-${color}-500/10 border border-${color}-500/20`)}>
                    <Icon className={clsx('w-4 h-4', `text-${color}-400`)} />
                  </div>
                  <span className="text-sm font-mono text-void-400">{name}</span>
                </div>
                <span className="text-sm font-mono text-void-500">
                  {stats[`${key}Time`] ? `${(stats[`${key}Time`] / 1000).toFixed(1)}s` : '—'}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* System Info */}
        <div className="stat-card border-t border-void-700/50 pt-4">
          <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-3">SYSTEM STATUS</p>
          <div className="grid grid-cols-2 gap-3">
            <div className="flex items-center gap-3 p-2 rounded-lg bg-void-800/50">
              <Database className="w-5 h-5 text-cyber-400" />
              <div>
                <p className="text-xs text-void-500">CACHE</p>
                <p className="text-sm font-mono text-cyber-400">READY</p>
              </div>
            </div>
            <div className="flex items-center gap-3 p-2 rounded-lg bg-void-800/50">
              <Zap className="w-5 h-5 text-blue-400" />
              <div>
                <p className="text-xs text-void-500">GPU</p>
                <p className="text-sm font-mono text-void-400">CPU MODE</p>
              </div>
            </div>
            <div className="flex items-center gap-3 p-2 rounded-lg bg-void-800/50">
              <Timer className="w-5 h-5 text-purple-400" />
              <div>
                <p className="text-xs text-void-500">QUEUE</p>
                <p className="text-sm font-mono text-void-400">EMPTY</p>
              </div>
            </div>
            <div className="flex items-center gap-3 p-2 rounded-lg bg-void-800/50">
              <CheckCircle className="w-5 h-5 text-green-400" />
              <div>
                <p className="text-xs text-void-500">HEALTH</p>
                <p className="text-sm font-mono text-green-400">NOMINAL</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}