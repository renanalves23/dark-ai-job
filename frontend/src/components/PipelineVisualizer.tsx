import { useState } from 'react'
import {
  AlertCircle,
  BrainCircuit,
  CheckCircle,
  ChevronDown,
  ChevronUp,
  Clock,
  Eye,
  FileAudio,
  Loader2,
  Mic,
  Scissors,
  Zap,
} from 'lucide-react'
import { clsx } from 'clsx'
import type { Job, JobConfig, StageName } from '../types/domain'
import { formatDurationMs } from '../utils/formatters'

interface StageDescriptor {
  id: StageName
  name: string
  desc: string
  steps: string[]
}

const STAGES: StageDescriptor[] = [
  {
    id: 'ingest',
    name: 'INGEST',
    desc: 'Media detection, video pairing & workspace setup',
    steps: ['Detect media format', 'Pair video stem', 'Prepare output directory'],
  },
  {
    id: 'preprocess',
    name: 'PREPROCESS',
    desc: 'Convert audio or extract video audio to 16kHz mono WAV',
    steps: ['Check cached audio.wav', 'Downsample to 16kHz mono', 'Save intermediate WAV'],
  },
  {
    id: 'transcribe',
    name: 'TRANSCRIBE',
    desc: 'Cached faster-whisper speech-to-text with word timestamps',
    steps: ['Load/reuse Whisper model', 'VAD speech filtering', 'Generate transcript.json & SRT'],
  },
  {
    id: 'analyze',
    name: 'ANALYZE',
    desc: 'Overlapping 240s chunk inference via local Ollama LLM',
    steps: ['Window transcript chunks', 'Structured JSON inference', 'Deduplicate & score cuts'],
  },
  {
    id: 'cut',
    name: 'CUT',
    desc: 'FFmpeg clip encoding with clip-shifted SRT subtitle burning',
    steps: ['Apply curated timestamps', 'Shift clip SRT cues', 'Encode MP4/MP3 + metadata'],
  },
]

const STAGE_ICONS = {
  ingest: FileAudio,
  preprocess: Zap,
  transcribe: Mic,
  analyze: BrainCircuit,
  cut: Scissors,
}

type VisualStageState = 'pending' | 'active' | 'awaiting_review' | 'completed' | 'error'

interface PipelineVisualizerProps {
  job: Job | null
  fallbackConfig: JobConfig
  elapsedMs: number
}

export default function PipelineVisualizer({
  job,
  fallbackConfig,
  elapsedMs,
}: PipelineVisualizerProps) {
  const [expandedStage, setExpandedStage] = useState<StageName | null>(null)

  const status = job?.status ?? 'idle'
  const overallProgress = job?.overall_progress ?? 0
  const currentStage = job?.current_stage ?? 0
  const cfg = job?.config ?? fallbackConfig

  const getStageState = (index: number, stageId: StageName): VisualStageState => {
    if (!job) return 'pending'
    if (job.status === 'completed') return 'completed'
    if (job.status === 'awaiting_review') {
      if (index <= 2) return 'completed'
      return 'awaiting_review'
    }
    if ((job.status === 'error' || job.status === 'cancelled') && index === currentStage) {
      return 'error'
    }
    if ((job.stage_progress[stageId] ?? 0) >= 100 || index < currentStage) {
      return 'completed'
    }
    if (index === currentStage && (job.status === 'running' || job.status === 'queued')) {
      return 'active'
    }
    return 'pending'
  }

  const getStagePercent = (index: number, stageId: StageName): number => {
    const st = getStageState(index, stageId)
    if (st === 'completed') return 100
    return job?.stage_progress[stageId] ?? 0
  }

  return (
    <div className="panel panel-glow scanline">
      <div className="p-5 border-b border-void-700/50 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
            <Zap className="w-5 h-5 text-cyber-400" />
          </div>
          <div>
            <h2 className="text-base font-bold text-void-50">NEURAL PIPELINE</h2>
            <p className="text-xs text-void-500 font-mono">
              {job ? `JOB #${job.job_id} • ${job.source_name}` : 'SELECT SOURCE MEDIA TO BEGIN'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <div className="text-right">
            <p className="text-2xl font-bold text-cyber-400 font-mono">
              {overallProgress.toFixed(1)}%
            </p>
            <p className="text-[11px] text-void-500 font-mono">OVERALL</p>
          </div>
          <div className="w-28 h-2.5 bg-void-800 rounded-full overflow-hidden">
            <div className="progress-fill" style={{ width: `${overallProgress}%` }} />
          </div>
        </div>
      </div>

      <div className="p-5 space-y-4">
        {STAGES.map((stage, idx) => {
          const st = getStageState(idx, stage.id)
          const pct = getStagePercent(idx, stage.id)
          const Icon = STAGE_ICONS[stage.id]
          const isExpanded = expandedStage === stage.id

          return (
            <div
              key={stage.id}
              className={clsx(
                'p-4 rounded-xl border transition-all',
                st === 'active' && 'bg-cyber-500/5 border-cyber-500/50',
                st === 'awaiting_review' && 'bg-yellow-500/5 border-yellow-500/40',
                st === 'completed' && 'bg-void-800/40 border-cyber-500/25',
                st === 'error' && 'bg-red-500/5 border-red-500/40',
                st === 'pending' && 'bg-void-900/40 border-void-700/60',
              )}
            >
              <div className="flex items-center gap-4">
                <div
                  className={clsx(
                    'w-10 h-10 rounded-xl flex items-center justify-center border shrink-0',
                    st === 'completed' && 'bg-cyber-500/20 border-cyber-500/40 text-cyber-400',
                    st === 'active' && 'bg-cyber-500/20 border-cyber-500 text-cyber-400',
                    st === 'awaiting_review' &&
                      'bg-yellow-500/20 border-yellow-500/40 text-yellow-400',
                    st === 'error' && 'bg-red-500/20 border-red-500/40 text-red-400',
                    st === 'pending' && 'bg-void-800 border-void-700 text-void-500',
                  )}
                >
                  {st === 'completed' ? (
                    <CheckCircle className="w-5 h-5" />
                  ) : st === 'active' ? (
                    <Loader2 className="w-5 h-5 animate-spin" />
                  ) : st === 'awaiting_review' ? (
                    <Eye className="w-5 h-5" />
                  ) : st === 'error' ? (
                    <AlertCircle className="w-5 h-5" />
                  ) : (
                    <Icon className="w-5 h-5" />
                  )}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <div>
                      <span className="font-bold text-sm text-void-50 mr-2">{stage.name}</span>
                      <span className="text-xs text-void-400 hidden sm:inline">{stage.desc}</span>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <span
                        className={clsx(
                          'px-2.5 py-0.5 rounded-full text-[11px] font-mono font-semibold border',
                          st === 'completed' &&
                            'bg-cyber-500/15 text-cyber-400 border-cyber-500/30',
                          st === 'active' &&
                            'bg-cyber-500/20 text-cyber-300 border-cyber-500/40 animate-pulse',
                          st === 'awaiting_review' &&
                            'bg-yellow-500/20 text-yellow-300 border-yellow-500/40',
                          st === 'error' && 'bg-red-500/20 text-red-400 border-red-500/40',
                          st === 'pending' && 'bg-void-800 text-void-500 border-void-700',
                        )}
                      >
                        {st === 'completed'
                          ? 'DONE'
                          : st === 'active'
                            ? `${pct.toFixed(0)}%`
                            : st === 'awaiting_review'
                              ? 'AWAITING REVIEW'
                              : st === 'error'
                                ? 'STOPPED'
                                : 'QUEUED'}
                      </span>

                      <button
                        type="button"
                        onClick={() => setExpandedStage(isExpanded ? null : stage.id)}
                        className="p-1 rounded-lg text-void-400 hover:text-cyber-400"
                      >
                        {isExpanded ? (
                          <ChevronUp className="w-4 h-4" />
                        ) : (
                          <ChevronDown className="w-4 h-4" />
                        )}
                      </button>
                    </div>
                  </div>

                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              </div>

              {isExpanded && (
                <div className="mt-4 pt-3 border-t border-void-700/50 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs font-mono">
                  <div className="space-y-1.5">
                    <p className="text-void-500 uppercase">Operations</p>
                    {stage.steps.map((step) => (
                      <div
                        key={step}
                        className="px-2.5 py-1.5 rounded-lg bg-void-900/60 text-void-300"
                      >
                        • {step}
                      </div>
                    ))}
                  </div>
                  <div className="space-y-1.5">
                    <p className="text-void-500 uppercase">Active Config</p>
                    <div className="px-2.5 py-1.5 rounded-lg bg-void-900/60 text-void-300 flex justify-between">
                      <span>Whisper</span>
                      <span className="text-cyber-400">{cfg.whisper_model}</span>
                    </div>
                    <div className="px-2.5 py-1.5 rounded-lg bg-void-900/60 text-void-300 flex justify-between">
                      <span>LLM</span>
                      <span className="text-cyber-400">{cfg.model}</span>
                    </div>
                    <div className="px-2.5 py-1.5 rounded-lg bg-void-900/60 text-void-300 flex justify-between">
                      <span>Bounds / Min Score</span>
                      <span className="text-cyber-400">
                        {cfg.min_duration}s–{cfg.max_duration}s • {cfg.min_score}/10
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>

      <div className="px-5 py-3 border-t border-void-700/50 flex items-center justify-between text-xs font-mono text-void-400">
        <span className="flex items-center gap-1.5">
          <Clock className="w-3.5 h-3.5 text-cyber-400" />
          <span>ELAPSED: {formatDurationMs(elapsedMs)}</span>
        </span>
        <span className="uppercase">{status.replace('_', ' ')}</span>
      </div>
    </div>
  )
}
