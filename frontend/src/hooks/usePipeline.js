import { useState, useEffect, useRef, useCallback } from 'react'
import { io } from 'socket.io-client'

// Simulation for demo/fallback - defined outside to avoid hoisting issues
async function simulatePipeline(file, config, callbacks) {
  const { onStatusChange, onStageChange, onProgress, onLog, onClip, onStats, onComplete } = callbacks
  
  onStatusChange?.('running')
  onLog?.({ type: 'info', message: `Starting pipeline for ${file.name}` })
  
  const stages = ['ingest', 'transcribe', 'analyze', 'cut']
  const stageNames = ['INGEST', 'TRANSCRIBE', 'ANALYZE', 'CUT']
  
  for (let i = 0; i < stages.length; i++) {
    onStageChange?.(i)
    onLog?.({ type: 'info', message: `[${stageNames[i]}] Starting...` })
    
    // Simulate progress
    for (let p = 0; p <= 100; p += 10) {
      await new Promise(r => setTimeout(r, 100 + Math.random() * 200))
      onProgress?.(stages[i], p)
      if (p % 30 === 0 && p > 0) {
        onLog?.({ type: 'info', message: `[${stageNames[i]}] ${p}% complete` })
      }
    }
    
    onLog?.({ type: 'success', message: `[${stageNames[i]}] Completed` })
  }
  
  // Generate mock clips
  const mockClips = [
    { id: 1, name: '01_funny_ai_podcast_wild.mp4', start: 120.5, end: 165.2, duration: 44.7, label: 'funny', score: 9, title: 'AI Podcasts Are Wild' },
    { id: 2, name: '02_insightful_future_of_work.mp4', start: 450.0, end: 510.3, duration: 60.3, label: 'insightful', score: 8, title: 'Future of Work' },
    { id: 3, name: '03_story_startup_journey.mp4', start: 1200.5, end: 1280.0, duration: 79.5, label: 'story', score: 7, title: 'Startup Journey' },
    { id: 4, name: '04_controversial_hot_take.mp4', start: 2100.0, end: 2175.5, duration: 75.5, label: 'controversial', score: 8, title: 'Hot Take on AI' },
    { id: 5, name: '05_highlight_key_insight.mp4', start: 3000.0, end: 3060.0, duration: 60.0, label: 'highlight', score: 9, title: 'Key Insight' },
  ]
  
  for (const clip of mockClips) {
    await new Promise(r => setTimeout(r, 300))
    onClip?.(clip)
    onLog?.({ type: 'success', message: `Created clip: ${clip.name}` })
  }
  
  onStats?.({ 
    duration: 3727, 
    segments: 1247, 
    cutsFound: mockClips.length, 
    clipsCreated: mockClips.length,
    processingTime: 45000 
  })
  
  onComplete?.({ clips: mockClips, stats: { clipsCreated: mockClips.length } })
  onStatusChange?.('completed')
}

export function usePipeline(callbacks = {}) {
  const socketRef = useRef(null)
  const reconnectTimeoutRef = useRef(null)
  const isConnectingRef = useRef(false)

  const {
    onStatusChange,
    onStageChange,
    onProgress,
    onLog,
    onClip,
    onStats,
    onComplete,
    onError,
  } = callbacks

  const connect = useCallback(() => {
    if (socketRef.current?.connected || isConnectingRef.current) return
    
    isConnectingRef.current = true
    
    // Try to connect to backend WebSocket server
    const socket = io('http://localhost:8000', {
      transports: ['websocket', 'polling'],
      reconnection: true,
      reconnectionAttempts: 10,
      reconnectionDelay: 1000,
      timeout: 10000,
    })

    socket.on('connect', () => {
      console.log('[Pipeline] Connected to backend')
      isConnectingRef.current = false
      onStatusChange?.('idle')
    })

    socket.on('disconnect', (reason) => {
      console.log('[Pipeline] Disconnected:', reason)
      isConnectingRef.current = false
    })

    socket.on('connect_error', (error) => {
      console.log('[Pipeline] Connection error:', error.message)
      isConnectingRef.current = false
      // Fallback to polling mode simulation
      simulatePipeline({ name: 'demo.mp3' }, {}, callbacks)
    })

    // Pipeline events
    socket.on('pipeline:status', (data) => {
      onStatusChange?.(data.status)
    })

    socket.on('pipeline:stage', (data) => {
      onStageChange?.(data.stageIndex)
    })

    socket.on('pipeline:progress', (data) => {
      onProgress?.(data.stageId, data.progress)
    })

    socket.on('pipeline:log', (data) => {
      onLog?.(data)
    })

    socket.on('pipeline:clip', (data) => {
      onClip?.(data)
    })

    socket.on('pipeline:stats', (data) => {
      onStats?.(data)
    })

    socket.on('pipeline:complete', (data) => {
      onComplete?.(data)
    })

    socket.on('pipeline:error', (data) => {
      onError?.(data)
    })

    socketRef.current = socket
  }, [onStatusChange, onStageChange, onProgress, onLog, onClip, onStats, onComplete, onError])

  const disconnect = useCallback(() => {
    if (socketRef.current) {
      socketRef.current.disconnect()
      socketRef.current = null
    }
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current)
    }
  }, [])

  const startPipeline = useCallback(async (file, config) => {
    if (!socketRef.current?.connected) {
      // Simulate pipeline for demo
      return simulatePipeline(file, config, callbacks)
    }
    
    socketRef.current.emit('pipeline:start', { file, config })
  }, [])

  const pausePipeline = useCallback(() => {
    if (socketRef.current?.connected) {
      socketRef.current.emit('pipeline:pause')
    }
  }, [])

  const resumePipeline = useCallback(() => {
    if (socketRef.current?.connected) {
      socketRef.current.emit('pipeline:resume')
    }
  }, [])

  const stopPipeline = useCallback(() => {
    if (socketRef.current?.connected) {
      socketRef.current.emit('pipeline:stop')
    }
  }, [])

  const updateConfig = useCallback((key, value) => {
    if (socketRef.current?.connected) {
      socketRef.current.emit('pipeline:config', { [key]: value })
    }
  }, [])

  return {
    connect,
    disconnect,
    startPipeline,
    pausePipeline,
    resumePipeline,
    stopPipeline,
    updateConfig,
  }
}