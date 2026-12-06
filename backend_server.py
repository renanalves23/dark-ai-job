#!/usr/bin/env python3
"""
Backend WebSocket Server for Cuts Maker AI Dashboard
Bridges the React frontend to the existing Python pipeline.
"""

import asyncio
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict
from concurrent.futures import ThreadPoolExecutor

import socketio
from aiohttp import web
from aiohttp.web import Request, Response

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from pipeline import main as pipeline_main, build_parser
from src.ingest import ingest_media
from src.transcribe import transcribe_audio
from src.analyze import analyze_transcript
from src.cut import cut_clips

# Socket.IO server
sio = socketio.AsyncServer(
    async_mode='aiohttp',
    cors_allowed_origins='*',
    logger=True,
    engineio_logger=True,
)

app = web.Application()
sio.attach(app)

# Thread pool for running blocking pipeline code
executor = ThreadPoolExecutor(max_workers=2)

# Active pipeline tasks
active_pipelines: Dict[str, 'PipelineTask'] = {}


@dataclass
class PipelineConfig:
    model: str = 'llama3.1:8b'
    ollama_host: str = 'http://localhost:11434'
    whisper_model: str = './models/medium'
    min_duration: float = 15.0
    max_duration: float = 90.0
    min_score: int = 6
    pad: float = 0.5
    burn_subs: bool = False
    force: bool = False
    from_stage: str = 'ingest'


@dataclass
class PipelineTask:
    task_id: str
    file_path: Path
    config: PipelineConfig
    status: str = 'idle'  # idle, running, paused, completed, error
    current_stage: int = 0
    stage_progress: Dict[str, float] = None
    overall_progress: float = 0.0
    logs: list = None
    clips: list = None
    stats: dict = None
    cancelled: bool = False
    paused: bool = False
    pause_event: asyncio.Event = None
    future: asyncio.Future = None

    def __post_init__(self):
        if self.stage_progress is None:
            self.stage_progress = {}
        if self.logs is None:
            self.logs = []
        if self.clips is None:
            self.clips = []
        if self.stats is None:
            self.stats = {
                'duration': 0,
                'segments': 0,
                'cutsFound': 0,
                'clipsCreated': 0,
                'processingTime': 0,
            }
        if self.pause_event is None:
            self.pause_event = asyncio.Event()
            self.pause_event.set()  # Not paused initially


STAGES = ['ingest', 'transcribe', 'analyze', 'cut']


async def emit_log(task_id: str, log_type: str, message: str):
    """Emit a log entry to the frontend."""
    await sio.emit('pipeline:log', {
        'type': log_type,
        'message': message,
        'timestamp': time.time() * 1000,
    }, room=task_id)


async def emit_progress(task_id: str, stage_id: str, progress: float):
    """Emit progress update for a stage."""
    task = active_pipelines.get(task_id)
    if not task:
        return
    
    task.stage_progress[stage_id] = progress
    
    # Calculate overall progress
    stage_index = STAGES.index(stage_id)
    completed_stages = stage_index
    stage_weight = 100 / len(STAGES)
    overall = min(100, completed_stages * stage_weight + (progress / 100) * stage_weight)
    task.overall_progress = overall
    
    await sio.emit('pipeline:progress', {
        'stageId': stage_id,
        'progress': progress,
    }, room=task_id)
    
    await sio.emit('pipeline:stats', {
        'overallProgress': overall,
    }, room=task_id)


async def emit_stage_change(task_id: str, stage_index: int):
    """Emit stage change."""
    task = active_pipelines.get(task_id)
    if not task:
        return
    
    task.current_stage = stage_index
    await sio.emit('pipeline:stage', {
        'stageIndex': stage_index,
    }, room=task_id)


async def emit_status(task_id: str, status: str):
    """Emit status change."""
    task = active_pipelines.get(task_id)
    if not task:
        return
    
    task.status = status
    await sio.emit('pipeline:status', {
        'status': status,
    }, room=task_id)


async def emit_clip(task_id: str, clip: dict):
    """Emit new clip."""
    task = active_pipelines.get(task_id)
    if not task:
        return
    
    task.clips.append(clip)
    task.stats['clipsCreated'] = len(task.clips)
    
    await sio.emit('pipeline:clip', clip, room=task_id)
    await sio.emit('pipeline:stats', {
        'clipsCreated': len(task.clips),
    }, room=task_id)


async def emit_stats(task_id: str, stats: dict):
    """Emit stats update."""
    task = active_pipelines.get(task_id)
    if not task:
        return
    
    task.stats.update(stats)
    await sio.emit('pipeline:stats', stats, room=task_id)


async def run_pipeline_task(task: PipelineTask):
    """Run the pipeline in a background thread."""
    loop = asyncio.get_event_loop()
    start_time = time.time()
    
    try:
        await emit_status(task.task_id, 'running')
        await emit_log(task.task_id, 'info', f'Starting pipeline for {task.file_path.name}')
        
        # Stage 1: Ingest
        await emit_stage_change(task.task_id, 0)
        await emit_log(task.task_id, 'info', '[INGEST] Starting media ingestion...')
        
        def run_ingest():
            return ingest_media(
                task.file_path,
                output_root=Path('output'),
                force=task.config.force,
            )
        
        ingest_result = await loop.run_in_executor(executor, run_ingest)
        await emit_progress(task.task_id, 'ingest', 100)
        await emit_log(task.task_id, 'success', f'[INGEST] {ingest_result.media_type.upper()} detected -> audio: {ingest_result.audio_path.name}')
        
        # Check pause/cancel
        await task.pause_event.wait()
        if task.cancelled:
            return
        
        # Stage 2: Transcribe
        await emit_stage_change(task.task_id, 1)
        await emit_log(task.task_id, 'info', '[TRANSCRIBE] Loading Whisper model...')
        
        transcript_path = ingest_result.output_dir / 'transcript.json'
        srt_path = ingest_result.output_dir / 'subtitles.srt'
        
        def run_transcribe():
            return transcribe_audio(
                audio_path=ingest_result.audio_path,
                output_dir=ingest_result.output_dir,
                model_path=task.config.whisper_model,
                device='cpu',
                compute_type='int8',
                beam_size=5,
                force=task.config.force,
            )
        
        # Simulate progress during transcription
        progress_task = asyncio.create_task(simulate_transcribe_progress(task.task_id))
        
        transcript_path, srt_path, segments = await loop.run_in_executor(executor, run_transcribe)
        
        progress_task.cancel()
        await emit_progress(task.task_id, 'transcribe', 100)
        await emit_log(task.task_id, 'success', f'[TRANSCRIBE] {len(segments)} segments -> {srt_path.name}')
        
        await emit_stats(task.task_id, {
            'duration': sum(s['end'] - s['start'] for s in segments),
            'segments': len(segments),
        })
        
        # Check pause/cancel
        await task.pause_event.wait()
        if task.cancelled:
            return
        
        # Stage 3: Analyze
        await emit_stage_change(task.task_id, 2)
        await emit_log(task.task_id, 'info', f'[ANALYZE] Starting LLM analysis with {task.config.model}...')
        
        def run_analyze():
            return analyze_transcript(
                segments=segments,
                output_dir=ingest_result.output_dir,
                model=task.config.model,
                ollama_host=task.config.ollama_host,
                min_duration=task.config.min_duration,
                max_duration=task.config.max_duration,
                min_score=task.config.min_score,
                force=task.config.force,
            )
        
        # Simulate progress during analysis
        progress_task = asyncio.create_task(simulate_analyze_progress(task.task_id))
        
        cuts_path, cuts = await loop.run_in_executor(executor, run_analyze)
        
        progress_task.cancel()
        await emit_progress(task.task_id, 'analyze', 100)
        await emit_log(task.task_id, 'success', f'[ANALYZE] {len(cuts)} clips found -> {cuts_path.name}')
        
        await emit_stats(task.task_id, {
            'cutsFound': len(cuts),
        })
        
        # Check pause/cancel
        await task.pause_event.wait()
        if task.cancelled:
            return
        
        # Stage 4: Cut
        await emit_stage_change(task.task_id, 3)
        await emit_log(task.task_id, 'info', '[CUT] Generating video clips...')
        
        if not cuts:
            await emit_log(task.task_id, 'warning', '[CUT] No clips met the criteria. Try lowering --min-score or --min-duration.')
            await emit_progress(task.task_id, 'cut', 100)
        else:
            def run_cut():
                return cut_clips(
                    source_path=ingest_result.source_path,
                    media_type=ingest_result.media_type,
                    cuts=cuts,
                    output_dir=ingest_result.output_dir,
                    pad_seconds=task.config.pad,
                    burn_subtitles=task.config.burn_subs,
                    srt_path=srt_path,
                )
            
            # Simulate progress during cutting
            progress_task = asyncio.create_task(simulate_cut_progress(task.task_id, len(cuts)))
            
            clips = await loop.run_in_executor(executor, run_cut)
            
            progress_task.cancel()
            
            for i, clip_path in enumerate(clips):
                clip_info = {
                    'id': i + 1,
                    'name': clip_path.name,
                    'start': cuts[i]['start'],
                    'end': cuts[i]['end'],
                    'duration': cuts[i]['duration'],
                    'label': cuts[i]['label'],
                    'score': cuts[i]['score'],
                    'title': cuts[i]['title'],
                    'reason': cuts[i]['reason'],
                }
                await emit_clip(task.task_id, clip_info)
            
            await emit_progress(task.task_id, 'cut', 100)
            await emit_log(task.task_id, 'success', f'[CUT] Created {len(clips)} clip(s) in {ingest_result.output_dir / "clips"}')
        
        # Complete
        processing_time = int((time.time() - start_time) * 1000)
        await emit_stats(task.task_id, {
            'processingTime': processing_time,
        })
        
        await emit_status(task.task_id, 'completed')
        await sio.emit('pipeline:complete', {
            'clips': [c for c in task.clips],
            'stats': task.stats,
        }, room=task.task_id)
        
    except asyncio.CancelledError:
        await emit_status(task.task_id, 'error')
        await emit_log(task.task_id, 'error', 'Pipeline cancelled')
    except Exception as e:
        await emit_status(task.task_id, 'error')
        await emit_log(task.task_id, 'error', f'Pipeline error: {str(e)}')
        await sio.emit('pipeline:error', {
            'message': str(e),
        }, room=task.task_id)


async def simulate_transcribe_progress(task_id: str):
    """Simulate transcription progress updates."""
    try:
        for i in range(1, 20):
            await asyncio.sleep(2)
            progress = min(95, i * 5)
            await emit_progress(task_id, 'transcribe', progress)
            if i % 4 == 0:
                await emit_log(task_id, 'info', f'[TRANSCRIBE] {progress}% complete')
    except asyncio.CancelledError:
        pass


async def simulate_analyze_progress(task_id: str):
    """Simulate analysis progress updates."""
    try:
        for i in range(1, 15):
            await asyncio.sleep(3)
            progress = min(95, i * 7)
            await emit_progress(task_id, 'analyze', progress)
            if i % 3 == 0:
                await emit_log(task_id, 'info', f'[ANALYZE] Processing chunk {i}...')
    except asyncio.CancelledError:
        pass


async def simulate_cut_progress(task_id: str, num_clips: int):
    """Simulate cutting progress updates."""
    try:
        for i in range(num_clips):
            await asyncio.sleep(1)
            progress = min(95, (i + 1) * 100 / num_clips)
            await emit_progress(task_id, 'cut', progress)
            await emit_log(task_id, 'info', f'[CUT] Creating clip {i + 1}/{num_clips}...')
    except asyncio.CancelledError:
        pass


# Socket.IO event handlers
@sio.event
async def connect(sid, environ):
    print(f'Client connected: {sid}')
    await sio.emit('pipeline:status', {'status': 'idle'}, room=sid)


@sio.event
async def disconnect(sid):
    print(f'Client disconnected: {sid}')
    # Clean up any tasks for this client
    for task_id, task in list(active_pipelines.items()):
        if task.future and not task.future.done():
            task.cancelled = True
            task.pause_event.set()
            task.future.cancel()


@sio.event
async def pipeline_start(sid, data):
    """Start a new pipeline task."""
    file_info = data.get('file')
    config_data = data.get('config', {})
    
    if not file_info:
        await sio.emit('pipeline:error', {'message': 'No file provided'}, room=sid)
        return
    
    # Create task
    task_id = str(uuid.uuid4())[:8]
    file_path = Path(file_info.get('path', file_info.get('name', '')))
    
    if not file_path.exists():
        # Try to find in current directory
        file_path = Path.cwd() / file_info.get('name', '')
    
    if not file_path.exists():
        await sio.emit('pipeline:error', {'message': f'File not found: {file_path}'}, room=sid)
        return
    
    config = PipelineConfig(**config_data)
    task = PipelineTask(
        task_id=task_id,
        file_path=file_path,
        config=config,
    )
    
    active_pipelines[task_id] = task
    
    # Join room for this task
    await sio.enter_room(sid, task_id)
    
    # Start pipeline
    task.future = asyncio.create_task(run_pipeline_task(task))
    
    await sio.emit('pipeline:status', {'status': 'running'}, room=task_id)


@sio.event
async def pipeline_pause(sid, data):
    """Pause the pipeline."""
    task_id = data.get('taskId')
    task = active_pipelines.get(task_id)
    if task and task.status == 'running':
        task.paused = True
        task.pause_event.clear()
        task.status = 'paused'
        await emit_status(task_id, 'paused')
        await emit_log(task_id, 'warning', 'Pipeline paused')


@sio.event
async def pipeline_resume(sid, data):
    """Resume the pipeline."""
    task_id = data.get('taskId')
    task = active_pipelines.get(task_id)
    if task and task.status == 'paused':
        task.paused = False
        task.pause_event.set()
        task.status = 'running'
        await emit_status(task_id, 'running')
        await emit_log(task_id, 'info', 'Pipeline resumed')


@sio.event
async def pipeline_stop(sid, data):
    """Stop the pipeline."""
    task_id = data.get('taskId')
    task = active_pipelines.get(task_id)
    if task:
        task.cancelled = True
        task.pause_event.set()
        if task.future and not task.future.done():
            task.future.cancel()
        await emit_status(task_id, 'error')
        await emit_log(task_id, 'error', 'Pipeline stopped by user')


@sio.event
async def pipeline_config(sid, data):
    """Update pipeline configuration."""
    task_id = data.get('taskId')
    key = data.get('key')
    value = data.get('value')
    
    task = active_pipelines.get(task_id)
    if task and hasattr(task.config, key):
        setattr(task.config, key, value)
        await emit_log(task_id, 'info', f'Config updated: {key} = {value}')


# HTTP routes
async def index(request: Request) -> Response:
    """Serve the frontend index.html in production."""
    frontend_dist = Path(__file__).parent / 'frontend' / 'dist'
    index_file = frontend_dist / 'index.html'
    if index_file.exists():
        return web.FileResponse(index_file)
    return web.Response(text='Frontend not built. Run `npm run build` in frontend/', status=404)


async def health(request: Request) -> Response:
    """Health check endpoint."""
    return web.json_response({'status': 'ok', 'active_tasks': len(active_pipelines)})


app.router.add_get('/', index)
app.router.add_get('/health', health)
app.router.add_static('/assets', Path(__file__).parent / 'frontend' / 'dist' / 'assets', name='assets')


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Cuts Maker AI Backend Server')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=8000, help='Port to listen on')
    parser.add_argument('--dev', action='store_true', help='Development mode (no static files)')
    
    args = parser.parse_args()
    
    if args.dev:
        # Remove static file routes in dev mode
        routes_to_remove = []
        for r in list(app.router.routes()):
            name = getattr(r, 'name', None)
            if name is not None and name.startswith('static'):
                routes_to_remove.append(r)
        for r in routes_to_remove:
            app.router.routes().remove(r)
    
    print(f'Starting Cuts Maker AI Backend on http://{args.host}:{args.port}')
    print('WebSocket endpoint: ws://localhost:8000/socket.io/')
    
    web.run_app(app, host=args.host, port=args.port)