import { useState } from 'react'
import { 
  FileAudio, Mic, BrainCircuit, Scissors, 
  Loader2, CheckCircle, AlertCircle, Clock, TrendingUp
} from 'lucide-react'
import { clsx } from 'clsx'

const STAGE_CONFIG = {
  ingest: { icon: FileAudio, label: 'INGEST', color: 'cyan', bg: 'bg-cyan-500' },
  transcribe: { icon: Mic, label: 'TRANSCRIBE', color: 'blue', bg: 'bg-blue-500' },
  analyze: { icon: BrainCircuit, label: 'ANALYZE', color: 'purple', bg: 'bg-purple-500' },
  cut: { icon: Scissors, label: 'CUT', color: 'green', bg: 'bg-green-500' },
}

export default function ProgressBars({ stages, currentStage, stageProgress, overallProgress, status }) {
  const [viewMode, setViewMode] = useState('detailed') // detailed, compact, minimal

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

  const renderDetailed = () => (
    <div className="space-y-4">
      {stages.map((stage, index) => {
        const stageStatus = getStageStatus(index)
        const progress = getProgress(stage.id)
        const config = STAGE_CONFIG[stage.id]
        const Icon = config.icon

        return (
          <div key={stage.id} className="panel panel-glow overflow-hidden" style={{ 
            borderColor: stageStatus === 'active' ? 'rgba(34,197,94,0.5)' : 
                       stageStatus === 'completed' ? 'rgba(34,197,94,0.3)' : 'transparent'
          }}>
            <div className="p-4">
              <div className="flex items-center gap-4">
                <div className={clsx(
                  'w-12 h-12 rounded-xl flex items-center justify-center flex-shrink-0',
                  stageStatus === 'completed' && 'bg-cyber-500/20 border border-cyber-500/30',
                  stageStatus === 'active' && 'bg-cyber-500/20 border border-cyber-500/50 animate-pulse',
                  stageStatus === 'paused' && 'bg-yellow-500/20 border border-yellow-500/30',
                  stageStatus === 'error' && 'bg-red-500/20 border border-red-500/30',
                  stageStatus === 'pending' && 'bg-void-800 border border-void-600',
                )}>
                  <Icon className={clsx('w-6 h-6',
                    stageStatus === 'completed' && 'text-cyber-400',
                    stageStatus === 'active' && 'text-cyber-400',
                    stageStatus === 'paused' && 'text-yellow-400',
                    stageStatus === 'error' && 'text-red-400',
                    stageStatus === 'pending' && 'text-void-500',
                  )} />
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center gap-2">
                      <span className={clsx('font-bold text-sm',
                        stageStatus === 'completed' && 'text-cyber-400',
                        stageStatus === 'active' && 'text-cyber-400',
                        stageStatus === 'error' && 'text-red-400',
                        stageStatus === 'pending' && 'text-void-400',
                      )}>
                        {config.label}
                      </span>
                      <span className={clsx(
                        'px-2 py-0.5 rounded-full text-xs font-mono font-medium',
                        stageStatus === 'completed' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30',
                        stageStatus === 'active' && 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30',
                        stageStatus === 'paused' && 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30',
                        stageStatus === 'error' && 'bg-red-500/20 text-red-400 border border-red-500/30',
                        stageStatus === 'pending' && 'bg-void-800 text-void-500 border border-void-600',
                      )}>
                        {stageStatus === 'completed' ? 'COMPLETE' : 
                         stageStatus === 'active' ? 'PROCESSING' :
                         stageStatus === 'paused' ? 'PAUSED' :
                         stageStatus === 'error' ? 'FAILED' : 'QUEUED'}
                      </span>
                    </div>
                    <span className="text-xs font-mono text-void-500">{progress.toFixed(1)}%</span>
                  </div>

                  <div className="relative">
                    <div className="progress-track h-3">
                      <div 
                        className="progress-fill h-full rounded-full"
                        style={{ 
                          width: `${progress}%`,
                          background: stageStatus === 'active' 
                            ? 'linear-gradient(90deg, #22c55e, #4ade80, #22c55e)' 
                            : stageStatus === 'completed'
                            ? 'linear-gradient(90deg, #16a34a, #22c55e)'
                            : stageStatus === 'error'
                            ? 'linear-gradient(90deg, #ef4444, #f87171)'
                            : 'linear-gradient(90deg, #334155, #475569)'
                        }}
                      />
                    </div>
                    
                    {/* Progress markers */}
                    {[25, 50, 75].map(marker => (
                      <div 
                        key={marker}
                        className="absolute top-0 bottom-0 w-px bg-void-700/50"
                        style={{ left: `${marker}%` }}
                      />
                    ))}
                  </div>
                </div>

                {/* Time estimate */}
                <div className="flex items-center gap-1.5 text-xs text-void-500 font-mono">
                  <Clock className="w-3 h-3" />
                  <span>{stageStatus === 'completed' ? '✓' : stageStatus === 'active' ? '~' : '—'}</span>
                </div>
              </div>

              {/* Sub-progress for active stage */}
              {stageStatus === 'active' && viewMode === 'detailed' && (
                <div className="mt-4 pt-4 border-t border-void-700/30 animate-slide-up">
                  <p className="text-xs text-void-500 mb-3 font-mono uppercase tracking-wider">SUB-TASKS</p>
                  <div className="grid grid-cols-2 gap-3">
                    {getSubTasks(stage.id).map((task, i) => {
                      const taskProgress = Math.min(100, Math.max(0, progress - i * 20) * 1.25)
                      const isActive = taskProgress > 0 && taskProgress < 100
                      const isDone = taskProgress >= 100
                      
                      return (
                        <div key={task} className="flex items-center gap-2 p-2 rounded-lg bg-void-800/50">
                          <div className={clsx(
                            'w-2 h-2 rounded-full flex-shrink-0',
                            isDone && 'bg-cyber-500',
                            isActive && 'bg-cyber-500 animate-pulse',
                            !isDone && !isActive && 'bg-void-600',
                          )} />
                          <span className={clsx('text-xs font-mono',
                            isDone && 'text-cyber-400',
                            isActive && 'text-cyber-400',
                            !isDone && !isActive && 'text-void-500',
                          )}>
                            {task}
                          </span>
                          <div className="flex-1 h-1.5 bg-void-700 rounded-full overflow-hidden ml-2">
                            <div 
                              className="h-full bg-cyber-500/50 rounded-full transition-all duration-300"
                              style={{ width: `${Math.min(100, taskProgress)}%` }}
                            />
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )

  const renderCompact = () => (
    <div className="panel panel-glow p-4">
      <div className="flex items-center justify-between mb-4">
        <h3 className="font-bold text-void-50">STAGE PROGRESS</h3>
        <select 
          value={viewMode} 
          onChange={(e) => setViewMode(e.target.value)}
          className="input-field w-auto px-3 py-1.5 text-xs"
        >
          <option value="detailed">Detailed</option>
          <option value="compact">Compact</option>
          <option value="minimal">Minimal</option>
        </select>
      </div>
      
      <div className="space-y-3">
        {stages.map((stage, index) => {
          const stageStatus = getStageStatus(index)
          const progress = getProgress(stage.id)
          const config = STAGE_CONFIG[stage.id]
          const Icon = config.icon

          return (
            <div key={stage.id} className="flex items-center gap-3 p-3 rounded-xl bg-void-800/50 transition-all">
              <div className={clsx(
                'w-10 h-10 rounded-lg flex items-center justify-center flex-shrink-0',
                stageStatus === 'completed' && 'bg-cyber-500/20 border border-cyber-500/30',
                stageStatus === 'active' && 'bg-cyber-500/20 border border-cyber-500/50',
                stageStatus === 'error' && 'bg-red-500/20 border border-red-500/30',
                stageStatus === 'pending' && 'bg-void-700 border border-void-600',
              )}>
                <Icon className={clsx('w-5 h-5',
                  stageStatus === 'completed' && 'text-cyber-400',
                  stageStatus === 'active' && 'text-cyber-400',
                  stageStatus === 'error' && 'text-red-400',
                  stageStatus === 'pending' && 'text-void-500',
                )} />
              </div>
              
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between mb-1">
                  <span className={clsx('font-medium text-sm',
                    stageStatus === 'completed' && 'text-cyber-400',
                    stageStatus === 'active' && 'text-cyber-400',
                    stageStatus === 'error' && 'text-red-400',
                    stageStatus === 'pending' && 'text-void-400',
                  )}>
                    {config.label}
                  </span>
                  <span className="text-xs font-mono text-void-500">{progress.toFixed(0)}%</span>
                </div>
                <div className="progress-track h-1.5">
                  <div 
                    className="progress-fill h-full"
                    style={{ width: `${progress}%` }}
                  />
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )

  const renderMinimal = () => (
    <div className="panel panel-glow p-4">
      <div className="flex items-center gap-4">
        <div className="flex-1">
          <div className="flex items-center justify-between mb-2">
            <span className="font-bold text-void-50">OVERALL</span>
            <span className="text-lg font-bold font-mono text-cyber-400">{overallProgress.toFixed(1)}%</span>
          </div>
          <div className="progress-track h-4">
            <div 
              className="progress-fill h-full"
              style={{ width: `${overallProgress}%` }}
            />
          </div>
        </div>
        <div className="flex items-center gap-2">
          {stages.map((stage, index) => {
            const stageStatus = getStageStatus(index)
            const config = STAGE_CONFIG[stage.id]
            const Icon = config.icon
            
            return (
              <div key={stage.id} className={clsx(
                'w-10 h-10 rounded-lg flex items-center justify-center transition-all',
                stageStatus === 'completed' && 'bg-cyber-500/20 border border-cyber-500/30',
                stageStatus === 'active' && 'bg-cyber-500/20 border border-cyber-500/50 animate-pulse',
                stageStatus === 'error' && 'bg-red-500/20 border border-red-500/30',
                stageStatus === 'pending' && 'bg-void-700 border border-void-600',
              )}>
                <Icon className={clsx('w-5 h-5',
                  stageStatus === 'completed' && 'text-cyber-400',
                  stageStatus === 'active' && 'text-cyber-400',
                  stageStatus === 'error' && 'text-red-400',
                  stageStatus === 'pending' && 'text-void-500',
                )} />
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )

  const getSubTasks = (stageId) => {
    const tasks = {
      ingest: ['Detect Format', 'Extract Audio', 'Convert WAV', 'Create Job Dir'],
      transcribe: ['Load Model', 'VAD Filter', 'Beam Decode', 'Align Words', 'Gen SRT'],
      analyze: ['Chunk Text', 'LLM Inference', 'Validate JSON', 'Dedup Cuts', 'Filter Score'],
      cut: ['Calc Times', 'Stream Copy', 'Burn Subs', 'Encode Video', 'Verify Out'],
    }
    return tasks[stageId] || []
  }

  if (viewMode === 'minimal') return renderMinimal()
  if (viewMode === 'compact') return renderCompact()
  return renderDetailed()
}