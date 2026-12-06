import { useState, useEffect, useCallback } from 'react'
import { 
  Play, Pause, Square, RotateCcw, FileAudio, FileVideo, 
  Mic, Brain, Scissors, CheckCircle, AlertCircle, Loader2,
  Settings, Terminal, Zap, BrainCircuit, 
  ChevronDown, ChevronUp, X, Maximize2, Minimize2,
  Copy, Download, Trash2, Eye, EyeOff
} from 'lucide-react'
import PipelineVisualizer from './components/PipelineVisualizer'
import ProgressBars from './components/ProgressBars'
import LogConsole from './components/LogConsole'
import StatsPanel from './components/StatsPanel'
import FileDropZone from './components/FileDropZone'
import ControlPanel from './components/ControlPanel'
import ClipGallery from './components/ClipGallery'
import { usePipeline } from './hooks/usePipeline'
import { formatTime, formatDuration } from './utils/formatters'

const STAGES = [
  { id: 'ingest', name: 'INGEST', icon: FileAudio, color: 'cyan', desc: 'Media detection & audio extraction' },
  { id: 'transcribe', name: 'TRANSCRIBE', icon: Mic, color: 'blue', desc: 'Whisper speech-to-text (offline)' },
  { id: 'analyze', name: 'ANALYZE', icon: BrainCircuit, color: 'purple', desc: 'LLM highlight detection' },
  { id: 'cut', name: 'CUT', icon: Scissors, color: 'green', desc: 'FFmpeg clip generation' },
]

function App() {
  const [isConnected, setIsConnected] = useState(false)
  const [selectedFile, setSelectedFile] = useState(null)
  const [pipelineState, setPipelineState] = useState({
    status: 'idle', // idle, running, paused, completed, error
    currentStage: 0,
    stageProgress: {},
    overallProgress: 0,
    logs: [],
    clips: [],
    stats: {
      duration: 0,
      segments: 0,
      cutsFound: 0,
      clipsCreated: 0,
      processingTime: 0,
    },
    config: {
      model: 'llama3.1:8b',
      minDuration: 15,
      maxDuration: 90,
      minScore: 6,
      burnSubs: false,
      whisperModel: './models/medium',
    }
  })
  const [showLogs, setShowLogs] = useState(true)
  const [showClips, setShowClips] = useState(false)
  const [expandedStage, setExpandedStage] = useState(null)
  const [startTime, setStartTime] = useState(null)

  const {
    connect,
    disconnect,
    startPipeline,
    pausePipeline,
    resumePipeline,
    stopPipeline,
    updateConfig,
  } = usePipeline({
    onStatusChange: (status) => setPipelineState(prev => ({ ...prev, status })),
    onStageChange: (stageIndex) => setPipelineState(prev => ({ ...prev, currentStage: stageIndex })),
    onProgress: (stageId, progress) => setPipelineState(prev => ({
      ...prev,
      stageProgress: { ...prev.stageProgress, [stageId]: progress },
      overallProgress: calculateOverallProgress(stageId, progress, prev.stageProgress)
    })),
    onLog: (log) => setPipelineState(prev => ({
      ...prev,
      logs: [...prev.logs, { ...log, timestamp: Date.now() }].slice(-500)
    })),
    onClip: (clip) => setPipelineState(prev => ({
      ...prev,
      clips: [...prev.clips, clip],
      stats: { ...prev.stats, clipsCreated: prev.stats.clipsCreated + 1 }
    })),
    onStats: (stats) => setPipelineState(prev => ({
      ...prev,
      stats: { ...prev.stats, ...stats }
    })),
    onComplete: (result) => {
      setPipelineState(prev => ({
        ...prev,
        status: 'completed',
        overallProgress: 100,
        clips: result.clips || [],
        stats: { ...prev.stats, ...result.stats }
      }))
      setShowClips(true)
    },
    onError: (error) => {
      setPipelineState(prev => ({
        ...prev,
        status: 'error',
        logs: [...prev.logs, { 
          type: 'error', 
          message: error.message || 'Unknown error', 
          timestamp: Date.now() 
        }]
      }))
    }
  })

  const calculateOverallProgress = (currentStageId, currentProgress, stageProgress) => {
    const stageIndex = STAGES.findIndex(s => s.id === currentStageId)
    const completedStages = stageIndex
    const stageWeight = 100 / STAGES.length
    return Math.min(100, completedStages * stageWeight + (currentProgress / 100) * stageWeight)
  }

  useEffect(() => {
    connect()
    return () => disconnect()
  }, [connect, disconnect])

  const handleFileSelect = useCallback((file) => {
    setSelectedFile(file)
    setPipelineState(prev => ({
      ...prev,
      status: 'idle',
      currentStage: 0,
      stageProgress: {},
      overallProgress: 0,
      logs: [],
      clips: [],
      stats: { ...prev.stats, duration: 0, segments: 0, cutsFound: 0, clipsCreated: 0, processingTime: 0 }
    }))
    setShowLogs(true)
    setShowClips(false)
    setStartTime(null)
  }, [])

  const handleStart = useCallback(async () => {
    if (!selectedFile) return
    setStartTime(Date.now())
    await startPipeline(selectedFile, pipelineState.config)
  }, [selectedFile, pipelineState.config, startPipeline])

  const handlePause = useCallback(() => {
    pausePipeline()
  }, [pausePipeline])

  const handleResume = useCallback(() => {
    resumePipeline()
  }, [resumePipeline])

  const handleStop = useCallback(() => {
    stopPipeline()
    setStartTime(null)
  }, [stopPipeline])

  const handleRetry = useCallback(() => {
    setPipelineState(prev => ({
      ...prev,
      status: 'idle',
      currentStage: 0,
      stageProgress: {},
      overallProgress: 0,
      logs: [],
      clips: [],
      stats: { ...prev.stats, cutsFound: 0, clipsCreated: 0, processingTime: 0 }
    }))
    setStartTime(null)
    handleStart()
  }, [handleStart])

  const handleConfigChange = useCallback((key, value) => {
    updateConfig(key, value)
    setPipelineState(prev => ({
      ...prev,
      config: { ...prev.config, [key]: value }
    }))
  }, [updateConfig])

  const elapsedTime = startTime ? Date.now() - startTime : 0

  return (
    <div className="min-h-screen bg-void-950">
      {/* Background grid */}
      <div className="fixed inset-0 bg-[size:60px_60px] bg-[linear-gradient(rgba(34,197,94,0.03)_1px,transparent_1px),linear-gradient(90deg,rgba(34,197,94,0.03)_1px,transparent_1px)]" />
      <div className="fixed inset-0 bg-[radial-gradient(ellipse_at_center,rgba(34,197,94,0.06)_0%,transparent_70%)]" />
      
      {/* Header */}
      <header className="relative z-10 border-b border-void-700/50 bg-void-900/80 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <div className="relative p-2 bg-gradient-to-br from-cyber-500/20 to-cyber-600/20 rounded-xl border border-cyber-500/30">
                <BrainCircuit className="w-8 h-8 text-cyber-400" />
                <div className="absolute -top-1 -right-1 w-3 h-3 bg-cyber-500 rounded-full animate-pulse" />
              </div>
              <div>
                <h1 className="text-xl font-bold text-void-50 tracking-tight">CUTS MAKER AI</h1>
                <p className="text-xs text-void-500 font-mono">NEURAL PIPELINE DASHBOARD v2.0</p>
              </div>
            </div>
            
            <div className="flex items-center gap-4">
              {/* Connection Status */}
              <div className={`flex items-center gap-2 px-3 py-1.5 rounded-full border text-xs font-mono font-medium ${
                isConnected 
                  ? 'bg-cyber-500/10 border-cyber-500/30 text-cyber-400' 
                  : 'bg-red-500/10 border-red-500/30 text-red-400'
              }`}>
                <div className={`w-2 h-2 rounded-full ${isConnected ? 'bg-cyber-500 animate-pulse' : 'bg-red-500'}`} />
                <span>{isConnected ? 'CONNECTED' : 'DISCONNECTED'}</span>
              </div>

              {/* Global Stats */}
              <div className="hidden md:flex items-center gap-6 px-4 py-2 bg-void-800/50 rounded-xl border border-void-700">
                <div className="text-center">
                  <p className="text-2xl font-bold text-cyber-400 font-mono">{pipelineState.stats.clipsCreated}</p>
                  <p className="text-xs text-void-500">CLIPS</p>
                </div>
                <div className="w-px h-8 bg-void-600" />
                <div className="text-center">
                  <p className="text-2xl font-bold text-blue-400 font-mono">{pipelineState.stats.segments}</p>
                  <p className="text-xs text-void-500">SEGMENTS</p>
                </div>
                <div className="w-px h-8 bg-void-600" />
                <div className="text-center">
                  <p className="text-2xl font-bold text-purple-400 font-mono">{pipelineState.stats.cutsFound}</p>
                  <p className="text-xs text-void-500">CUTS FOUND</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
          {/* Left Panel - Pipeline & Progress */}
          <div className="lg:col-span-3 space-y-6">
            {/* File Drop Zone */}
            <FileDropZone 
              onFileSelect={handleFileSelect}
              selectedFile={selectedFile}
              disabled={pipelineState.status === 'running'}
            />

            {/* Pipeline Visualizer */}
            <PipelineVisualizer
              stages={STAGES}
              currentStage={pipelineState.currentStage}
              stageProgress={pipelineState.stageProgress}
              overallProgress={pipelineState.overallProgress}
              status={pipelineState.status}
              elapsedTime={elapsedTime}
              expandedStage={expandedStage}
              onExpandStage={setExpandedStage}
            />

            {/* Progress Bars */}
            <ProgressBars
              stages={STAGES}
              currentStage={pipelineState.currentStage}
              stageProgress={pipelineState.stageProgress}
              overallProgress={pipelineState.overallProgress}
              status={pipelineState.status}
            />

            {/* Log Console */}
            {showLogs && (
              <LogConsole
                logs={pipelineState.logs}
                status={pipelineState.status}
                onToggle={() => setShowLogs(!showLogs)}
                expanded={showLogs}
              />
            )}
          </div>

          {/* Right Panel - Controls & Stats */}
          <div className="space-y-6">
            {/* Control Panel */}
            <ControlPanel
              status={pipelineState.status}
              config={pipelineState.config}
              onConfigChange={handleConfigChange}
              onStart={handleStart}
              onPause={handlePause}
              onResume={handleResume}
              onStop={handleStop}
              onRetry={handleRetry}
              disabled={!selectedFile}
              selectedFile={selectedFile}
            />

            {/* Stats Panel */}
            <StatsPanel
              stats={pipelineState.stats}
              elapsedTime={elapsedTime}
              status={pipelineState.status}
            />

            {/* Clip Gallery */}
            {showClips && pipelineState.clips.length > 0 && (
              <ClipGallery
                clips={pipelineState.clips}
                onToggle={() => setShowClips(!showClips)}
              />
            )}
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="relative z-10 border-t border-void-700/50 bg-void-900/80 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-6 py-3">
          <div className="flex items-center justify-between text-xs text-void-500">
            <span className="font-mono">CUTS MAKER AI • NEURAL PIPELINE DASHBOARD</span>
            <div className="flex items-center gap-4">
              <span>{new Date().toLocaleTimeString()}</span>
              <span className="font-mono text-cyber-400">{formatDuration(elapsedTime)}</span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  )
}

export default App