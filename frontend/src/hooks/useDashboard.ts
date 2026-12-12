import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  cancelActiveJob,
  createJob,
  deriveShortsFromClip,
  fetchEditorialProfiles,
  fetchHealth,
  fetchJobs,
  fetchLLMOptions,
  fetchMedia,
  submitCuratedReview,
  subscribeJobEvents,
  uploadMediaFile,
} from '../api/client'
import type {
  CuratedCut,
  EditorialProfileSummary,
  Job,
  JobConfig,
  LLMOptionsResponse,
  RenderedClip,
  SourceMediaItem,
} from '../types/domain'

export const DEFAULT_CONFIG: JobConfig = {
  whisper_model: './models/medium',
  model: 'llama3.1:8b',
  ollama_host: 'http://localhost:11434',
  min_duration: 30,
  max_duration: 179,
  min_score: 6,
  pad_seconds: 0.5,
  burn_subtitles: false,
  force: false,
  from_stage: 'ingest',
  execution_mode: 'review',
  output_mode: 'video_cut',
  video_cut_min_duration: 300,
  video_cut_max_duration: 1500,
  short_min_duration: 30,
  short_max_duration: 179,
  framing_mode: 'blur_background',
  llm_provider: 'ollama',
  editorial_profile: 'podcast-comedia-br',
}

export function useDashboard() {
  const [isConnected, setIsConnected] = useState(false)
  const [mediaItems, setMediaItems] = useState<SourceMediaItem[]>([])
  const [selectedMedia, setSelectedMedia] = useState<SourceMediaItem | null>(null)
  const [jobs, setJobs] = useState<Job[]>([])
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [config, setConfig] = useState<JobConfig>(DEFAULT_CONFIG)
  const [profiles, setProfiles] = useState<EditorialProfileSummary[]>([])
  const [llmOptions, setLlmOptions] = useState<LLMOptionsResponse | null>(null)
  const [uploadProgress, setUploadProgress] = useState<number | null>(null)
  const [uiError, setUiError] = useState<string | null>(null)
  const [nowMs, setNowMs] = useState<number>(() => Date.now())

  const unsubscribeRef = useRef<(() => void) | null>(null)

  const upsertJob = useCallback((updated: Job) => {
    setJobs((prev) => {
      const idx = prev.findIndex((j) => j.job_id === updated.job_id)
      if (idx === -1) return [updated, ...prev]
      const copy = [...prev]
      copy[idx] = updated
      return copy
    })
  }, [])

  const activeJob = useMemo(
    () => jobs.find((j) => j.job_id === activeJobId) ?? null,
    [jobs, activeJobId],
  )

  const refreshAll = useCallback(async () => {
    try {
      const [, media, loadedJobs, profilesRes, llmRes] = await Promise.all([
        fetchHealth(),
        fetchMedia(),
        fetchJobs(),
        fetchEditorialProfiles().catch(() => ({
          default_profile: 'podcast-comedia-br',
          profiles: [],
        })),
        fetchLLMOptions().catch(() => null),
      ])
      setIsConnected(true)
      setMediaItems(media)
      setJobs(loadedJobs)
      setProfiles(profilesRes.profiles)
      if (llmRes) setLlmOptions(llmRes)
      setActiveJobId((prev) => prev ?? loadedJobs[0]?.job_id ?? null)
      setSelectedMedia((prev) => {
        if (prev) {
          return (
            media.find(
              (m) => m.name === prev.name && m.category === prev.category,
            ) ?? prev
          )
        }
        return media[0] ?? null
      })
    } catch {
      setIsConnected(false)
    }
  }, [])

  useEffect(() => {
    void refreshAll()
    const healthInterval = window.setInterval(() => {
      fetchHealth()
        .then(() => setIsConnected(true))
        .catch(() => setIsConnected(false))
    }, 10000)
    return () => window.clearInterval(healthInterval)
  }, [refreshAll])

  // Subscribe via SSE whenever the selected job is queued or running
  const activeStatus = activeJob?.status
  useEffect(() => {
    unsubscribeRef.current?.()
    unsubscribeRef.current = null

    if (!activeJobId || (activeStatus !== 'queued' && activeStatus !== 'running')) {
      return
    }

    unsubscribeRef.current = subscribeJobEvents(
      activeJobId,
      (snapshot) => {
        setIsConnected(true)
        upsertJob(snapshot)
      },
      () => {
        // EventSource reconnects automatically if transient
      },
    )

    return () => {
      unsubscribeRef.current?.()
      unsubscribeRef.current = null
    }
  }, [activeJobId, activeStatus, upsertJob])

  // Live elapsed timer tick only while a job is queued/running
  useEffect(() => {
    if (activeStatus !== 'running' && activeStatus !== 'queued') {
      return
    }
    setNowMs(Date.now())
    const timer = window.setInterval(() => setNowMs(Date.now()), 250)
    return () => window.clearInterval(timer)
  }, [activeStatus])

  const elapsedMs = useMemo(() => {
    if (!activeJob) return 0
    if (activeJob.status === 'running' || activeJob.status === 'queued') {
      return Math.max(0, nowMs - activeJob.created_at * 1000)
    }
    if (activeJob.stats.processing_ms > 0) {
      return activeJob.stats.processing_ms
    }
    return Math.max(0, (activeJob.updated_at - activeJob.created_at) * 1000)
  }, [activeJob, nowMs])

  const handleUpload = useCallback(
    async (file: File) => {
      setUiError(null)
      setUploadProgress(0)
      try {
        const created = await uploadMediaFile(file, (pct) => setUploadProgress(pct))
        const media = await fetchMedia()
        setMediaItems(media)
        const matched =
          media.find(
            (m) => m.name === created.name && m.category === created.category,
          ) ?? created
        setSelectedMedia(matched)
      } catch (err) {
        setUiError(err instanceof Error ? err.message : 'Upload failed')
      } finally {
        setUploadProgress(null)
      }
    },
    [],
  )

  const handleStartJob = useCallback(async () => {
    if (!selectedMedia) return
    setUiError(null)
    try {
      const created = await createJob(
        selectedMedia.name,
        selectedMedia.category,
        config,
      )
      upsertJob(created)
      setActiveJobId(created.job_id)
    } catch (err) {
      setUiError(err instanceof Error ? err.message : 'Failed to start job')
    }
  }, [selectedMedia, config, upsertJob])

  const handleCancelJob = useCallback(async () => {
    if (!activeJobId) return
    setUiError(null)
    try {
      const cancelled = await cancelActiveJob(activeJobId)
      upsertJob(cancelled)
    } catch (err) {
      setUiError(err instanceof Error ? err.message : 'Failed to cancel job')
    }
  }, [activeJobId, upsertJob])

  const handleSubmitReview = useCallback(
    async (
      curatedCuts: CuratedCut[],
      burnSubtitles: boolean,
      padSeconds: number,
    ) => {
      if (!activeJobId) return
      setUiError(null)
      try {
        const updated = await submitCuratedReview(
          activeJobId,
          curatedCuts,
          burnSubtitles,
          padSeconds,
        )
        upsertJob(updated)
      } catch (err) {
        setUiError(err instanceof Error ? err.message : 'Failed to render curated cuts')
      }
    },
    [activeJobId, upsertJob],
  )

  const handleDeriveShorts = useCallback(
    async (clip: RenderedClip) => {
      if (!activeJobId) return
      setUiError(null)
      try {
        const childJob = await deriveShortsFromClip(activeJobId, clip.name, {
          framing_mode: config.framing_mode,
          short_min_duration: config.short_min_duration,
          short_max_duration: config.short_max_duration,
          execution_mode: config.execution_mode,
          llm_provider: config.llm_provider,
          model: config.model,
          editorial_profile: config.editorial_profile,
        })
        upsertJob(childJob)
        setActiveJobId(childJob.job_id)
      } catch (err) {
        setUiError(err instanceof Error ? err.message : 'Failed to derive Shorts from clip')
      }
    },
    [activeJobId, config, upsertJob],
  )

  const updateConfigField = useCallback(
    <K extends keyof JobConfig>(key: K, value: JobConfig[K]) => {
      setConfig((prev) => ({ ...prev, [key]: value }))
    },
    [],
  )

  const clearActiveJobLogs = useCallback(() => {
    if (!activeJobId) return
    setJobs((prev) =>
      prev.map((j) => (j.job_id === activeJobId ? { ...j, logs: [] } : j)),
    )
  }, [activeJobId])

  return {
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
  }
}
