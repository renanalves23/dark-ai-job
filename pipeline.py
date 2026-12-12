from __future__ import annotations

import argparse
from pathlib import Path

from src.analyze import DEFAULT_MIN_CUTS, DEFAULT_MODEL, DEFAULT_OLLAMA_HOST
from src.engine import (
    STAGES,
    JobConfig,
    PipelineEngine,
    WorkspacePaths,
    find_input_audios,
    find_matching_video,
)

__all__ = [
    "STAGES",
    "build_parser",
    "find_input_audios",
    "find_matching_video",
    "main",
    "process_item",
]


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
        default=15.0,
        help="Duração mínima do corte em segundos (padrão: 15).",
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
        default=6,
        help="Nota mínima da IA (1-10) para manter o corte (padrão: 6).",
    )
    parser.add_argument(
        "--min-cuts",
        type=int,
        default=DEFAULT_MIN_CUTS,
        help=f"Número mínimo garantido de cortes por mídia (0 desativa fallback; padrão: {DEFAULT_MIN_CUTS}).",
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
        help="Queima as legendas (.srt) deslocadas por clipe nos vídeos cortados.",
    )
    parser.add_argument(
        "--review",
        action="store_true",
        help="Para após a análise (awaiting_review) gerando feedback.json para curadoria antes do corte.",
    )
    return parser


def process_item(input_path: Path, args: argparse.Namespace) -> None:
    workspace = WorkspacePaths(
        audios_in=args.audios_in,
        audios_out=args.audios_out,
        videos_in=args.videos_in,
        videos_out=args.videos_out,
    )
    engine = PipelineEngine(workspace=workspace)
    config = JobConfig(
        whisper_model=args.whisper_model,
        model=args.model,
        ollama_host=args.ollama_host,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        min_score=args.min_score,
        min_cuts=args.min_cuts,
        pad_seconds=args.pad,
        burn_subtitles=args.burn_subs,
        force=args.force,
        from_stage=args.from_stage,
        execution_mode="review" if getattr(args, "review", False) else "auto_cut",
    )

    def print_cli_event(event: dict) -> None:
        if event.get("type") == "log":
            print(event["message"])

    result = engine.run_job(input_path, config=config, on_event=print_cli_event)
    for clip in result.rendered_clips:
        print(f"  - {result.clips_out_dir / clip['name']}")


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
