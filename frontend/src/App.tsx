import { useState } from 'react'
import { AlertCircle, BrainCircuit, History, Share2, X } from 'lucide-react'
import { clsx } from 'clsx'
import ClipGallery from './components/ClipGallery'
import ControlPanel from './components/ControlPanel'
import CutReviewStudio from './components/CutReviewStudio'
import LogConsole from './components/LogConsole'
import PipelineVisualizer from './components/PipelineVisualizer'
import PublishingHub from './components/publishing/PublishingHub'
import QuickPublishModal from './components/publishing/QuickPublishModal'
import SourceMediaPanel from './components/SourceMediaPanel'
import StatsPanel from './components/StatsPanel'
import { useDashboard } from './hooks/useDashboard'
import { useRoute } from './hooks/useRoute'
import type { RenderedClip } from './types/domain'

const EMPTY_STATS = {
  duration: 0,
  segments: 0,
  cuts_found: 0,
  clips_created: 0,
  processing_ms: 0,
}

export default function App() {
  const { path, search, navigate } = useRoute()
  const [publishClipTarget, setPublishClipTarget] = useState<RenderedClip | null>(null)
  const {
    isConnected,
    mediaItems,
    selectedMedia,
    setSelectedMedia,
    jobs,
    activeJob,
    activeJobId,
    setActiveJobId,
    config,
    profiles,
    llmOptions,
    updateConfigField,
    uploadProgress,
    uiError,
    setUiError,
    elapsedMs,
    refreshAll,
    handleUpload,
    handleStartJob,
    handleCancelJob,
    handleSubmitReview,
    handleDeriveShorts,
    clearActiveJobLogs,
  } = useDashboard()

  const activeError = uiError || activeJob?.error || null
  const isJobBusy =
    activeJob?.status === 'queued' || activeJob?.status === 'running'
  const showReviewStudio =
    Boolean(activeJob) &&
    (activeJob?.status === 'awaiting_review' ||
      (activeJob?.status === 'completed' &&
        (activeJob?.curated_cuts.length ?? 0) > 0))

  return (
    <div className="min-h-screen bg-void-950 flex flex-col">
      <div className="fixed inset-0 pointer-events-none bg-[size:60px_60px] bg-[linear-gradient(rgba(34,197,94,0.03)_1px,transparent_1px),linear-gradient(90deg,rgba(34,197,94,0.03)_1px,transparent_1px)]" />

      {/* Header */}
      <header className="relative z-10 border-b border-void-700/50 bg-void-900/80 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="relative p-2.5 bg-cyber-500/15 rounded-xl border border-cyber-500/30">
              <BrainCircuit className="w-7 h-7 text-cyber-400" />
            </div>
            <div>
              <h1 className="text-lg font-bold text-void-50 tracking-tight">
                CUTS MAKER AI
              </h1>
              <p className="text-xs text-void-400 font-mono">
                UNIFIED LOCAL PIPELINE • REST + SSE ENGINE
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <nav className="flex items-center gap-1 p-1 rounded-xl bg-void-800/70 border border-void-700">
              <button
                type="button"
                onClick={() => navigate('/')}
                className={clsx(
                  'px-3 py-1.5 rounded-lg text-xs font-mono font-semibold transition-colors',
                  path === '/'
                    ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30'
                    : 'text-void-400 hover:text-void-200',
                )}
              >
                Pipeline
              </button>
              <button
                type="button"
                onClick={() => navigate('/publishing')}
                className={clsx(
                  'px-3 py-1.5 rounded-lg text-xs font-mono font-semibold inline-flex items-center gap-1.5 transition-colors',
                  path === '/publishing'
                    ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30'
                    : 'text-void-400 hover:text-void-200',
                )}
              >
                <Share2 className="w-3.5 h-3.5" />
                <span>Publicação</span>
              </button>
            </nav>

            {jobs.length > 0 && path === '/' && (
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-void-800/70 border border-void-700">
                <History className="w-4 h-4 text-cyber-400" />
                <select
                  value={activeJobId ?? ''}
                  onChange={(e) => setActiveJobId(e.target.value)}
                  className="bg-transparent text-xs font-mono text-void-100 focus:outline-none"
                >
                  {jobs.map((j) => (
                    <option key={j.job_id} value={j.job_id} className="bg-void-900">
                      {j.source_name} [{j.status}]
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div
              className={clsx(
                'flex items-center gap-2 px-3 py-1.5 rounded-full border text-xs font-mono font-semibold',
                isConnected
                  ? 'bg-cyber-500/10 border-cyber-500/30 text-cyber-400'
                  : 'bg-red-500/10 border-red-500/30 text-red-400',
              )}
            >
              <span
                className={clsx(
                  'w-2 h-2 rounded-full',
                  isConnected ? 'bg-cyber-500 animate-pulse' : 'bg-red-500',
                )}
              />
              <span>{isConnected ? 'API ONLINE' : 'API OFFLINE'}</span>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="relative z-10 flex-1 max-w-7xl w-full mx-auto px-6 py-6 space-y-6">
        {activeError && (
          <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/40 flex items-center justify-between gap-3 text-red-300 text-sm">
            <div className="flex items-center gap-2.5">
              <AlertCircle className="w-5 h-5 text-red-400 shrink-0" />
              <span className="font-mono">{activeError}</span>
            </div>
            {uiError && (
              <button
                type="button"
                onClick={() => setUiError(null)}
                className="p-1 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>
        )}

        {path === '/publishing' ? (
          <PublishingHub jobs={jobs} search={search} />
        ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left Column */}
          <div className="lg:col-span-8 space-y-6">
            <SourceMediaPanel
              mediaItems={mediaItems}
              selectedMedia={selectedMedia}
              onSelectMedia={setSelectedMedia}
              onUploadFile={handleUpload}
              onRefresh={refreshAll}
              uploadProgress={uploadProgress}
              disabled={isJobBusy}
            />

            <PipelineVisualizer
              job={activeJob}
              fallbackConfig={config}
              elapsedMs={elapsedMs}
            />

            {showReviewStudio && activeJob && (
              <CutReviewStudio
                job={activeJob}
                onSubmitReview={handleSubmitReview}
              />
            )}

            {activeJob && (
              <ClipGallery
                clips={activeJob.rendered_clips}
                onPublishClip={(clip) => setPublishClipTarget(clip)}
                onDeriveShorts={handleDeriveShorts}
              />
            )}

            <LogConsole
              logs={activeJob?.logs ?? []}
              onClear={clearActiveJobLogs}
            />
          </div>

          {/* Right Column */}
          <div className="lg:col-span-4 space-y-6">
            <ControlPanel
              activeStatus={activeJob?.status ?? null}
              config={config}
              profiles={profiles}
              llmOptions={llmOptions}
              selectedMedia={selectedMedia}
              onConfigChange={updateConfigField}
              onStart={handleStartJob}
              onCancel={handleCancelJob}
            />

            <StatsPanel
              stats={activeJob?.stats ?? EMPTY_STATS}
              elapsedMs={elapsedMs}
            />
          </div>
        </div>
        )}
      </main>

      {publishClipTarget && activeJob && (
        <QuickPublishModal
          jobId={activeJob.job_id}
          clip={publishClipTarget}
          onClose={() => setPublishClipTarget(null)}
          onSuccessGoToQueue={() => navigate('/publishing?tab=queue')}
          onGoToAccounts={() => navigate('/publishing?tab=accounts')}
        />
      )}
    </div>
  )
}
