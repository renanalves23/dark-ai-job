import { useCallback, useRef, useState } from 'react'
import {
  CheckCircle,
  FileAudio,
  FileVideo,
  FolderOpen,
  Link2,
  RefreshCw,
  Upload,
} from 'lucide-react'
import { clsx } from 'clsx'
import type { SourceMediaItem } from '../types/domain'
import { formatFileSize } from '../utils/formatters'

const ACCEPTED_EXTENSIONS =
  '.mp4,.mkv,.mov,.webm,.avi,.m4v,.mp3,.wav,.m4a,.flac,.ogg,.aac,.opus'

interface SourceMediaPanelProps {
  mediaItems: SourceMediaItem[]
  selectedMedia: SourceMediaItem | null
  onSelectMedia: (item: SourceMediaItem) => void
  onUploadFile: (file: File) => Promise<void>
  onRefresh: () => Promise<void>
  uploadProgress: number | null
  disabled: boolean
}

export default function SourceMediaPanel({
  mediaItems,
  selectedMedia,
  onSelectMedia,
  onUploadFile,
  onRefresh,
  uploadProgress,
  disabled,
}: SourceMediaPanelProps) {
  const [tab, setTab] = useState<'workspace' | 'upload'>('workspace')
  const [isDragActive, setIsDragActive] = useState(false)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const handleFiles = useCallback(
    (files: FileList | null) => {
      if (!files || files.length === 0 || disabled) return
      void onUploadFile(files[0]).then(() => setTab('workspace'))
    },
    [disabled, onUploadFile],
  )

  return (
    <div className="panel panel-glow">
      <div className="p-5 border-b border-void-700/50 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
            <FolderOpen className="w-5 h-5 text-cyber-400" />
          </div>
          <div>
            <h2 className="text-base font-bold text-void-50">SOURCE MEDIA</h2>
            <p className="text-xs text-void-500 font-mono">
              audios/in &amp; videos/in • AUTOMATIC VIDEO PAIRING
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 bg-void-800/70 p-1 rounded-xl border border-void-700">
            <button
              type="button"
              onClick={() => setTab('workspace')}
              className={clsx(
                'px-3 py-1.5 rounded-lg text-xs font-mono font-medium transition-colors',
                tab === 'workspace'
                  ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30'
                  : 'text-void-400 hover:text-void-200',
              )}
            >
              WORKSPACE ({mediaItems.length})
            </button>
            <button
              type="button"
              onClick={() => setTab('upload')}
              className={clsx(
                'px-3 py-1.5 rounded-lg text-xs font-mono font-medium transition-colors',
                tab === 'upload'
                  ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30'
                  : 'text-void-400 hover:text-void-200',
              )}
            >
              UPLOAD FILE
            </button>
          </div>

          <button
            type="button"
            onClick={() => void onRefresh()}
            title="Refresh workspace media"
            className="p-2 rounded-xl bg-void-800 hover:bg-void-700 border border-void-600 text-void-300 hover:text-cyber-400 transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {tab === 'workspace' ? (
        <div className="p-5">
          {mediaItems.length === 0 ? (
            <div className="text-center py-8 space-y-3">
              <Upload className="w-10 h-10 mx-auto text-void-500" />
              <p className="text-sm text-void-300 font-medium">
                No media files found in <code className="font-mono text-cyber-400">audios/in</code> or{' '}
                <code className="font-mono text-cyber-400">videos/in</code>.
              </p>
              <button
                type="button"
                onClick={() => setTab('upload')}
                className="btn-primary text-xs px-4 py-2"
              >
                UPLOAD SOURCE MEDIA
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-64 overflow-y-auto pr-1">
              {mediaItems.map((item) => {
                const isSelected =
                  selectedMedia?.name === item.name &&
                  selectedMedia?.category === item.category
                const isVideo = item.category === 'video'

                return (
                  <button
                    type="button"
                    key={`${item.category}:${item.name}`}
                    disabled={disabled}
                    onClick={() => onSelectMedia(item)}
                    className={clsx(
                      'text-left p-3.5 rounded-xl border transition-all flex items-start gap-3',
                      isSelected
                        ? 'bg-cyber-500/10 border-cyber-500/50 shadow-[0_0_20px_rgba(34,197,94,0.12)]'
                        : 'bg-void-800/40 border-void-700 hover:border-void-500',
                      disabled && 'opacity-60 cursor-not-allowed',
                    )}
                  >
                    <div
                      className={clsx(
                        'p-2.5 rounded-xl border shrink-0',
                        isVideo
                          ? 'bg-blue-500/10 border-blue-500/30 text-blue-400'
                          : 'bg-purple-500/10 border-purple-500/30 text-purple-400',
                      )}
                    >
                      {isVideo ? (
                        <FileVideo className="w-5 h-5" />
                      ) : (
                        <FileAudio className="w-5 h-5" />
                      )}
                    </div>

                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <p className="font-bold text-sm text-void-50 truncate">
                          {item.name}
                        </p>
                        {isSelected && (
                          <CheckCircle className="w-4 h-4 text-cyber-400 shrink-0" />
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2 mt-1 text-xs font-mono text-void-400">
                        <span>{item.category.toUpperCase()}</span>
                        <span>•</span>
                        <span>{formatFileSize(item.size_bytes)}</span>
                      </div>
                      {item.paired_video_name && (
                        <div className="mt-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-cyber-500/10 border border-cyber-500/30 text-[11px] font-mono text-cyber-400">
                          <Link2 className="w-3 h-3" />
                          <span>Paired: {item.paired_video_name}</span>
                        </div>
                      )}
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      ) : (
        <div
          className={clsx(
            'p-8 text-center transition-all cursor-pointer',
            isDragActive && 'bg-cyber-500/5',
            (disabled || uploadProgress !== null) && 'opacity-60 pointer-events-none',
          )}
          onDragOver={(e) => {
            e.preventDefault()
            setIsDragActive(true)
          }}
          onDragLeave={(e) => {
            e.preventDefault()
            setIsDragActive(false)
          }}
          onDrop={(e) => {
            e.preventDefault()
            setIsDragActive(false)
            handleFiles(e.dataTransfer.files)
          }}
          onClick={() => fileInputRef.current?.click()}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_EXTENSIONS}
            onChange={(e) => {
              handleFiles(e.target.files)
              e.target.value = ''
            }}
            className="hidden"
          />

          <div className="w-16 h-16 rounded-2xl border-2 border-void-600 bg-void-800/50 flex items-center justify-center mx-auto mb-4">
            <Upload className="w-8 h-8 text-cyber-400" />
          </div>

          {uploadProgress !== null ? (
            <div className="max-w-sm mx-auto space-y-2">
              <p className="text-sm font-mono text-cyber-400">
                UPLOADING TO WORKSPACE... {uploadProgress}%
              </p>
              <div className="progress-track h-2.5">
                <div
                  className="progress-fill"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          ) : (
            <>
              <h3 className="text-base font-bold text-void-50 mb-1">
                DROP OR CLICK TO UPLOAD SOURCE MEDIA
              </h3>
              <p className="text-xs text-void-400 max-w-md mx-auto">
                Audio files go directly to <code className="font-mono">audios/in</code> and video files go to{' '}
                <code className="font-mono">videos/in</code> via streamed HTTP upload.
              </p>
            </>
          )}
        </div>
      )}
    </div>
  )
}
