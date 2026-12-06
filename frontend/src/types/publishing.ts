export type PlatformName = 'youtube' | 'tiktok'

export type PrivacyStatus = 'private' | 'unlisted' | 'public'

export type UploadJobStatus =
  | 'queued'
  | 'uploading'
  | 'processing'
  | 'completed'
  | 'error'
  | 'cancelled'

export interface ChannelDefaults {
  privacy_status: PrivacyStatus
  category_id: string
  default_language: string
  made_for_kids: boolean
  default_tags: string[]
  description_footer: string
  auto_shorts_tag: boolean
}

export interface ConnectedAccount {
  account_id: string
  platform: PlatformName
  channel_id: string
  channel_title: string
  channel_handle: string | null
  thumbnail_url: string | null
  connected_at: number
  token_expires_at: number
  is_default: boolean
  defaults: ChannelDefaults
}

export interface GoogleSetupLinks {
  console_home: string
  youtube_api: string
  oauth_consent: string
  credentials: string
}

export interface YouTubeOAuthConfig {
  platform: PlatformName
  client_id_masked: string
  has_client_secret: boolean
  source: 'env' | 'platform' | 'unconfigured'
  redirect_uri: string
  setup_links?: GoogleSetupLinks
}

export interface PublishJob {
  publish_id: string
  platform: PlatformName
  account_id: string
  channel_title: string
  source_type: 'clip' | 'local_file'
  source_job_id: string | null
  clip_name: string | null
  filename: string
  file_size_bytes: number
  title: string
  description: string
  tags: string[]
  category_id: string
  privacy_status: PrivacyStatus
  publish_at: string | null
  made_for_kids: boolean
  default_language: string
  include_subtitles: boolean
  thumbnail_filename: string | null
  status: UploadJobStatus
  bytes_uploaded: number
  progress_percent: number
  video_id: string | null
  video_url: string | null
  studio_url: string | null
  error: string | null
  quota_cost: number
  created_at: number
  updated_at: number
}

export interface QuotaSummary {
  date_utc: string
  used_units: number
  daily_limit: number
  remaining_units: number
  estimated_uploads_left: number
}

export interface PublishingStatus {
  accounts_count: number
  active_uploads: number
  queued_uploads: number
  quota: QuotaSummary
  youtube_config: YouTubeOAuthConfig
}

export interface UploadFromClipPayload {
  job_id: string
  clip_name: string
  account_id?: string
  title?: string
  description?: string
  tags?: string[]
  category_id?: string
  privacy_status?: PrivacyStatus
  publish_at?: string | null
  made_for_kids?: boolean
  default_language?: string
  include_subtitles?: boolean
}

export interface LocalUploadFormPayload {
  file: File
  thumbnail?: File | null
  account_id?: string
  title?: string
  description?: string
  tags?: string[]
  category_id?: string
  privacy_status?: PrivacyStatus
  publish_at?: string | null
  made_for_kids?: boolean
  default_language?: string
  duration_seconds?: number
}
