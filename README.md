# Cuts Maker AI

Pipeline 100% local (CLI + Web Dashboard) para transcrever áudios/vídeos de podcasts, identificar os melhores cortes com IA local (Ollama), curar/ajustar timestamps opcionalmente em **Review Mode**, e renderizar clipes com legendas `.srt` sincronizadas por corte via FFmpeg.

## Estrutura de Pastas

```text
cuts-maker-ai/
├── audios/
│   ├── in/          # Áudios de entrada (.mp3, .wav, .m4a, .flac...)
│   └── out/         # Saída por episódio (transcript.json, subtitles.srt, cuts.json, feedback.json, job.json)
├── videos/
│   ├── in/          # Vídeos originais (.mp4, .mkv, .mov...) pareados automaticamente pelo mesmo nome base
│   └── out/         # Clipes renderizados (.mp4) + metadados (.json) + legendas deslocadas (.srt)
├── src/
│   ├── engine.py    # Deep module PipelineEngine compartilhado entre CLI e Web
│   ├── jobs.py      # Fila sequencial de Jobs + hidratação automática do disco
│   ├── web.py       # API FastAPI (REST + SSE + HTTP Range Media Streaming)
│   ├── ingest.py    # Detecção de mídia e extração WAV 16kHz mono
│   ├── transcribe.py# faster-whisper com cache de modelo em memória e progresso real
│   ├── analyze.py   # Chunking com overlap + inferência estruturada no Ollama
│   └── cut.py       # Corte FFmpeg cancelável + deslocamento de timestamps SRT por clipe
├── frontend/        # Dashboard React + TypeScript estrito + Tailwind CSS
├── pipeline.py      # Adaptador CLI
└── run_dashboard.py # Runner unificado (dev / prod / backend-only / frontend-only)
```

---

## Como Rodar o Dashboard Web (Recomendado — `.venv` Nativo no Mac)

Certifique-se de que o **Ollama** esteja rodando localmente (`ollama serve`) e execute:

```bash
./start_dashboard.sh
# ou:
.venv/bin/python run_dashboard.py --mode dev

# Para liberar as portas padrão do dashboard (3000 e 8000):
./stop_dashboard.sh

# Ou informar portas específicas:
./stop_dashboard.sh 3000 8000
```

- **Dashboard (Dev)**: http://localhost:3000
- **API & Health**: http://localhost:8000/api/health
- **Modo Produção (SPA servida pelo FastAPI em porta única)**:
  ```bash
  .venv/bin/python run_dashboard.py --mode prod
  ```

---

## Como Rodar via CLI

Processar todos os arquivos de `audios/in/` pareando automaticamente com `videos/in/`:

```bash
.venv/bin/python pipeline.py
```

Rodar em **Review Mode** (pausa após `analyze` gerando `feedback.json`):

```bash
.venv/bin/python pipeline.py episodio.mp4 --review
```

Gerar clipes com **legendas queimadas e deslocadas por clipe**:

```bash
.venv/bin/python pipeline.py --from-stage cut --burn-subs
```

---

## Testes & Verificação

```bash
# Testes Python (Engine, SRT shift, FastAPI REST + SSE + Range streaming)
.venv/bin/python -m unittest discover -s tests -v

# Typecheck estrito + Build de produção do Frontend
cd frontend && npm run build
```
