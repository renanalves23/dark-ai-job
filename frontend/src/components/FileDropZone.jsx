import { useState, useCallback, useRef } from 'react'
import { 
  FileAudio, FileVideo, Upload, X, CheckCircle, 
  Loader2, AlertCircle, Info, Trash2
} from 'lucide-react'
import { clsx } from 'clsx'

const ACCEPTED_TYPES = {
  video: ['video/mp4', 'video/x-matroska', 'video/quicktime', 'video/webm', 'video/x-msvideo', 'video/x-m4v'],
  audio: ['audio/mpeg', 'audio/wav', 'audio/mp4', 'audio/flac', 'audio/ogg', 'audio/aac', 'audio/opus'],
}

const MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024 // 2GB

export default function FileDropZone({ onFileSelect, selectedFile, disabled }) {
  const [isDragActive, setIsDragActive] = useState(false)
  const [error, setError] = useState(null)
  const fileInputRef = useRef(null)

  const validateFile = (file) => {
    const isVideo = ACCEPTED_TYPES.video.includes(file.type)
    const isAudio = ACCEPTED_TYPES.audio.includes(file.type)
    
    if (!isVideo && !isAudio) {
      return { valid: false, error: 'Unsupported file type. Please upload a video or audio file.' }
    }
    
    if (file.size > MAX_FILE_SIZE) {
      return { valid: false, error: 'File too large. Maximum size is 2GB.' }
    }
    
    return { valid: true, type: isVideo ? 'video' : 'audio' }
  }

  const handleFile = useCallback((file) => {
    setError(null)
    const validation = validateFile(file)
    
    if (!validation.valid) {
      setError(validation.error)
      return
    }
    
    onFileSelect({ 
      file, 
      type: validation.type,
      name: file.name,
      size: file.size,
      lastModified: file.lastModified,
    })
  }, [onFileSelect])

  const handleDrop = useCallback((e) => {
    e.preventDefault()
    setIsDragActive(false)
    
    if (disabled) return
    
    const file = e.dataTransfer.files[0]
    if (file) handleFile(file)
  }, [disabled, handleFile])

  const handleDragOver = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
    if (!disabled) setIsDragActive(true)
  }, [disabled])

  const handleDragLeave = useCallback((e) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragActive(false)
  }, [])

  const handleInputChange = useCallback((e) => {
    const file = e.target.files[0]
    if (file) handleFile(file)
    e.target.value = ''
  }, [handleFile])

  const removeFile = useCallback(() => {
    onFileSelect(null)
    setError(null)
  }, [onFileSelect])

  const formatSize = (bytes) => {
    if (bytes === 0) return '0 Bytes'
    const k = 1024
    const sizes = ['Bytes', 'KB', 'MB', 'GB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
  }

  const formatDuration = (ms) => {
    const secs = Math.floor(ms / 1000)
    const mins = Math.floor(secs / 60)
    const hours = Math.floor(mins / 60)
    if (hours > 0) return `${hours}h ${mins % 60}m`
    if (mins > 0) return `${mins}m ${secs % 60}s`
    return `${secs}s`
  }

  if (selectedFile) {
    return (
      <div className="panel panel-glow animate-slide-in">
        <div className="p-5">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-center gap-4 flex-1 min-w-0">
              <div className={clsx(
                'p-4 rounded-2xl flex-shrink-0',
                selectedFile.type === 'video' 
                  ? 'bg-blue-500/10 border border-blue-500/20' 
                  : 'bg-purple-500/10 border border-purple-500/20'
              )}>
                {selectedFile.type === 'video' ? (
                  <FileVideo className="w-8 h-8 text-blue-400" />
                ) : (
                  <FileAudio className="w-8 h-8 text-purple-400" />
                )}
              </div>
              
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-3">
                  <h3 className="font-bold text-void-50 truncate">{selectedFile.name}</h3>
                  <span className={clsx(
                    'px-2 py-0.5 rounded-full text-xs font-mono font-medium',
                    selectedFile.type === 'video' 
                      ? 'bg-blue-500/20 text-blue-400 border border-blue-500/30'
                      : 'bg-purple-500/20 text-purple-400 border border-purple-500/30'
                  )}>
                    {selectedFile.type.toUpperCase()}
                  </span>
                </div>
                <p className="text-sm text-void-400 font-mono mt-1">
                  {formatSize(selectedFile.size)} • Modified: {new Date(selectedFile.lastModified).toLocaleString()}
                </p>
              </div>
            </div>
            
            <button
              onClick={removeFile}
              disabled={disabled}
              className="p-2 rounded-xl bg-void-800 hover:bg-red-500/20 border border-void-600 hover:border-red-500/30 text-void-400 hover:text-red-400 transition-all disabled:opacity-50"
            >
              <Trash2 className="w-5 h-5" />
            </button>
          </div>

          {/* Ready indicator */}
          <div className="mt-4 pt-4 border-t border-void-700/50 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
                <CheckCircle className="w-5 h-5 text-cyber-400" />
              </div>
              <span className="text-sm text-cyber-400 font-medium">FILE READY FOR PROCESSING</span>
            </div>
            <span className="text-xs text-void-500 font-mono">
              Click to change file
            </span>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="panel panel-glow">
      <div 
        className={clsx(
          'p-8 text-center transition-all duration-200',
          isDragActive && 'bg-cyber-500/5 border-cyber-500/50',
          disabled && 'opacity-50 cursor-not-allowed'
        )}
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onClick={() => !disabled && fileInputRef.current?.click()}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept={[
            ...ACCEPTED_TYPES.video,
            ...ACCEPTED_TYPES.audio,
          ].join(',')}
          onChange={handleInputChange}
          className="hidden"
          disabled={disabled}
        />
        
        <div className={clsx(
          'mx-auto mb-6 transition-all duration-300',
          isDragActive ? 'scale-110' : 'scale-100'
        )}>
          <div className={clsx(
            'w-20 h-20 rounded-2xl flex items-center justify-center mx-auto mb-4 border-2 transition-all',
            isDragActive 
              ? 'border-cyber-500/50 bg-cyber-500/10' 
              : 'border-void-600 bg-void-800/50'
          )}>
            <Upload className={clsx('w-10 h-10', isDragActive ? 'text-cyber-400' : 'text-void-500')} />
          </div>
        </div>
        
        <h3 className={clsx('text-lg font-bold mb-2', isDragActive ? 'text-cyber-400' : 'text-void-50')}>
          {isDragActive ? 'DROP FILE HERE' : 'SELECT MEDIA FILE'}
        </h3>
        
        <p className="text-void-500 mb-6 max-w-md mx-auto">
          {isDragActive 
            ? 'Release to upload your podcast video or audio file'
            : 'Drag & drop or click to browse. Supports MP4, MKV, MOV, MP3, WAV, FLAC, and more (max 2GB).'}
        </p>
        
        <div className="flex flex-wrap items-center justify-center gap-3 text-xs text-void-500">
          <span className="flex items-center gap-1.5 px-3 py-1 bg-void-800 rounded-lg border border-void-600">
            <Info className="w-3 h-3" />
            <span>Max 2GB</span>
          </span>
          <span className="flex items-center gap-1.5 px-3 py-1 bg-void-800 rounded-lg border border-void-600">
            <FileVideo className="w-3 h-3" />
            <span>MP4, MKV, MOV, WebM</span>
          </span>
          <span className="flex items-center gap-1.5 px-3 py-1 bg-void-800 rounded-lg border border-void-600">
            <FileAudio className="w-3 h-3" />
            <span>MP3, WAV, FLAC, OGG</span>
          </span>
        </div>
      </div>

      {error && (
        <div className="p-4 border-t border-void-700/50 bg-red-500/5 border-red-500/10 animate-slide-up">
          <div className="flex items-center gap-3 text-red-400">
            <AlertCircle className="w-5 h-5 flex-shrink-0" />
            <span className="text-sm font-medium">{error}</span>
          </div>
        </div>
      )}
    </div>
  )
}