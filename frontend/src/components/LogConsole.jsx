import { useRef, useEffect, useState } from 'react'
import { 
  Terminal, X, Copy, Download, Filter, 
  ChevronDown, ChevronUp, Trash2, Search,
  Info, AlertCircle, CheckCircle, AlertTriangle
} from 'lucide-react'
import { clsx } from 'clsx'

const LOG_LEVELS = {
  info: { icon: Info, color: 'text-void-400', bg: 'bg-blue-500/10', label: 'INFO' },
  success: { icon: CheckCircle, color: 'text-cyber-400', bg: 'bg-cyber-500/10', label: 'OK' },
  warning: { icon: AlertTriangle, color: 'text-yellow-400', bg: 'bg-yellow-500/10', label: 'WARN' },
  error: { icon: AlertCircle, color: 'text-red-400', bg: 'bg-red-500/10', label: 'ERR' },
}

export default function LogConsole({ logs, status, onToggle, expanded }) {
  const logEndRef = useRef(null)
  const [filterLevel, setFilterLevel] = useState('all')
  const [searchTerm, setSearchTerm] = useState('')
  const [autoScroll, setAutoScroll] = useState(true)
  const [showTimestamps, setShowTimestamps] = useState(true)

  // Auto-scroll to bottom when new logs arrive
  useEffect(() => {
    if (autoScroll && logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [logs, autoScroll])

  const filteredLogs = logs.filter(log => {
    if (filterLevel !== 'all' && log.type !== filterLevel) return false
    if (searchTerm && !log.message.toLowerCase().includes(searchTerm.toLowerCase())) return false
    return true
  })

  const formatTime = (timestamp) => {
    const date = new Date(timestamp)
    return date.toLocaleTimeString('en-US', { 
      hour12: false, 
      hour: '2-digit', 
      minute: '2-digit', 
      second: '2-digit',
      fractionalSecondDigits: 3
    })
  }

  const copyLogs = () => {
    const text = filteredLogs.map(log => 
      `[${formatTime(log.timestamp)}] [${LOG_LEVELS[log.type]?.label || 'LOG'}] ${log.message}`
    ).join('\n')
    navigator.clipboard.writeText(text)
  }

  const downloadLogs = () => {
    const text = filteredLogs.map(log => 
      `[${formatTime(log.timestamp)}] [${LOG_LEVELS[log.type]?.label || 'LOG'}] ${log.message}`
    ).join('\n')
    const blob = new Blob([text], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `cuts-maker-logs-${new Date().toISOString().slice(0,19).replace(/:/g, '-')}.txt`
    a.click()
    URL.revokeObjectURL(url)
  }

  const clearLogs = () => {
    // This would need a callback to parent to actually clear
    console.log('Clear logs requested')
  }

  if (!expanded) {
    return (
      <div className="panel panel-glow">
        <div className="p-4 border-b border-void-700/50 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-void-800 rounded-xl border border-void-600">
              <Terminal className="w-5 h-5 text-void-400" />
            </div>
            <div>
              <h3 className="font-bold text-void-50">SYSTEM LOGS</h3>
              <p className="text-xs text-void-500">{logs.length} entries • {filteredLogs.length} visible</p>
            </div>
          </div>
          <button 
            onClick={onToggle}
            className="btn-secondary text-sm px-4 py-2"
          >
            <ChevronDown className="w-4 h-4 mr-2" />
            EXPAND
          </button>
        </div>
        <div className="p-4 h-32 overflow-hidden">
          <div className="font-mono text-xs text-void-400 space-y-1">
            {logs.slice(-8).map((log, i) => (
              <div key={i} className={clsx('flex items-center gap-2', LOG_LEVELS[log.type]?.color)}>
                <span className="text-void-600">[{formatTime(log.timestamp)}]</span>
                <span className="px-1.5 py-0.5 rounded text-[10px] font-mono" style={{ backgroundColor: LOG_LEVELS[log.type]?.bg }}>
                  {LOG_LEVELS[log.type]?.label}
                </span>
                <span className="truncate">{log.message}</span>
              </div>
            ))}
            {logs.length > 8 && (
              <div className="text-void-600 text-center py-2">
                ... and {logs.length - 8} more entries
              </div>
            )}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="panel panel-glow flex flex-col">
      {/* Header */}
      <div className="p-4 border-b border-void-700/50">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
              <Terminal className="w-5 h-5 text-cyber-400" />
            </div>
            <div>
              <h3 className="font-bold text-void-50">SYSTEM LOGS</h3>
              <p className="text-xs text-void-500">{logs.length} total • {filteredLogs.length} filtered</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button 
              onClick={onToggle}
              className="btn-secondary text-sm px-3 py-1.5"
            >
              <ChevronUp className="w-4 h-4 mr-1" />
              COLLAPSE
            </button>
            <button 
              onClick={copyLogs}
              className="p-2 rounded-lg bg-void-800 hover:bg-void-700 border border-void-600 text-void-400 hover:text-cyber-400 transition-colors"
              title="Copy filtered logs"
            >
              <Copy className="w-4 h-4" />
            </button>
            <button 
              onClick={downloadLogs}
              className="p-2 rounded-lg bg-void-800 hover:bg-void-700 border border-void-600 text-void-400 hover:text-cyber-400 transition-colors"
              title="Download logs"
            >
              <Download className="w-4 h-4" />
            </button>
            <button 
              onClick={clearLogs}
              className="p-2 rounded-lg bg-void-800 hover:bg-void-700 border border-void-600 text-void-400 hover:text-red-400 transition-colors"
              title="Clear logs"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Filters */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-void-500" />
            <input
              type="text"
              placeholder="Filter logs..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="input-field pl-10 pr-4 py-2 text-sm"
            />
          </div>
          
          <div className="flex items-center gap-1 bg-void-800/50 rounded-xl p-1 border border-void-600">
            {['all', 'info', 'success', 'warning', 'error'].map(level => (
              <button
                key={level}
                onClick={() => setFilterLevel(level)}
                className={clsx(
                  'px-3 py-1.5 rounded-lg text-xs font-mono font-medium transition-all',
                  filterLevel === level 
                    ? 'bg-cyber-500/20 text-cyber-400 border border-cyber-500/30'
                    : 'text-void-500 hover:text-void-300 hover:bg-void-700'
                )}
              >
                {level.toUpperCase()}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-3 text-xs text-void-500">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={autoScroll}
                onChange={(e) => setAutoScroll(e.target.checked)}
                className="w-4 h-4 rounded border-void-600 bg-void-800 text-cyber-500 focus:ring-cyber-500"
              />
              Auto-scroll
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={showTimestamps}
                onChange={(e) => setShowTimestamps(e.target.checked)}
                className="w-4 h-4 rounded border-void-600 bg-void-800 text-cyber-500 focus:ring-cyber-500"
              />
              Timestamps
            </label>
          </div>
        </div>
      </div>

      {/* Log Content */}
      <div className="flex-1 overflow-y-auto p-4 space-y-1" style={{ minHeight: 300 }}>
        {filteredLogs.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-void-600">
            <Terminal className="w-12 h-12 mb-4 opacity-30" />
            <p className="text-sm">No logs matching filter</p>
            <p className="text-xs">Try adjusting your filters</p>
          </div>
        ) : (
          filteredLogs.map((log, index) => {
            const level = LOG_LEVELS[log.type] || LOG_LEVELS.info
            const Icon = level.icon
            
            return (
              <div 
                key={index} 
                className={clsx(
                  'log-line flex items-start gap-3',
                  level.color.replace('text-', ''),
                )}
              >
                {showTimestamps && (
                  <span className="text-void-600 font-mono text-xs whitespace-nowrap shrink-0">
                    [{formatTime(log.timestamp)}]
                  </span>
                )}
                <span className={clsx(
                  'px-2 py-0.5 rounded text-[10px] font-mono font-medium shrink-0',
                  level.bg
                )}>
                  {level.label}
                </span>
                <Icon className={clsx('w-3 h-3 shrink-0 mt-0.5', level.color)} />
                <span className="flex-1 truncate font-mono text-sm break-all">{log.message}</span>
              </div>
            )
          })
        )}
        <div ref={logEndRef} />
      </div>

      {/* Status indicator */}
      <div className="px-4 py-3 border-t border-void-700/50 flex items-center justify-between text-xs">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5 text-void-500">
            <span className={`w-2 h-2 rounded-full ${status === 'running' ? 'bg-cyber-500 animate-pulse' : status === 'error' ? 'bg-red-500' : 'bg-void-500'}`} />
            <span className="font-mono capitalize">{status}</span>
          </span>
          {autoScroll && (
            <span className="flex items-center gap-1.5 text-cyber-400 font-mono animate-pulse">
              <span className="w-1.5 h-1.5 rounded-full bg-cyber-500" />
              LIVE
            </span>
          )}
        </div>
        <span className="text-void-500 font-mono">
          {filteredLogs.length} / {logs.length} entries
        </span>
      </div>
    </div>
  )
}