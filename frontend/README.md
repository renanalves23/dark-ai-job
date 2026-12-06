# Cuts Maker AI - Neural Pipeline Dashboard

A futuristic React dashboard for monitoring and controlling the Cuts Maker AI pipeline in real-time.

## Features

- 🎯 **Real-time Pipeline Visualization** - 4-stage pipeline with live progress tracking
- 📊 **Progress Bars** - Detailed, compact, and minimal views with sub-task tracking
- 🖥️ **System Logs Console** - Filterable, searchable logs with auto-scroll
- 📈 **Stats Panel** - Live metrics, processing speed, stage timings
- 🎬 **Clip Gallery** - Grid/list view with preview, metadata, download
- ⚙️ **Control Panel** - Start/pause/stop, model selection, parameters
- 📁 **File Drop Zone** - Drag & drop with validation
- 🌙 **Cyberpunk Theme** - Dark mode with neon accents

## Quick Start

### Development (with hot reload)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000

### Production Build

```bash
cd frontend
npm run build
npm run preview
```

## Running with Backend

The frontend connects to a WebSocket backend on `http://localhost:8000`. You have two options:

### Option 1: Integrated (Recommended)
Run the Python backend server that bridges the frontend to your existing pipeline:

```bash
# From project root
python backend_server.py
```

Then in another terminal:
```bash
cd frontend
npm run dev
```

### Option 2: Standalone Frontend (Demo Mode)
The frontend includes a simulation mode that works without the backend - perfect for UI development.

## Architecture

```
frontend/
├── src/
│   ├── components/       # React components
│   │   ├── PipelineVisualizer.jsx
│   │   ├── ProgressBars.jsx
│   │   ├── LogConsole.jsx
│   │   ├── StatsPanel.jsx
│   │   ├── FileDropZone.jsx
│   │   ├── ControlPanel.jsx
│   │   └── ClipGallery.jsx
│   ├── hooks/
│   │   └── usePipeline.js      # WebSocket connection & pipeline control
│   ├── utils/
│   │   └── formatters.js       # Time, size, number formatting
│   ├── App.jsx           # Main app component
│   ├── main.jsx          # Entry point
│   └── index.css         # Tailwind + custom styles
├── public/
│   └── favicon.svg
├── index.html
├── package.json
├── vite.config.js
├── tailwind.config.js
└── postcss.config.js
```

## Pipeline Stages

1. **INGEST** - Media detection, audio extraction (FFmpeg), WAV conversion
2. **TRANSCRIBE** - Whisper speech-to-text (faster-whisper, offline)
3. **ANALYZE** - LLM highlight detection (Ollama local models)
4. **CUT** - FFmpeg clip generation with optional subtitle burning

## Configuration

The dashboard controls these pipeline parameters:

| Parameter | Default | Range | Description |
|-----------|---------|-------|-------------|
| LLM Model | llama3.1:8b | Various | Ollama model for analysis |
| Whisper Model | ./models/medium | tiny/large-v3 | faster-whisper model |
| Min Duration | 15s | 5-60s | Minimum clip length |
| Max Duration | 90s | 30-300s | Maximum clip length |
| Min Score | 6/10 | 1-10 | Quality threshold |
| Padding | 0.5s | 0-5s | Extra time around cuts |
| Burn Subtitles | false | - | Embed SRT in video |

## WebSocket API

The backend expects these events:

### Client → Server
- `pipeline:start` - `{ file, config }`
- `pipeline:pause`
- `pipeline:resume`
- `pipeline:stop`
- `pipeline:config` - `{ key, value }`

### Server → Client
- `pipeline:status` - `{ status }`
- `pipeline:stage` - `{ stageIndex }`
- `pipeline:progress` - `{ stageId, progress }`
- `pipeline:log` - `{ type, message }`
- `pipeline:clip` - `{ clip }`
- `pipeline:stats` - `{ stats }`
- `pipeline:complete` - `{ clips, stats }`
- `pipeline:error` - `{ message }`

## Customization

### Theme Colors
Edit `tailwind.config.js` to customize the cyberpunk color palette.

### Add New Stages
1. Add to `STAGES` array in `App.jsx`
2. Add icon to `STAGE_ICONS` in `PipelineVisualizer.jsx`
3. Add details to `STAGE_DETAILS` in `PipelineVisualizer.jsx`
4. Add config to `STAGE_CONFIG` in `ProgressBars.jsx`

## Requirements

- Node.js 18+
- npm 9+
- Modern browser with WebSocket support

## License

Part of Cuts Maker AI project.