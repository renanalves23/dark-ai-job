from __future__ import annotations

import argparse
import json
from pathlib import Path
import unicodedata

from src.analyze import DEFAULT_MODEL, DEFAULT_OLLAMA_HOST, analyze_transcript
from src.cut import cut_clips
from src.ingest import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS, ingest_media
from src.transcribe import transcribe_audio

STAGES = ("ingest", "transcribe", "analyze", "cut")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def find_input_audios(audios_in_dir: Path) -> list[Path]:
    if not audios_in_dir.exists():
        return []
    return sorted(
        p
        for p in audios_in_dir.iterdir()
        if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    )


def find_matching_video(audio_path: Path, videos_in_dir: Path) -> Path | None:
    if not videos_in_dir.exists():
        return None
    videos = sorted(
        p
        for p in videos_in_dir.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    )
    if not videos:
        return None

    target_stem = _norm(audio_path.stem)
    for video in videos:
        if _norm(video.stem) == target_stem:
            return video

    if len(videos) == 1:
        return videos[0]

    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Processa áudios em audios/in -> gera transcrição, legendas e cortes JSON em audios/out "
            "-> corta o vídeo correspondente em videos/in -> salva os clipes em videos/out."
        )
    )
    parser.add_argument(
        "input_file",
        type=Path,
        nargs="?",
        default=None,
        help="Opcional: caminho direto para um arquivo de áudio ou vídeo. Se omitido, processa todos os arquivos de audios/in.",
    )
    parser.add_argument(
        "--audios-in",
        type=Path,
        default=Path("audios/in"),
        help="Pasta de entrada de áudios (padrão: audios/in).",
    )
    parser.add_argument(
        "--audios-out",
        type=Path,
        default=Path("audios/out"),
        help="Pasta de saída de transcrições, legendas e JSONs (padrão: audios/out).",
    )
    parser.add_argument(
        "--videos-in",
        type=Path,
        default=Path("videos/in"),
        help="Pasta de entrada de vídeos (padrão: videos/in).",
    )
    parser.add_argument(
        "--videos-out",
        type=Path,
        default=Path("videos/out"),
        help="Pasta de saída dos vídeos cortados (padrão: videos/out).",
    )
    parser.add_argument(
        "--whisper-model",
        default="./models/medium",
        help="Modelo local do faster-whisper (padrão: ./models/medium).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Modelo local do Ollama para análise de cortes (padrão: {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--ollama-host",
        default=DEFAULT_OLLAMA_HOST,
        help=f"URL base do Ollama (padrão: {DEFAULT_OLLAMA_HOST}).",
    )
    parser.add_argument(
        "--from-stage",
        choices=STAGES,
        default="ingest",
        help="Inicia a partir de uma etapa específica reutilizando arquivos em cache.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reprocessa etapas mesmo quando os arquivos de saída já existem.",
    )
    parser.add_argument(
        "--min-duration",
        type=float,
        default=6.0,
        help="Duração mínima do corte em segundos (padrão: 6).",
    )
    parser.add_argument(
        "--max-duration",
        type=float,
        default=90.0,
        help="Duração máxima do corte em segundos (padrão: 90).",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=4,
        help="Nota mínima da IA (1-10) para manter o corte (padrão: 4).",
    )
    parser.add_argument(
        "--pad",
        type=float,
        default=0.5,
        help="Margem em segundos adicionada antes e depois de cada corte (padrão: 0.5).",
    )
    parser.add_argument(
        "--burn-subs",
        action="store_true",
        help="Queima as legendas (.srt) nos vídeos cortados.",
    )
    return parser


def process_item(input_path: Path, args: argparse.Namespace) -> None:
    start_idx = STAGES.index(args.from_stage)

    ingest_res = ingest_media(
        input_path,
        output_root=args.audios_out,
        force=args.force and start_idx <= 0,
    )
    audio_out_dir = ingest_res.output_dir
    print(
        f"\n[1/4 Ingest] {ingest_res.media_type.upper()} -> {ingest_res.audio_path.name}"
    )

    transcript_path = audio_out_dir / "transcript.json"
    srt_path = audio_out_dir / "subtitles.srt"

    if start_idx <= 1:
        transcript_path, srt_path, segments = transcribe_audio(
            audio_path=ingest_res.audio_path,
            output_dir=audio_out_dir,
            model_path=args.whisper_model,
            force=args.force,
        )
    else:
        if not transcript_path.exists():
            raise FileNotFoundError(
                f"Não é possível iniciar em '{args.from_stage}': {transcript_path} não encontrado."
            )
        segments = json.loads(transcript_path.read_text(encoding="utf-8"))["segments"]
    print(f"[2/4 Transcribe] {len(segments)} segmentos -> {srt_path}")

    cuts_path = audio_out_dir / "cuts.json"
    if start_idx <= 2:
        cuts_path, cuts = analyze_transcript(
            segments=segments,
            output_dir=audio_out_dir,
            model=args.model,
            ollama_host=args.ollama_host,
            min_duration=args.min_duration,
            max_duration=args.max_duration,
            min_score=args.min_score,
            force=args.force,
        )
    else:
        if not cuts_path.exists():
            raise FileNotFoundError(
                f"Não é possível iniciar em '{args.from_stage}': {cuts_path} não encontrado."
            )
        cuts = json.loads(cuts_path.read_text(encoding="utf-8"))
    print(f"[3/4 Analyze] {len(cuts)} corte(s) encontrado(s) -> {cuts_path}")

    if not cuts:
        print(
            "[4/4 Cut] Nenhum corte atingiu os critérios. Tente reduzir --min-score ou --min-duration."
        )
        return

    if ingest_res.media_type == "video":
        cut_source = ingest_res.source_path
        cut_media_type = "video"
        clips_out_dir = args.videos_out / ingest_res.source_path.stem
    else:
        matched_video = find_matching_video(ingest_res.source_path, args.videos_in)
        if matched_video:
            cut_source = matched_video
            cut_media_type = "video"
            clips_out_dir = args.videos_out / matched_video.stem
            print(f"[4/4 Cut] Vídeo encontrado em videos/in -> {matched_video.name}")
        else:
            cut_source = ingest_res.source_path
            cut_media_type = "audio"
            clips_out_dir = audio_out_dir / "clips"
            print(
                "[4/4 Cut] Nenhum vídeo correspondente em videos/in; gerando cortes de áudio."
            )

    clips = cut_clips(
        source_path=cut_source,
        media_type=cut_media_type,
        cuts=cuts,
        output_dir=clips_out_dir,
        pad_seconds=args.pad,
        burn_subtitles=args.burn_subs,
        srt_path=srt_path,
    )
    print(f"[4/4 Cut] {len(clips)} clipe(s) gerado(s) em {clips_out_dir}:")
    for clip in clips:
        print(f"  - {clip}")


def main() -> None:
    args = build_parser().parse_args()

    if args.input_file is not None:
        process_item(args.input_file, args)
        return

    audios = find_input_audios(args.audios_in)
    if not audios:
        raise FileNotFoundError(
            f"Nenhum arquivo de áudio encontrado em '{args.audios_in}'. "
            "Coloque um áudio em audios/in/ ou passe um arquivo como argumento."
        )

    for audio in audios:
        process_item(audio, args)


if __name__ == "__main__":
    main()
