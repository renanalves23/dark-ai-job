import { useState } from 'react'
import { 
  Play, Download, Copy, CheckCircle, X, 
  ChevronLeft, ChevronRight, Eye, EyeOff,
  Scissors, Star, Flag, Trash2, Maximize2
} from 'lucide-react'
import { clsx } from 'clsx'

const LABEL_COLORS = {
  funny: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30',
  insightful: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  story: 'bg-purple-500/20 text-purple-400 border-purple-500/30',
  controversial: 'bg-red-500/20 text-red-400 border-red-500/30',
  highlight: 'bg-cyber-500/20 text-cyber-400 border-cyber-500/30',
}

const LABEL_ICONS = {
  funny: Star,
  insightful: Flag,
  story: Scissors,
  controversial: Flag,
  highlight: Star,
}

export default function ClipGallery({ clips, onToggle }) {
  const [selectedClip, setSelectedClip] = useState(null)
  const [viewMode, setViewMode] = useState('grid') // grid, list
  const [sortBy, setSortBy] = useState('score') // score, time, duration

  const sortedClips = [...clips].sort((a, b) => {
    if (sortBy === 'score') return b.score - a.score
    if (sortBy === 'time') return a.start - b.start
    if (sortBy === 'duration') return b.duration - a.duration
    return 0
  })

  const formatTime = (seconds) => {
    const hrs = Math.floor(seconds / 3600)
    const mins = Math.floor((seconds % 3600) / 60)
    const secs = Math.floor(seconds % 60)
    const ms = Math.floor((seconds % 1) * 1000)
    if (hrs > 0) return `${hrs}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}.${ms.toString().padStart(3, '0')}`
    return `${mins}:${secs.toString().padStart(2, '0')}.${ms.toString().padStart(3, '0')}`
  }

  const copyClipInfo = (clip) => {
    const text = `Clip: ${clip.title}\nTime: ${formatTime(clip.start)} - ${formatTime(clip.end)} (${clip.duration.toFixed(1)}s)\nLabel: ${clip.label} | Score: ${clip.score}/10\nReason: ${clip.reason}`
    navigator.clipboard.writeText(text)
  }

  const downloadClip = (clip) => {
    // In real implementation, this would trigger download from backend
    console.log('Download clip:', clip.name)
  }

  if (clips.length === 0) {
    return (
      <div className="panel panel-glow">
        <div className="p-8 text-center">
          <Scissors className="w-16 h-16 mx-auto mb-4 text-void-600" />
          <h3 className="text-lg font-bold text-void-50 mb-2">NO CLIPS GENERATED</h3>
          <p className="text-void-500">Run the pipeline to extract highlights</p>
        </div>
      </div>
    )
  }

  return (
    <div className="panel panel-glow flex flex-col">
      {/* Header */}
      <div className="p-5 border-b border-void-700/50">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
              <Scissors className="w-5 h-5 text-cyber-400" />
            </div>
            <div>
              <h3 className="font-bold text-void-50">CLIP GALLERY</h3>
              <p className="text-xs text-void-500">{clips.length} clips generated • Ready for export</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={onToggle}
              className="btn-secondary text-sm px-3 py-1.5"
            >
              <X className="w-4 h-4 mr-1" />
              HIDE
            </button>
          </div>
        </div>

        {/* Toolbar */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1 bg-void-800/50 rounded-xl p-1 border border-void-600">
            {['grid', 'list'].map(mode => (
              <button
                key={mode}
                onClick={() => setViewMode(mode)}
                className={clsx(
                  'p-2 rounded-lg text-sm font-medium transition-all',
                  viewMode === mode 
                    ? 'bg-cyber-500/20 text-cyber-400' 
                    : 'text-void-500 hover:text-void-300'
                )}
              >
                {mode === 'grid' ? 'GRID' : 'LIST'}
              </button>
            ))}
          </div>

          <div className="flex-1" />

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="input-field w-auto px-3 py-1.5 text-sm"
          >
            <option value="score">Sort by Score</option>
            <option value="time">Sort by Time</option>
            <option value="duration">Sort by Duration</option>
          </select>

          <span className="text-xs text-void-500 font-mono">
            {clips.length} CLIPS
          </span>
        </div>
      </div>

      {/* Clips */}
      <div className="flex-1 overflow-y-auto p-5">
        {viewMode === 'grid' ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {sortedClips.map((clip, index) => (
              <ClipCard 
                key={clip.id || index} 
                clip={clip} 
                index={index + 1}
                onSelect={setSelectedClip}
                onCopy={() => copyClipInfo(clip)}
                onDownload={() => downloadClip(clip)}
              />
            ))}
          </div>
        ) : (
          <div className="space-y-3">
            {sortedClips.map((clip, index) => (
              <ClipListItem 
                key={clip.id || index} 
                clip={clip} 
                index={index + 1}
                onSelect={setSelectedClip}
                onCopy={() => copyClipInfo(clip)}
                onDownload={() => downloadClip(clip)}
              />
            ))}
          </div>
        )}
      </div>

      {/* Clip Detail Modal */}
      {selectedClip && (
        <ClipDetailModal 
          clip={selectedClip} 
          onClose={() => setSelectedClip(null)}
          onCopy={() => copyClipInfo(selectedClip)}
          onDownload={() => downloadClip(selectedClip)}
        />
      )}
    </div>
  )
}

function ClipCard({ clip, index, onSelect, onCopy, onDownload }) {
  const LabelIcon = LABEL_ICONS[clip.label] || Star
  const labelStyle = LABEL_COLORS[clip.label] || LABEL_COLORS.highlight

  return (
    <div 
      className="panel panel-glow group relative overflow-hidden cursor-pointer hover:border-cyber-500/30 hover:shadow-[0_0_30px_rgba(34,197,94,0.1)] transition-all"
      onClick={() => onSelect(clip)}
    >
      {/* Thumbnail placeholder */}
      <div className="aspect-video bg-gradient-to-br from-void-800 to-void-900 relative overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(34,197,94,0.1)_0%,transparent_70%)]" />
        <div className="absolute inset-0 flex items-center justify-center">
          <Play className="w-12 h-12 text-cyber-400/50 group-hover:text-cyber-400 group-hover:scale-110 transition-all" />
        </div>
        
        {/* Label badge */}
        <div className="absolute top-3 left-3">
          <span className={clsx('px-2 py-1 rounded-full text-xs font-mono font-medium flex items-center gap-1', labelStyle)}>
            <LabelIcon className="w-3 h-3" />
            {clip.label.toUpperCase()}
          </span>
        </div>

        {/* Score badge */}
        <div className="absolute top-3 right-3">
          <span className="px-2 py-1 rounded-full text-xs font-mono font-medium bg-void-900/80 border border-void-600 text-cyber-400 backdrop-blur">
            {clip.score}/10
          </span>
        </div>

        {/* Duration */}
        <div className="absolute bottom-3 right-3">
          <span className="px-2 py-1 rounded-full text-xs font-mono font-medium bg-void-900/80 border border-void-600 text-void-400 backdrop-blur">
            {clip.duration.toFixed(1)}s
          </span>
        </div>
      </div>

      <div className="p-4 space-y-3">
        <div className="flex items-start justify-between gap-2">
          <h4 className="font-bold text-void-50 truncate flex-1">{clip.title}</h4>
          <span className="text-xs text-void-500 font-mono shrink-0">#{index.toString().padStart(2, '0')}</span>
        </div>

        <p className="text-sm text-void-400 line-clamp-2">{clip.reason}</p>

        <div className="flex items-center gap-3 text-xs text-void-500 font-mono pt-2 border-t border-void-700/50">
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-cyber-500" />
            {clip.start.toFixed(1)}s
          </span>
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-void-500" />
            {clip.end.toFixed(1)}s
          </span>
        </div>

        {/* Actions */}
        <div className="flex items-center gap-2 pt-2">
          <button onClick={(e) => { e.stopPropagation(); onCopy(); }} className="flex-1 btn-secondary text-xs py-2">
            <Copy className="w-3 h-3 mr-1" /> COPY INFO
          </button>
          <button onClick={(e) => { e.stopPropagation(); onDownload(); }} className="flex-1 btn-secondary text-xs py-2">
            <Download className="w-3 h-3 mr-1" /> DOWNLOAD
          </button>
        </div>
      </div>
    </div>
  )
}

function ClipListItem({ clip, index, onSelect, onCopy, onDownload }) {
  const LabelIcon = LABEL_ICONS[clip.label] || Star
  const labelStyle = LABEL_COLORS[clip.label] || LABEL_COLORS.highlight

  return (
    <div 
      className="panel panel-glow group flex items-center gap-4 p-4 hover:border-cyber-500/30 transition-all cursor-pointer"
      onClick={() => onSelect(clip)}
    >
      <div className="w-12 h-12 rounded-xl bg-void-800 flex items-center justify-center flex-shrink-0">
        <Play className="w-6 h-6 text-cyber-400/50" />
      </div>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-3 mb-1">
          <span className="text-xs text-void-500 font-mono">#{index.toString().padStart(2, '0')}</span>
          <h4 className="font-bold text-void-50 truncate">{clip.title}</h4>
          <span className={clsx('px-2 py-0.5 rounded-full text-xs font-mono font-medium flex items-center gap-1', labelStyle)}>
            <LabelIcon className="w-3 h-3" />
            {clip.label}
          </span>
          <span className="px-2 py-0.5 rounded-full text-xs font-mono font-medium bg-cyber-500/20 text-cyber-400 border border-cyber-500/30">
            {clip.score}/10
          </span>
        </div>
        <p className="text-sm text-void-400 truncate">{clip.reason}</p>
      </div>

      <div className="flex items-center gap-4 text-right">
        <div className="text-xs text-void-500 font-mono">
          <div>{clip.start.toFixed(1)}s → {clip.end.toFixed(1)}s</div>
          <div className="text-cyber-400">{clip.duration.toFixed(1)}s</div>
        </div>
        <div className="flex items-center gap-1">
          <button onClick={(e) => { e.stopPropagation(); onCopy(); }} className="p-2 rounded-lg bg-void-800 hover:bg-void-700 border border-void-600 text-void-400 hover:text-cyber-400 transition-colors">
            <Copy className="w-4 h-4" />
          </button>
          <button onClick={(e) => { e.stopPropagation(); onDownload(); }} className="p-2 rounded-lg bg-void-800 hover:bg-void-700 border border-void-600 text-void-400 hover:text-cyber-400 transition-colors">
            <Download className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  )
}

function ClipDetailModal({ clip, onClose, onCopy, onDownload }) {
  const LabelIcon = LABEL_ICONS[clip.label] || Star
  const labelStyle = LABEL_COLORS[clip.label] || LABEL_COLORS.highlight

  const formatTime = (seconds) => {
    const hrs = Math.floor(seconds / 3600)
    const mins = Math.floor((seconds % 3600) / 60)
    const secs = Math.floor(seconds % 60)
    const ms = Math.floor((seconds % 1) * 1000)
    if (hrs > 0) return `${hrs}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}.${ms.toString().padStart(3, '0')}`
    return `${mins}:${secs.toString().padStart(2, '0')}.${ms.toString().padStart(3, '0')}`
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-void-950/90 backdrop-blur-sm animate-fade-in">
      <div className="panel w-full max-w-2xl max-h-[90vh] overflow-y-auto animate-slide-up">
        <div className="p-5 border-b border-void-700/50 flex items-start justify-between">
          <div className="flex items-center gap-3">
            <div className="p-3 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
              <Scissors className="w-6 h-6 text-cyber-400" />
            </div>
            <div>
              <h3 className="font-bold text-void-50">CLIP DETAILS</h3>
              <p className="text-xs text-void-500">#{clip.id || '—'}</p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 rounded-xl bg-void-800 hover:bg-void-700 border border-void-600 text-void-400 hover:text-red-400 transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-6">
          {/* Video Preview Placeholder */}
          <div className="aspect-video bg-gradient-to-br from-void-800 to-void-900 rounded-xl relative overflow-hidden">
            <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(34,197,94,0.1)_0%,transparent_70%)]" />
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <Play className="w-16 h-16 text-cyber-400/30 mb-4" />
              <p className="text-void-500">VIDEO PREVIEW</p>
              <p className="text-xs text-void-600 mt-1">Click to play in external player</p>
            </div>
            
            <div className="absolute top-4 left-4 flex items-center gap-2">
              <span className={clsx('px-3 py-1 rounded-full text-sm font-mono font-medium flex items-center gap-1', labelStyle)}>
                <LabelIcon className="w-4 h-4" />
                {clip.label.toUpperCase()}
              </span>
            </div>
          </div>

          {/* Title & Reason */}
          <div>
            <h4 className="text-xl font-bold text-void-50 mb-2">{clip.title}</h4>
            <p className="text-void-400">{clip.reason}</p>
          </div>

          {/* Metadata Grid */}
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-3">
              <div className="p-3 rounded-xl bg-void-800/50 border border-void-600">
                <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-1">START TIME</p>
                <p className="text-lg font-bold font-mono text-cyber-400">{formatTime(clip.start)}</p>
              </div>
              <div className="p-3 rounded-xl bg-void-800/50 border border-void-600">
                <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-1">END TIME</p>
                <p className="text-lg font-bold font-mono text-void-400">{formatTime(clip.end)}</p>
              </div>
              <div className="p-3 rounded-xl bg-void-800/50 border border-void-600">
                <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-1">DURATION</p>
                <p className="text-lg font-bold font-mono text-cyber-400">{clip.duration.toFixed(1)}s</p>
              </div>
            </div>

            <div className="space-y-3">
              <div className="p-3 rounded-xl bg-void-800/50 border border-void-600">
                <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-1">LABEL</p>
                <p className="text-lg font-bold font-mono capitalize">{clip.label}</p>
              </div>
              <div className="p-3 rounded-xl bg-void-800/50 border border-void-600">
                <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-1">SCORE</p>
                <p className="text-lg font-bold font-mono text-cyber-400">{clip.score}/10</p>
              </div>
              <div className="p-3 rounded-xl bg-void-800/50 border border-void-600">
                <p className="text-xs text-void-500 font-mono uppercase tracking-wider mb-1">FILENAME</p>
                <p className="text-sm font-mono text-void-400 truncate">{clip.name}</p>
              </div>
            </div>
          </div>

          {/* Actions */}
          <div className="flex flex-wrap gap-3 pt-4 border-t border-void-700/50">
            <button onClick={onCopy} className="flex-1 btn-primary py-3">
              <Copy className="w-5 h-5 mr-2" />
              COPY CLIP INFO
            </button>
            <button onClick={onDownload} className="flex-1 btn-secondary py-3">
              <Download className="w-5 h-5 mr-2" />
              DOWNLOAD CLIP
            </button>
            <button onClick={onClose} className="flex-1 btn-danger py-3">
              <X className="w-5 h-5 mr-2" />
              CLOSE
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}