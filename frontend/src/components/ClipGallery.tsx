import { useState } from 'react'
import {
  Check,
  Copy,
  Download,
  Film,
  Play,
  Scissors,
  Share2,
  Smartphone,
  Sparkles,
  X,
} from 'lucide-react'
import { clsx } from 'clsx'
import type { CutFormat, RenderedClip } from '../types/domain'
import { formatTimestamp } from '../utils/formatters'

const LABEL_COLORS: Record<string, string> = {
  funny: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30',
  insightful: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  story: 'bg-purple-500/20 text-purple-400 border-purple-500/30',
  controversial: 'bg-red-500/20 text-red-400 border-red-500/30',
  highlight: 'bg-cyber-500/20 text-cyber-400 border-cyber-500/30',
}

const FORMAT_COLORS: Record<CutFormat, string> = {
  video_cut: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  short: 'bg-purple-500/15 text-purple-300 border-purple-500/30',
}

interface ClipGalleryProps {
  clips: RenderedClip[]
  onPublishClip?: (clip: RenderedClip) => void
  onDeriveShorts?: (clip: RenderedClip) => Promise<void>
}

export default function ClipGallery({
  clips,
  onPublishClip,
  onDeriveShorts,
}: ClipGalleryProps) {
  const [selectedClip, setSelectedClip] = useState<RenderedClip | null>(null)
  const [sortBy, setSortBy] = useState<'score' | 'time' | 'duration'>('score')
  const [copiedId, setCopiedId] = useState<number | null>(null)
  const [derivingClip, setDerivingClip] = useState<string | null>(null)

  if (clips.length === 0) {
    return null
  }

  const sortedClips = [...clips].sort((a, b) => {
    if (sortBy === 'score') return b.score - a.score
    if (sortBy === 'time') return a.start - b.start
    return b.duration - a.duration
  })

  const copyMetadata = async (clip: RenderedClip) => {
    const title = clip.youtube_title || clip.title
    const desc = clip.description || clip.reason
    const text = `${title}\n${formatTimestamp(clip.start)} - ${formatTimestamp(clip.end)} (${clip.duration.toFixed(1)}s) | ${clip.label.toUpperCase()} (${clip.score}/10)\n${desc}`
    await navigator.clipboard.writeText(text)
    setCopiedId(clip.id)
    window.setTimeout(() => setCopiedId(null), 1500)
  }

  const triggerDeriveShorts = async (clip: RenderedClip) => {
    if (!onDeriveShorts) return
    setDerivingClip(clip.name)
    try {
      await onDeriveShorts(clip)
    } finally {
      setDerivingClip(null)
    }
  }

  return (
    <div className="panel panel-glow">
      <div className="p-5 border-b border-void-700/50 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
            <Scissors className="w-5 h-5 text-cyber-400" />
          </div>
          <div>
            <h2 className="text-base font-bold text-void-50">
              RENDERED CLIPS ({clips.length})
            </h2>
            <p className="text-xs text-void-500 font-mono">
              VÍDEOS CORTE (16:9) &amp; SHORTS (9:16) • DERIVAR SHORTS &amp; PUBLICAR
            </p>
          </div>
        </div>

        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as 'score' | 'time' | 'duration')}
          className="input-field w-auto py-1.5 px-3 text-xs font-mono"
        >
          <option value="score">Sort: Highest Score</option>
          <option value="time">Sort: Timeline Order</option>
          <option value="duration">Sort: Longest Duration</option>
        </select>
      </div>

      <div className="p-5 grid grid-cols-1 md:grid-cols-2 gap-4">
        {sortedClips.map((clip) => {
          const cutFormat: CutFormat = clip.cut_format === 'short' ? 'short' : 'video_cut'
          const badgeStyle = LABEL_COLORS[clip.label] ?? LABEL_COLORS.highlight
          const formatStyle = FORMAT_COLORS[cutFormat]
          const isCopied = copiedId === clip.id
          const isDeriving = derivingClip === clip.name

          return (
            <div
              key={clip.name}
              className="p-4 rounded-xl bg-void-800/40 border border-void-700 hover:border-cyber-500/40 transition-all flex flex-col justify-between gap-3"
            >
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={clsx(
                        'px-2 py-0.5 rounded-full text-[11px] font-mono border uppercase inline-flex items-center gap-1',
                        formatStyle,
                      )}
                    >
                      {cutFormat === 'short' ? (
                        <>
                          <Smartphone className="w-3 h-3" />
                          <span>Short 9:16</span>
                        </>
                      ) : (
                        <>
                          <Film className="w-3 h-3" />
                          <span>Vídeo Corte</span>
                        </>
                      )}
                    </span>
                    <span
                      className={clsx(
                        'px-2 py-0.5 rounded-full text-[11px] font-mono border uppercase',
                        badgeStyle,
                      )}
                    >
                      {clip.label}
                    </span>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-mono bg-void-900 border border-void-600 text-cyber-400">
                    {clip.score}/10 • {clip.duration.toFixed(1)}s
                  </span>
                </div>

                <h4 className="font-bold text-void-50 text-sm">
                  {clip.youtube_title || clip.title}
                </h4>
                <p className="text-xs text-void-400 line-clamp-2">
                  {clip.description || clip.reason}
                </p>
                <p className="text-[11px] font-mono text-void-500">
                  {formatTimestamp(clip.start)} → {formatTimestamp(clip.end)} • {clip.name}
                </p>
                {clip.parent_clip_name && (
                  <p className="text-[11px] font-mono text-purple-300/80">
                    Derivado de: {clip.parent_clip_name}
                  </p>
                )}
              </div>

              <div className="space-y-2 pt-2 border-t border-void-700/50">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedClip(clip)}
                    className="flex-1 btn-primary py-2 px-3 text-xs flex items-center justify-center gap-1.5"
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>PLAY</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => void copyMetadata(clip)}
                    className="btn-secondary py-2 px-3 text-xs flex items-center justify-center gap-1"
                    title="Copy clip details"
                  >
                    {isCopied ? (
                      <Check className="w-3.5 h-3.5 text-cyber-400" />
                    ) : (
                      <Copy className="w-3.5 h-3.5" />
                    )}
                  </button>

                  <a
                    href={clip.download_url}
                    download={clip.name}
                    className="btn-secondary py-2 px-3 text-xs flex items-center justify-center gap-1"
                    title="Download clip file"
                  >
                    <Download className="w-3.5 h-3.5" />
                  </a>

                  {onPublishClip && clip.media_type === 'video' && (
                    <button
                      type="button"
                      onClick={() => onPublishClip(clip)}
                      className="btn-secondary py-2 px-3 text-xs flex items-center justify-center gap-1.5 text-red-300 border-red-500/30 hover:border-red-400/50"
                      title="Publicar no YouTube"
                    >
                      <Share2 className="w-3.5 h-3.5" />
                      <span>Publicar</span>
                    </button>
                  )}
                </div>

                {onDeriveShorts && cutFormat === 'video_cut' && (
                  <button
                    type="button"
                    disabled={isDeriving}
                    onClick={() => void triggerDeriveShorts(clip)}
                    className="w-full py-2 px-3 rounded-lg text-xs font-mono font-bold flex items-center justify-center gap-1.5 bg-purple-500/15 hover:bg-purple-500/25 text-purple-300 border border-purple-500/30 transition-colors"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>
                      {isDeriving ? 'CRIANDO JOB DE SHORTS...' : 'GERAR SHORTS DESTE CORTE'}
                    </span>
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Inline Media Player Modal */}
      {selectedClip && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-void-950/90 backdrop-blur-sm"
          onClick={() => setSelectedClip(null)}
        >
          <div
            className="panel w-full max-w-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 border-b border-void-700/50 flex items-center justify-between">
              <div>
                <h3 className="font-bold text-void-50">
                  {selectedClip.youtube_title || selectedClip.title}
                </h3>
                <p className="text-xs font-mono text-void-400">{selectedClip.name}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedClip(null)}
                className="p-2 rounded-xl bg-void-800 hover:bg-void-700 text-void-300"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-5 space-y-4">
              {selectedClip.media_type === 'video' ? (
                <video
                  src={selectedClip.stream_url}
                  controls
                  autoPlay
                  className="w-full max-h-[60vh] rounded-xl bg-black border border-void-700"
                />
              ) : (
                <audio
                  src={selectedClip.stream_url}
                  controls
                  autoPlay
                  className="w-full"
                />
              )}

              <p className="text-sm text-void-300">
                {selectedClip.description || selectedClip.reason}
              </p>

              <div className="flex items-center justify-between text-xs font-mono text-void-400 pt-2 border-t border-void-700/50">
                <span>
                  {formatTimestamp(selectedClip.start)} → {formatTimestamp(selectedClip.end)} (
                  {selectedClip.duration.toFixed(1)}s)
                </span>
                <a
                  href={selectedClip.download_url}
                  download={selectedClip.name}
                  className="btn-primary py-2 px-4 text-xs inline-flex items-center gap-1.5"
                >
                  <Download className="w-4 h-4" />
                  <span>DOWNLOAD CLIP</span>
                </a>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
