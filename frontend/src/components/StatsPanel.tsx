import { BrainCircuit, Clock, Mic, Scissors, TrendingUp, Zap } from 'lucide-react'
import type { JobStats } from '../types/domain'
import { formatDurationMs, formatSecondsHuman } from '../utils/formatters'

interface StatsPanelProps {
  stats: JobStats
  elapsedMs: number
}

const EMPTY_STATS: JobStats = {
  duration: 0,
  segments: 0,
  cuts_found: 0,
  clips_created: 0,
  processing_ms: 0,
}

export default function StatsPanel({ stats = EMPTY_STATS, elapsedMs }: StatsPanelProps) {
  const speedFactor =
    stats.duration > 0 && elapsedMs > 0
      ? (stats.duration / (elapsedMs / 1000)).toFixed(1)
      : null

  return (
    <div className="panel panel-glow">
      <div className="p-5 border-b border-void-700/50 flex items-center gap-3">
        <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
          <TrendingUp className="w-5 h-5 text-cyber-400" />
        </div>
        <div>
          <h3 className="font-bold text-void-50">JOB METRICS</h3>
          <p className="text-xs text-void-500 font-mono">REAL TELEMETRY</p>
        </div>
      </div>

      <div className="p-5 space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div className="p-3.5 rounded-xl bg-void-800/50 border border-void-700">
            <div className="flex items-center justify-between mb-1">
              <span className="text-[11px] font-mono text-void-400">MEDIA LEN</span>
              <Clock className="w-4 h-4 text-cyan-400" />
            </div>
            <p className="text-xl font-bold font-mono text-void-50">
              {formatSecondsHuman(stats.duration)}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-void-800/50 border border-void-700">
            <div className="flex items-center justify-between mb-1">
              <span className="text-[11px] font-mono text-void-400">SEGMENTS</span>
              <Mic className="w-4 h-4 text-blue-400" />
            </div>
            <p className="text-xl font-bold font-mono text-void-50">
              {stats.segments.toLocaleString()}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-void-800/50 border border-void-700">
            <div className="flex items-center justify-between mb-1">
              <span className="text-[11px] font-mono text-void-400">CANDIDATE CUTS</span>
              <BrainCircuit className="w-4 h-4 text-purple-400" />
            </div>
            <p className="text-xl font-bold font-mono text-void-50">{stats.cuts_found}</p>
          </div>

          <div className="p-3.5 rounded-xl bg-void-800/50 border border-void-700">
            <div className="flex items-center justify-between mb-1">
              <span className="text-[11px] font-mono text-void-400">RENDERED CLIPS</span>
              <Scissors className="w-4 h-4 text-cyber-400" />
            </div>
            <p className="text-xl font-bold font-mono text-cyber-400">{stats.clips_created}</p>
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-cyber-500/5 border border-cyber-500/25 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Zap className="w-5 h-5 text-cyber-400" />
            <div>
              <p className="text-[11px] font-mono text-void-400">THROUGHPUT</p>
              <p className="text-lg font-bold font-mono text-cyber-400">
                {speedFactor ? `${speedFactor}x realtime` : '—'}
              </p>
            </div>
          </div>
          <span className="text-xs font-mono text-void-400">
            {formatDurationMs(elapsedMs)}
          </span>
        </div>
      </div>
    </div>
  )
}
