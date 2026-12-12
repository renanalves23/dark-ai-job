export type MediaCategory = 'audio' | 'video'

export type StageName = 'ingest' | 'preprocess' | 'transcribe' | 'analyze' | 'cut'

export type ExecutionMode = 'auto_cut' | 'review'

export type CutFormat = 'video_cut' | 'short'

export type OutputMode = 'video_cut' | 'short' | 'both'

export type FramingMode = 'center_crop' | 'blur_background'

export type LLMProviderName = 'ollama' | 'gemini' | 'openrouter'

export type JobStatus =
  | 'queued'
  | 'running'
  | 'awaiting_review'
  | 'completed'
  | 'cancelled'
  | 'error'

export type CutLabel = 'funny' | 'insightful' | 'story' | 'controversial' | 'highlight'

export type LogLevel = 'info' | 'success' | 'warning' | 'error'

export interface SourceMediaItem {
  name: string
  category: MediaCategory
  size_bytes: number
  modified_at: number
  paired_video_name: string | null
  stream_url: string
}

export interface EditorialProfileSummary {
  slug: string
  title: string
}

export interface LLMOptionsResponse {
  providers: LLMProviderName[]
  gemini_configured: boolean
  openrouter_configured?: boolean
  ollama_models: {
    installed: string[]
    recommended: string[]
  }
  gemini_models: {
    recommended: string[]
  }
  openrouter_models?: {
    recommended: string[]
  }
}

export interface JobConfig {
  whisper_model: string
  model: string
  ollama_host: string
  min_duration: number
  max_duration: number
  min_score: number
  pad_seconds: number
  burn_subtitles: boolean
  force: boolean
  from_stage: StageName
  execution_mode: ExecutionMode
  output_mode: OutputMode
  video_cut_min_duration: number
  video_cut_max_duration: number
  short_min_duration: number
  short_max_duration: number
  framing_mode: FramingMode
  llm_provider: LLMProviderName
  editorial_profile: string
}

export interface DeriveShortsPayload {
  framing_mode: FramingMode
  short_min_duration: number
  short_max_duration: number
  execution_mode: ExecutionMode
  llm_provider?: LLMProviderName
  model?: string
  editorial_profile?: string
}

export interface LogEntry {
  level: LogLevel
  message: string
  timestamp: number
}

export interface JobStats {
  duration: number
  segments: number
  cuts_found: number
  clips_created: number
  processing_ms: number
}

export interface CandidateCut {
  start: number
  end: number
  duration: number
  label: CutLabel | string
  score: number
  title: string
  youtube_title?: string
  hook?: string
  description?: string
  reason: string
  cut_format?: CutFormat
  framing_mode?: FramingMode
}

export interface CuratedCut extends CandidateCut {
  id: number
  approved: boolean
  adjusted_start: number
  adjusted_end: number
  notes: string
}

export interface RenderedClip {
  id: number
  name: string
  media_type: MediaCategory
  start: number
  end: number
  duration: number
  label: CutLabel | string
  score: number
  title: string
  youtube_title?: string
  hook?: string
  description?: string
  reason: string
  cut_format?: CutFormat
  framing_mode?: FramingMode
  parent_job_id?: string | null
  parent_clip_name?: string | null
  stream_url: string
  download_url: string
}

export interface Job {
  job_id: string
  source_name: string
  source_category: MediaCategory
  paired_video_name: string | null
  media_type: MediaCategory
  source_stream_url: string
  status: JobStatus
  current_stage: number
  stage_progress: Record<StageName, number>
  overall_progress: number
  config: JobConfig
  stats: JobStats
  logs: LogEntry[]
  candidate_cuts: CandidateCut[]
  curated_cuts: CuratedCut[]
  rendered_clips: RenderedClip[]
  created_at: number
  updated_at: number
  error: string | null
  parent_job_id?: string | null
  parent_clip_name?: string | null
}

export interface HealthResponse {
  status: string
  active_job_id: string | null
  queued_count: number
}
