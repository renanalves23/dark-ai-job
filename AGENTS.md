# AGENTS.md

## Project Overview

Cuts Maker AI is a local-first podcast and video highlight pipeline with a CLI (`pipeline.py`) and a real-time Web Dashboard (`src/web.py` + `frontend/`). Both adapters drive the same `PipelineEngine` (`src/engine.py`) over the canonical workspace directories `audios/{in,out}` and `videos/{in,out}`.

## Commands

- **Python interpreter**: always use `.venv/bin/python` (never bare `python3`).
- **Run Python tests**: `.venv/bin/python -m unittest discover -s tests -v`
- **Frontend typecheck**: `cd frontend && npx tsc --noEmit`
- **Frontend build**: `cd frontend && npm run build`
- **Run Dashboard (dev)**: `.venv/bin/python run_dashboard.py --mode dev`
- **Run CLI pipeline**: `.venv/bin/python pipeline.py`

## Coding Standards

- Follow the domain language in `GLOSSARY.md` across types, endpoints, functions, and tests.
- Design deep modules (`src/engine.py`, `src/jobs.py`, `src/web.py`): keep public interfaces small, inject external collaborators at internal seams for testing, and never duplicate pipeline orchestration across CLI and Web adapters.
- Frontend uses strict TypeScript (`strict: true`). Never use dynamic Tailwind class string interpolation (`bg-${color}-500`); always map variants through static lookup objects so Tailwind's scanner retains every class.
- Never fabricate fake progress loops (`sleep` timers); report real stage and item progress from the engine.

## Agent skills

### Issue tracker

Issues and specs live as local markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the five default canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` + `docs/adr/` at the repo root). See `docs/agents/domain.md`.

DO NOT READ .env