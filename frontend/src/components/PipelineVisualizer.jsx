import { useState } from 'react'
import { 
  FileAudio, Mic, BrainCircuit, Scissors, 
  CheckCircle, Loader2, AlertCircle, ChevronDown, ChevronUp,
  Clock, Zap, Database, Cpu, Network
} from 'lucide-react'
import { clsx } from 'clsx'

const STAGE_ICONS = {
  ingest: FileAudio,
  transcribe: Mic,
  analyze: BrainCircuit,
  cut: Scissors,
}

const STAGE_DETAILS = {
  ingest: {
    steps: [
      { name: 'Media Type Detection', key: 'detect' },
      { name: 'Audio Extraction (FFmpeg)', key: 'extract' },
      { name: 'WAV Conversion (16kHz mono)', key: 'convert' },
      { name: 'Job Directory Creation', key: 'mkdir' },
    ],
    metrics: ['Input format', 'Duration', 'Sample rate', 'Channels']
  },
  transcribe: {
    steps: [
      { name: 'Model Loading (faster-whisper)', key: 'load' },
      { name: 'VAD Filtering', key: 'vad' },
      { name: 'Beam Search Decoding', key: 'beam' },
      { name: 'Word Timestamp Alignment', key: 'align' },
      { name: 'SRT Generation', key: 'srt' },
    ],
    metrics: ['Model size', 'Device', 'Compute type', 'Beam size', 'Language']
  },
  analyze: {
    steps: [
      { name: 'Transcript Chunking (240s windows)', key: 'chunk' },
      { name: 'Ollama LLM Inference', key: 'llm' },
      { name: 'JSON Schema Validation', key: 'validate' },
      { name: 'Overlap Deduplication', key: 'dedup' },
      { name: 'Score Filtering', key: 'filter' },
    ],
    metrics: ['Model', 'Window size', 'Overlap', 'Min score', 'Min/Max duration']
  },
  cut: {
    steps: [
      { name: 'Clip Time Calculation', key: 'calc' },
      { name: 'FFmpeg Stream Copy', key: 'copy' },
      { name: 'Subtitle Burning (optional)', key: 'subs' },
      { name: 'Encoding (H.264/AAC)', key: 'encode' },
      { name: 'Output Verification', key: 'verify' },
    ],
    metrics: ['Padding', 'Video codec', 'Audio codec', 'CRF', 'Preset']
  }
}

export default function PipelineVisualizer({ 
  stages, 
  currentStage, 
  stageProgress, 
  overallProgress, 
  status,
  elapsedTime,
  expandedStage,
  onExpandStage
}) {
  const [hoveredStage, setHoveredStage] = useState(null)

  const getStageStatus = (index) => {
    if (status === 'completed') return 'completed'
    if (status === 'error' && index === currentStage) return 'error'
    if (index < currentStage) return 'completed'
    if (index === currentStage && status === 'running') return 'active'
    if (index === currentStage && status === 'paused') return 'paused'
    return 'pending'
  }

  const getProgress = (stageId) => {
    const stageStatus = getStageStatus(stages.findIndex(s => s.id === stageId))
    if (stageStatus === 'completed') return 100
    if (stageStatus === 'active' || stageStatus === 'paused') return stageProgress[stageId] || 0
    return 0
  }

  return (
    <div className="panel panel-glow scanline">
      <div className="p-5 border-b border-void-700/50 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
            <Zap className="w-5 h-5 text-cyber-400" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-void-50">NEURAL PIPELINE</h2>
            <p className="text-xs text-void-500 font-mono">4-STAGE PROCESSING • REAL-TIME TRACKING</p>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right">
            <p className="text-2xl font-bold text-cyber-400 font-mono">{overallProgress.toFixed(1)}%</p>
            <p className="text-xs text-void-500">OVERALL PROGRESS</p>
          </div>
          <div className="w-32 h-2 bg-void-800 rounded-full overflow-hidden">
            <div 
              className="progress-fill" 
              style={{ width: `${overallProgress}%` }}
            />
          </div>
        </div>
      </div>

      <div className="p-5">
        <div className="relative">
          {/* Connection line */}
          <div className="absolute left-10 top-0 bottom-0 w-0.5 bg-gradient-to-b from-cyber-500/30 via-cyber-500/10 to-void-700/20" />
          
          <div className="space-y-6">
            {stages.map((stage, index) => {
              const stageStatus = getStageStatus(index)
              const progress = getProgress(stage.id)
              const isExpanded = expandedStage === stage.id
              const Icon = STAGE_ICONS[stage.id]
              const details = STAGE_DETAILS[stage.id]
              
              return (
                <div 
                  key={stage.id}
                  className="relative"
                  onMouseEnter={() => setHoveredStage(stage.id)}
                  onMouseLeave={() => setHoveredStage(null)}
                >
                  {/* Stage Node */}
                  <div className="flex items-start gap-4">
                    <div className="relative flex-shrink-0">
                      <div className={clsx(
                        'w-5 h-5 rounded-full border-4 flex items-center justify-center transition-all duration-300 z-10',
                        stageStatus === 'completed' && 'bg-cyber-500 border-cyber-500 shadow-[0_0_15px_rgba(34,197,94,0.5)]',
                        stageStatus === 'active' && 'bg-void-900 border-cyber-500 animate-pulse shadow-[0_0_20px_rgba(34,197,94,0.6)]',
                        stageStatus === 'paused' && 'bg-void-900 border-yellow-500 shadow-[0_0_15px_rgba(245,158,11,0.5)]',
                        stageStatus === 'error' && 'bg-void-900 border-red-500 shadow-[0_0_15px_rgba(239,68,68,0.5)]',
                        stageStatus === 'pending' && 'bg-void-800 border-void-600',
                      )}>
                        {stageStatus === 'completed' ? (
                          <CheckCircle className="w-3 h-3 text-void-950" />
                        ) : stageStatus === 'active' ? (
                          <Loader2 className="w-3 h-3 text-cyber-400 animate-spin" />
                        ) : stageStatus === 'error' ? (
                          <AlertCircle className="w-3 h-3 text-red-400" />
                        ) : (
                          <Icon className={clsx('w-3 h-3', 
                            stageStatus === 'pending' ? 'text-void-500' : 'text-cyber-400'
                          )} />
                        )}
                      </div>
                      
                      {/* Pulse ring for active */}
                      {stageStatus === 'active' && (
                        <div className="absolute inset-0 rounded-full border-2 border-cyber-500/50 animate-[pulse_1.5s_ease-out_infinite]" />
                      )}
                    </div>

                    {/* Stage Info */}
                    <div className="flex-1 min-w-0 pt-1">
                      <div className="flex items-center gap-3">
                        <div className="flex items-center gap-2">
                          <Icon className={clsx('w-5 h-5', 
                            stageStatus === 'completed' ? 'text-cyber-400' :
                            stageStatus === 'active' ? 'text-cyber-400' :
                            stageStatus === 'error' ? 'text-red-400' :
                            'text-void-500'
                          )} />
                          <div>
                            <p className={clsx('font-bold text-sm', 
                              stageStatus === 'completed' ? 'text-cyber-400' :
                              stageStatus === 'active' ? 'text-cyber-400' :
                              stageStatus === 'error' ? 'text-red-400' :
                              'text-void-400'
                            )}>
                              {stage.name}
                            </p>
                            <p className="text-xs text-void-500">{stage.desc}</p>
                          </div>
                        </div>
                        
                        <div className="flex items-center gap-2 ml-auto">
                          <span className={clsx(
                            'px-2 py-0.5 rounded-full text-xs font-mono font-medium',
                            stageStatus === 'completed' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30',
                            stageStatus === 'active' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30 animate-pulse',
                            stageStatus === 'paused' && 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30',
                            stageStatus === 'error' && 'bg-red-500/20 text-red-400 border border-red-500/30',
                            stageStatus === 'pending' && 'bg-void-800 text-void-500 border border-void-600',
                          )}>
                            {stageStatus === 'completed' ? 'DONE' : 
                             stageStatus === 'active' ? `${progress.toFixed(0)}%` :
                             stageStatus === 'paused' ? 'PAUSED' :
                             stageStatus === 'error' ? 'ERROR' : 'PENDING'}
                          </span>
                          
                          <button
                            onClick={() => onExpandStage(isExpanded ? null : stage.id)}
                            className="p-1.5 rounded-lg hover:bg-void-800 transition-colors text-void-500 hover:text-cyber-400"
                            aria-label={isExpanded ? 'Collapse' : 'Expand'}
                          >
                            {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                          </button>
                        </div>
                      </div>

                      {/* Progress Bar */}
                      <div className="mt-3 flex items-center gap-3">
                        <div className="flex-1 progress-track">
                          <div 
                            className="progress-fill"
                            style={{ width: `${progress}%` }}
                          />
                        </div>
                        <span className="text-xs font-mono text-void-500 w-10 text-right">
                          {progress.toFixed(0)}%
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Expanded Details */}
                  {isExpanded && (
                    <div className="ml-14 mt-4 pt-4 border-l-2 border-cyber-500/20 pl-4 animate-slide-up">
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {/* Steps */}
                        <div className="space-y-2">
                          <p className="text-xs font-medium text-void-400 uppercase tracking-wider">EXECUTION STEPS</p>
                          {details.steps.map((step, stepIndex) => {
                            const stepStatus = stageStatus === 'completed' ? 'completed' :
                                              stageStatus === 'active' && stepIndex <= Math.floor(progress / 20) ? 'active' :
                                              stageStatus === 'active' && stepIndex === Math.floor(progress / 20) ? 'current' : 'pending'
                            
                            return (
                              <div key={step.key} className="flex items-center gap-3 p-2 rounded-lg bg-void-800/50 transition-colors">
                                <div className={clsx(
                                  'w-2 h-2 rounded-full flex-shrink-0',
                                  stepStatus === 'completed' && 'bg-cyber-500',
                                  stepStatus === 'current' && 'bg-cyber-500 animate-pulse',
                                  stepStatus === 'active' && 'bg-blue-400',
                                  stepStatus === 'pending' && 'bg-void-600',
                                )} />
                                <span className={clsx('text-sm font-mono',
                                  stepStatus === 'completed' && 'text-cyber-400',
                                  stepStatus === 'current' && 'text-cyber-400',
                                  stepStatus === 'active' && 'text-blue-400',
                                  stepStatus === 'pending' && 'text-void-500',
                                )}>
                                  {step.name}
                                </span>
                              </div>
                            )
                          })}
                        </div>

                        {/* Metrics */}
                        <div className="space-y-2">
                          <p className="text-xs font-medium text-void-400 uppercase tracking-wider">PARAMETERS</p>
                          {details.metrics.map((metric, i) => (
                            <div key={i} className="flex items-center justify-between p-2 rounded-lg bg-void-800/50">
                              <span className="text-xs text-void-500 font-mono">{metric}</span>
                              <span className="text-xs text-void-400 font-mono">—</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      </div>

      {/* Status Bar */}
      <div className="px-5 py-3 border-t border-void-700/50 flex items-center justify-between text-xs">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5 text-void-500">
            <Clock className="w-3 h-3" />
            <span className="font-mono text-void-400">ELAPSED: {elapsedTime > 0 ? `${Math.floor(elapsedTime / 60000)}m ${Math.floor((elapsedTime % 60000) / 1000)}s` : '00:00'}</span>
          </span>
          <span className="flex items-center gap-1.5 text-void-500">
            <Cpu className="w-3 h-3" />
            <span className="font-mono text-void-400">CPU: {status === 'running' ? 'ACTIVE' : 'IDLE'}</span>
          </span>
          <span className="flex items-center gap-1.5 text-void-500">
            <Database className="w-3 h-3" />
            <span className="font-mono text-void-400">CACHE: READY</span>
          </span>
        </div>
        <span className={clsx(
          'px-3 py-1 rounded-full text-xs font-mono font-medium',
          status === 'running' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30',
          status === 'paused' && 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30',
          status === 'completed' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30',
          status === 'error' && 'bg-red-500/20 text-red-400 border border-red-500/30',
          status === 'idle' && 'bg-void-800 text-void-500 border border-void-600',
        )}>
          {status.toUpperCase()}
        </span>
      </div>
    </div>
  )
}