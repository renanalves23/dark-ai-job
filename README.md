# Cuts Maker AI

Pipeline 100% local para transcrever áudios de podcasts/vídeos, identificar os melhores trechos (engraçados, insights, histórias) com uma IA local (Ollama) e cortar automaticamente o vídeo original pronto para subir no YouTube.

## Estrutura de Pastas

```text
cuts-maker-ai/
├── audios/
│   ├── in/          # Coloque aqui o(s) áudio(s) (.mp3, .wav, .m4a...) para análise
│   └── out/         # Saída da análise por arquivo:
│                    #   transcript.json, subtitles.srt, raw_cuts.json, cuts.json, feedback.json
├── videos/
│   ├── in/          # Coloque aqui o vídeo original (.mp4, .mkv, .mov...) correspondente ao áudio
│   └── out/         # Saída dos cortes finais (.mp4) + metadados (.json) com título e descrição
├── models/medium/   # Modelo local do faster-whisper
├── pipeline.py      # Comando único que executa todo o processo
└── src/             # Módulos (ingest, transcribe, analyze, cut)
```

> **Como o vídeo é vinculado ao áudio:** o pipeline procura em `videos/in/` um vídeo com o **mesmo nome base** do áudio em `audios/in/` (ex.: `episodio.mp3` ↔ `episodio.mp4`). Se houver apenas um vídeo em `videos/in/`, ele usa esse vídeo automaticamente.

---

## Como Rodar Tudo com Um Único Comando

Certifique-se de que o **Docker** e o **Ollama** (com o modelo `llama3.1:8b` ou outro instalado) estejam rodando no seu Mac, e execute:

```bash
docker compose run --rm audio-cuts python pipeline.py
```

O que esse comando faz automaticamente:
1. **Ingestão (`audios/in/`)**: lê cada áudio presente em `audios/in/`.
2. **Transcrição (`audios/out/<nome>/`)**: roda o `faster-whisper` local com `word_timestamps=True`, gerando `transcript.json` e `subtitles.srt` (fica em cache para próximas execuções).
3. **Análise com IA Local (`audios/out/<nome>/`)**: envia janelas de 4 minutos com sobreposição para o Ollama local (`llama3.1:8b`), gerando `raw_cuts.json`, `cuts.json` e `feedback.json`.
4. **Corte do Vídeo (`videos/in/` → `videos/out/<nome>/`)**: pega o vídeo correspondente em `videos/in/`, corta cada trecho aprovado em `cuts.json` via `ffmpeg` e salva cada `.mp4` junto com um `.json` contendo `title`, `label`, `score`, `start`, `end` e `reason`.

---

## Comandos Úteis

Reprocessar **apenas a análise da IA e os cortes** (sem transcrever de novo), testando outro modelo ou nota mínima:
```bash
docker compose run --rm audio-cuts python pipeline.py --from-stage analyze --force --model llama3.1:8b --min-score 6
```

Gerar os vídeos cortados **com legendas queimadas na imagem**:
```bash
docker compose run --rm audio-cuts python pipeline.py --from-stage cut --burn-subs
```

Rodar os testes unitários localmente:
```bash
python3 -m unittest discover -s tests -v
```
