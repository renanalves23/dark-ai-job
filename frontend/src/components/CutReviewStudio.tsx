import { useEffect, useRef, useState } from 'react'
import { Check, Eye, Play, Scissors, X } from 'lucide-react'
import { clsx } from 'clsx'
import type { CuratedCut, Job } from '../types/domain'
import { formatTimestamp } from '../utils/formatters'

const LABEL_BADGE_MAP: Record<string, string> = {
  funny: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30',
  insightful: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  story: 'bg-purple-500/20 text-purple-400 border-purple-500/30',
  controversial: 'bg-red-500/20 text-red-400 border-red-500/30',
  highlight: 'bg-cyber-500/20 text-cyber-400 border-cyber-500/30',
}

interface CutReviewStudioProps {
  job: Job
  onSubmitReview: (
    cuts: CuratedCut[],
    burnSubtitles: boolean,
    padSeconds: number,
  ) => Promise<void>
}

export default function CutReviewStudio({
  job,
  onSubmitReview,
}: CutReviewStudioProps) {
  const [draftCuts, setDraftCuts] = useState<CuratedCut[]>(job.curated_cuts)
  const [burnSubs, setBurnSubs] = useState<boolean>(job.config.burn_subtitles)
  const [padSeconds, setPadSeconds] = useState<number>(job.config.pad_seconds)
  const [previewWindow, setPreviewWindow] = useState<{ start: number; end: number } | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const videoRef = useRef<HTMLVideoElement | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)

  useEffect(() => {
    setDraftCuts(job.curated_cuts)
    setBurnSubs(job.config.burn_subtitles)
    setPadSeconds(job.config.pad_seconds)
  }, [job.job_id, job.curated_cuts, job.config.burn_subtitles, job.config.pad_seconds])

  const approvedCount = draftCuts.filter((c) => c.approved).length
  const isVideoPreview = job.media_type === 'video'

  const updateCut = (index: number, patch: Partial<CuratedCut>) => {
    setDraftCuts((prev) =>
      prev.map((c, idx) => (idx === index ? { ...c, ...patch } : c)),
    )
  }

  const handlePreviewCut = (cut: CuratedCut) => {
    setPreviewWindow({ start: cut.adjusted_start, end: cut.adjusted_end })
    const el = isVideoPreview ? videoRef.current : audioRef.current
    if (el) {
      el.currentTime = Math.max(0, cut.adjusted_start)
      void el.play()
    }
  }

  const handleTimeUpdate = () => {
    if (!previewWindow) return
    const el = isVideoPreview ? videoRef.current : audioRef.current
    if (el && el.currentTime >= previewWindow.end) {
      el.pause()
      setPreviewWindow(null)
    }
  }

  const handleRenderApproved = async () => {
    setIsSubmitting(true)
    try {
      await onSubmitReview(draftCuts, burnSubs, padSeconds)
    } finally {
      setIsSubmitting(false)
    }
  }

  if (draftCuts.length === 0) {
    if (job.status !== 'awaiting_review') {
      return null
    }
    return (
      <div className="panel panel-glow border-yellow-500/40 p-6 space-y-2">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-yellow-500/15 rounded-xl border border-yellow-500/30">
            <Eye className="w-5 h-5 text-yellow-400" />
          </div>
          <div>
            <h2 className="text-base font-bold text-void-50">
              CUT CURATION STUDIO (0 CANDIDATE CUTS)
            </h2>
            <p className="text-xs text-void-400">
              No candidate cuts were found for this job. Re-run analysis from Mission Control
              (or lower <span className="font-mono text-void-200">Min Score</span>) to generate cuts for review.
            </p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="panel panel-glow border-yellow-500/40">
      <div className="p-5 border-b border-void-700/50 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-yellow-500/15 rounded-xl border border-yellow-500/30">
            <Eye className="w-5 h-5 text-yellow-400" />
          </div>
          <div>
            <h2 className="text-base font-bold text-void-50">
              CUT CURATION STUDIO ({approvedCount}/{draftCuts.length} APPROVED)
            </h2>
            <p className="text-xs text-void-400">
              Preview source media, fine-tune start/end timestamps &amp; titles, then render clips.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs font-mono text-void-300 cursor-pointer">
            <input
              type="checkbox"
              checked={burnSubs}
              onChange={(e) => setBurnSubs(e.target.checked)}
              className="w-4 h-4 rounded border-void-600 bg-void-800 text-cyber-500"
            />
            <span>BURN SRT</span>
          </label>

          <button
            type="button"
            disabled={approvedCount === 0 || isSubmitting || job.status === 'running'}
            onClick={() => void handleRenderApproved()}
            className={clsx(
              'flex items-center gap-2 px-5 py-2.5 rounded-xl font-bold text-xs font-mono transition-all',
              approvedCount > 0 && !isSubmitting
                ? 'bg-gradient-to-r from-cyber-500 to-cyber-600 text-void-950 hover:from-cyber-400 hover:to-cyber-500 shadow-[0_0_20px_rgba(34,197,94,0.35)]'
                : 'bg-void-800 text-void-500 border border-void-700 cursor-not-allowed',
            )}
          >
            <Scissors className="w-4 h-4" />
            <span>
              {isSubmitting
                ? 'RENDERING...'
                : `RENDER ${approvedCount} APPROVED CLIP${approvedCount === 1 ? '' : 'S'}`}
            </span>
          </button>
        </div>
      </div>

      {/* Source Media Player for Cut Verification */}
      <div className="p-5 border-b border-void-700/50 bg-void-950/60">
        {isVideoPreview ? (
          <video
            ref={videoRef}
            src={job.source_stream_url}
            controls
            preload="metadata"
            onTimeUpdate={handleTimeUpdate}
            className="w-full max-h-72 rounded-xl bg-black border border-void-700"
          />
        ) : (
          <audio
            ref={audioRef}
            src={job.source_stream_url}
            controls
            preload="metadata"
            onTimeUpdate={handleTimeUpdate}
            className="w-full"
          />
        )}
        {previewWindow && (
          <p className="text-xs font-mono text-cyber-400 mt-2">
            Previewing window: {formatTimestamp(previewWindow.start)} →{' '}
            {formatTimestamp(previewWindow.end)} (auto-pauses at end)
          </p>
        )}
      </div>

      {/* Editable Cut Cards */}
      <div className="p-5 space-y-3 max-h-[520px] overflow-y-auto">
        {draftCuts.map((cut, idx) => {
          const badgeStyle = LABEL_BADGE_MAP[cut.label] ?? LABEL_BADGE_MAP.highlight
          const duration = Math.max(0, cut.adjusted_end - cut.adjusted_start)

          return (
            <div
              key={cut.id ?? idx}
              className={clsx(
                'p-4 rounded-xl border transition-all space-y-3',
                cut.approved
                  ? 'bg-void-800/50 border-cyber-500/30'
                  : 'bg-void-900/40 border-void-700/60 opacity-60',
              )}
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 flex-1 min-w-[220px]">
                  <button
                    type="button"
                    onClick={() => updateCut(idx, { approved: !cut.approved })}
                    className={clsx(
                      'p-2 rounded-lg border transition-colors',
                      cut.approved
                        ? 'bg-cyber-500/20 border-cyber-500/40 text-cyber-400'
                        : 'bg-void-800 border-void-600 text-void-500',
                    )}
                    title={cut.approved ? 'Approved (click to exclude)' : 'Excluded (click to approve)'}
                  >
                    {cut.approved ? <Check className="w-4 h-4" /> : <X className="w-4 h-4" />}
                  </button>

                  <input
                    type="text"
                    value={cut.title}
                    onChange={(e) => updateCut(idx, { title: e.target.value })}
                    className="input-field py-1.5 px-3 text-sm font-bold flex-1"
                  />
                </div>

                <div className="flex items-center gap-2">
                  <span
                    className={clsx(
                      'px-2.5 py-0.5 rounded-full text-xs font-mono border uppercase',
                      badgeStyle,
                    )}
                  >
                    {cut.label}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-mono bg-void-900 border border-void-600 text-cyber-400">
                    {cut.score}/10
                  </span>
                  <button
                    type="button"
                    onClick={() => handlePreviewCut(cut)}
                    className="btn-secondary py-1.5 px-3 text-xs flex items-center gap-1.5"
                  >
                    <Play className="w-3.5 h-3.5 text-cyber-400" />
                    <span>PREVIEW</span>
                  </button>
                </div>
              </div>

              <p className="text-xs text-void-400">{cut.reason}</p>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1 text-xs font-mono">
                <div className="flex items-center justify-between gap-2 p-2 rounded-lg bg-void-900/70 border border-void-700">
                  <span className="text-void-400">START (s)</span>
                  <input
                    type="number"
                    step={0.5}
                    min={0}
                    value={cut.adjusted_start}
                    onChange={(e) =>
                      updateCut(idx, { adjusted_start: Math.max(0, Number(e.target.value)) })
                    }
                    className="w-24 bg-void-800 border border-void-600 rounded px-2 py-1 text-right text-cyber-400"
                  />
                </div>

                <div className="flex items-center justify-between gap-2 p-2 rounded-lg bg-void-900/70 border border-void-700">
                  <span className="text-void-400">END (s)</span>
                  <input
                    type="number"
                    step={0.5}
                    min={0}
                    value={cut.adjusted_end}
                    onChange={(e) =>
                      updateCut(idx, { adjusted_end: Math.max(0, Number(e.target.value)) })
                    }
                    className="w-24 bg-void-800 border border-void-600 rounded px-2 py-1 text-right text-cyber-400"
                  />
                </div>

                <div className="flex items-center justify-between p-2 rounded-lg bg-void-900/70 border border-void-700">
                  <span className="text-void-400">DURATION</span>
                  <span className="text-void-100 font-bold">{duration.toFixed(1)}s</span>
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
