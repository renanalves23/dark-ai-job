import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle,
  Copy,
  Download,
  Info,
  Search,
  Terminal,
  Trash2,
} from 'lucide-react'
import { clsx } from 'clsx'
import type { LogEntry, LogLevel } from '../types/domain'

const LEVEL_STYLES: Record<
  LogLevel,
  { icon: typeof Info; text: string; badge: string; label: string }
> = {
  info: {
    icon: Info,
    text: 'text-void-300',
    badge: 'bg-blue-500/15 text-blue-400',
    label: 'INFO',
  },
  success: {
    icon: CheckCircle,
    text: 'text-cyber-400',
    badge: 'bg-cyber-500/15 text-cyber-400',
    label: 'OK',
  },
  warning: {
    icon: AlertTriangle,
    text: 'text-yellow-400',
    badge: 'bg-yellow-500/15 text-yellow-400',
    label: 'WARN',
  },
  error: {
    icon: AlertCircle,
    text: 'text-red-400',
    badge: 'bg-red-500/15 text-red-400',
    label: 'ERR',
  },
}

interface LogConsoleProps {
  logs: LogEntry[]
  onClear: () => void
}

export default function LogConsole({ logs, onClear }: LogConsoleProps) {
  const [filterLevel, setFilterLevel] = useState<'all' | LogLevel>('all')
  const [searchTerm, setSearchTerm] = useState('')
  const endRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs.length])

  const filtered = logs.filter((entry) => {
    if (filterLevel !== 'all' && entry.level !== filterLevel) return false
    if (
      searchTerm &&
      !entry.message.toLowerCase().includes(searchTerm.toLowerCase())
    ) {
      return false
    }
    return true
  })

  const formatLogTime = (ts: number) =>
    new Date(ts).toLocaleTimeString('en-US', {
      hour12: false,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })

  const serializeLogs = () =>
    filtered
      .map(
        (l) =>
          `[${formatLogTime(l.timestamp)}] [${LEVEL_STYLES[l.level]?.label ?? 'LOG'}] ${l.message}`,
      )
      .join('\n')

  const copyLogs = () => {
    void navigator.clipboard.writeText(serializeLogs())
  }

  const downloadLogs = () => {
    const blob = new Blob([serializeLogs()], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'cuts-maker-logs.txt'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="panel panel-glow flex flex-col">
      <div className="p-4 border-b border-void-700/50 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-cyber-500/10 rounded-xl border border-cyber-500/20">
              <Terminal className="w-4 h-4 text-cyber-400" />
            </div>
            <div>
              <h3 className="font-bold text-sm text-void-50">ENGINE TELEMETRY LOGS</h3>
              <p className="text-xs text-void-500 font-mono">
                {filtered.length} / {logs.length} ENTRIES
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={copyLogs}
              title="Copy logs"
              className="p-2 rounded-lg bg-void-800 hover:bg-void-700 border border-void-600 text-void-300"
            >
              <Copy className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={downloadLogs}
              title="Download logs"
              className="p-2 rounded-lg bg-void-800 hover:bg-void-700 border border-void-600 text-void-300"
            >
              <Download className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={onClear}
              title="Clear view logs"
              className="p-2 rounded-lg bg-void-800 hover:bg-red-500/20 border border-void-600 text-void-300 hover:text-red-400"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[180px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-void-500" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search logs..."
              className="input-field pl-9 py-1.5 text-xs"
            />
          </div>

          <div className="flex items-center gap-1 bg-void-800/70 p-1 rounded-xl border border-void-700">
            {(['all', 'info', 'success', 'warning', 'error'] as const).map((lvl) => (
              <button
                key={lvl}
                type="button"
                onClick={() => setFilterLevel(lvl)}
                className={clsx(
                  'px-2.5 py-1 rounded-lg text-[11px] font-mono uppercase transition-colors',
                  filterLevel === lvl
                    ? 'bg-cyber-500/20 text-cyber-400'
                    : 'text-void-400 hover:text-void-200',
                )}
              >
                {lvl}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="p-4 max-h-64 overflow-y-auto space-y-1 font-mono text-xs">
        {filtered.length === 0 ? (
          <p className="text-center text-void-500 py-8">No log entries yet.</p>
        ) : (
          filtered.map((entry, idx) => {
            const style = LEVEL_STYLES[entry.level] ?? LEVEL_STYLES.info
            const Icon = style.icon

            return (
              <div
                key={`${entry.timestamp}-${idx}`}
                className="flex items-start gap-2.5 py-1 px-2 rounded hover:bg-void-800/40"
              >
                <span className="text-void-500 shrink-0">
                  [{formatLogTime(entry.timestamp)}]
                </span>
                <span className={clsx('px-1.5 py-0.5 rounded text-[10px] shrink-0', style.badge)}>
                  {style.label}
                </span>
                <Icon className={clsx('w-3.5 h-3.5 shrink-0 mt-0.5', style.text)} />
                <span className={clsx('break-words', style.text)}>{entry.message}</span>
              </div>
            )
          })
        )}
        <div ref={endRef} />
      </div>
    </div>
  )
}
