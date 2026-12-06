import argparse
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from .captions import CaptionError, load_model, write_captions
from .detection import Clip, detect_clips
from .media import MediaError, audio_levels, export_clip, probe_video


def seconds(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("informe os segundos como número, usando ponto decimal") from exc
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("os segundos devem ser finitos e não negativos")
    return number


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Detecta e exporta cortes verticais de uma gravação local.",
    )
    parser.add_argument("video", type=Path, help="arquivo de vídeo local")
    parser.add_argument("--saida", type=Path, default=Path("cortes"), help="pasta de saída (cortes)")
    parser.add_argument("--duracao", type=seconds, default=30.0, help="duração do corte em segundos (30)")
    parser.add_argument("--max-cortes", type=int, default=5, help="limite de sugestões por áudio (5)")
    parser.add_argument("--inicio", type=seconds, help="início em segundos para gerar um único corte manual")
    parser.add_argument("--listar", action="store_true", help="lista os intervalos sem exportar")
    parser.add_argument("--modelo", type=Path, help="diretório local de um modelo faster-whisper")
    parser.add_argument("--idioma", help="idioma da transcrição, como pt (padrão: detecção automática)")
    args = parser.parse_args(argv)
    if args.duracao <= 0 or args.max_cortes <= 0:
        parser.error("--duracao e --max-cortes devem ser maiores que zero")
    if args.idioma and args.modelo is None:
        parser.error("--idioma requer --modelo")
    if args.listar and args.modelo is not None:
        parser.error("--modelo é usado na exportação. Remova --listar para gerar legendas")
    return args


def export_batch(
    source: Path, clips: list[Clip], output: Path, model_dir: Path | None, language: str | None,
) -> Path:
    model = load_model(model_dir) if model_dir is not None else None
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".open-stream-clipper-", dir=output) as staging:
        batch = Path(staging) / "lote"
        batch.mkdir()
        manifest = []
        for index, clip in enumerate(clips, start=1):
            video = batch / f"corte-{index:02d}.mp4"
            export_clip(source, video, start=clip.start, duration=clip.duration)
            item = {
                "video": video.name,
                "inicio_segundos": round(clip.start, 3),
                "fim_segundos": round(clip.end, 3),
            }
            if model is not None:
                subtitle = video.with_suffix(".srt")
                item["falas"] = write_captions(model, video, subtitle, language=language)
                item["legenda"] = subtitle.name
            manifest.append(item)
        (batch / "cortes.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        return batch.rename(output / f"lote-{uuid4().hex}")


def main(argv: list[str] | None = None) -> int:
    args = arguments(argv)
    try:
        source = args.video.resolve(strict=True)
        if not source.is_file():
            raise ValueError("Informe um arquivo de vídeo local.")
        info = probe_video(source)
        if args.inicio is not None:
            if args.inicio >= info.duration:
                raise ValueError("--inicio deve ser menor que a duração do vídeo.")
            clips = [Clip(args.inicio, min(args.duracao, info.duration - args.inicio))]
        else:
            if not info.has_audio:
                raise ValueError("O vídeo está sem faixa de áudio. Use --inicio para escolher um corte.")
            clips = detect_clips(audio_levels(source), info.duration, args.duracao, args.max_cortes)

        if not clips:
            print("Nenhum pico de áudio foi detectado. Use --inicio para escolher um corte.")
            return 0
        if args.listar:
            for clip in clips:
                print(f"{clip.start:.3f} s a {clip.end:.3f} s")
            return 0
        if args.modelo is not None and not info.has_audio:
            raise ValueError("A geração de legendas precisa de uma faixa de áudio.")
        model_dir = args.modelo.resolve(strict=True) if args.modelo is not None else None
        batch = export_batch(source, clips, args.saida.resolve(), model_dir, args.idioma)
    except (OSError, ValueError, MediaError, CaptionError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    print(f"{len(clips)} corte(s) exportado(s) em {batch}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
