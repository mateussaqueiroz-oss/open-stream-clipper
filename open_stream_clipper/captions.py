"""Transcrição com um modelo Whisper já disponível no computador."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from faster_whisper import WhisperModel


class CaptionError(Exception):
    """Falha ao carregar o modelo ou gerar as legendas."""


def load_model(model_dir: Path) -> WhisperModel:
    if not model_dir.is_dir():
        raise CaptionError(f"A pasta do modelo local não existe: {model_dir}")

    required = ("model.bin", "config.json", "tokenizer.json")
    missing = [name for name in required if not (model_dir / name).is_file()]
    if not any((model_dir / name).is_file() for name in ("vocabulary.json", "vocabulary.txt")):
        missing.append("vocabulary.json ou vocabulary.txt")
    if missing:
        raise CaptionError(f"Modelo local incompleto em {model_dir}. Faltam: {', '.join(missing)}.")

    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise CaptionError(
            "Não foi possível importar faster-whisper. Confira a instalação opcional para legendas."
        ) from exc

    try:
        return WhisperModel(
            str(model_dir.resolve()), device="cpu", compute_type="int8", local_files_only=True
        )
    except Exception as exc:
        raise CaptionError(f"Não foi possível carregar o modelo local em {model_dir}: {exc}") from exc


def _srt_timestamp(milliseconds: int) -> str:
    seconds, milliseconds = divmod(milliseconds, 1_000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def write_captions(model: WhisperModel, video: Path, srt: Path, *, language: str | None) -> int:
    if language is not None and language not in model.supported_languages:
        raise CaptionError(f"O modelo local não oferece suporte ao idioma {language!r}.")

    cues: list[str] = []
    try:
        with video.open("rb") as audio:
            segments, info = model.transcribe(audio, language=language, vad_filter=True)
            duration_ms = round(info.duration * 1_000)
            for segment in segments:
                text = " ".join(segment.text.split())
                if not text or not all(map(math.isfinite, (segment.start, segment.end))):
                    continue

                start = max(0, round(segment.start * 1_000))
                end = min(duration_ms, round(segment.end * 1_000))
                if end <= start:
                    continue

                cues.append(
                    f"{len(cues) + 1}\n{_srt_timestamp(start)} --> {_srt_timestamp(end)}\n{text}\n\n"
                )
    except Exception as exc:
        raise CaptionError(f"Não foi possível transcrever {video.name}: {exc}") from exc

    try:
        srt.write_text("".join(cues), encoding="utf-8", newline="\n")
    except OSError as exc:
        raise CaptionError(f"Não foi possível gravar {srt.name}: {exc}") from exc
    return len(cues)
