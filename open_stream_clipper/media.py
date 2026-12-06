"""Leitura de mídia local e exportação com FFmpeg."""

import json
import math
import subprocess
import sys
import tempfile
from array import array
from dataclasses import dataclass
from pathlib import Path


class MediaError(RuntimeError):
    """Falha ao ler ou exportar mídia."""


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    has_audio: bool


_LOCAL_INPUT = ["-protocol_whitelist", "file,pipe"]
_FFMPEG = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror"]
_SAMPLE_RATE = 8_000
_PCM_BYTES_PER_SAMPLE = 2

# Usa a proporção de exibição da fonte, inclusive em vídeos anamórficos.
_VERTICAL_FILTER = (
    "scale=w='max(2,min(1080,trunc(1920*dar/2)*2))':"
    "h='max(2,min(1920,trunc(1080/dar/2)*2))',"
    "setsar=1,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black"
)


def _tool_error(command: list[str], error: OSError) -> MediaError:
    if isinstance(error, FileNotFoundError):
        return MediaError(f"Instale o FFmpeg e adicione {command[0]} ao PATH.")
    return MediaError(f"Não foi possível executar {command[0]}. {error}")


def _diagnostic(message: str, stderr: bytes) -> MediaError:
    detail = stderr[-4096:].decode("utf-8", errors="replace").strip()
    return MediaError(f"{message}\n{detail}" if detail else message)


def _run(command: list[str], failure: str) -> bytes:
    try:
        result = subprocess.run(command, capture_output=True, check=True, stdin=subprocess.DEVNULL)
    except OSError as error:
        raise _tool_error(command, error) from error
    except subprocess.CalledProcessError as error:
        raise _diagnostic(failure, error.stderr) from error
    return result.stdout


def _duration(value: object) -> float:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return 0.0
    return seconds if math.isfinite(seconds) and seconds > 0 else 0.0


def probe_video(source: Path) -> MediaInfo:
    """Lê a duração do primeiro vídeo e identifica a presença de áudio."""
    output = _run(
        [
            "ffprobe", "-v", "error", *_LOCAL_INPUT,
            "-show_entries", "stream=codec_type,duration:stream_disposition=attached_pic:format=duration",
            "-of", "json", str(source),
        ],
        "Não foi possível ler o arquivo de vídeo.",
    )
    try:
        metadata = json.loads(output)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise MediaError("O ffprobe retornou metadados inválidos.") from error

    streams = metadata.get("streams", [])
    video = next(
        (stream for stream in streams
         if stream.get("codec_type") == "video" and not stream.get("disposition", {}).get("attached_pic")),
        None,
    )
    if video is None:
        raise MediaError("O arquivo não contém uma faixa de vídeo.")

    duration = _duration(video.get("duration")) or _duration(metadata.get("format", {}).get("duration"))
    if not duration:
        raise MediaError("Não foi possível determinar a duração do vídeo.")
    return MediaInfo(duration, any(stream.get("codec_type") == "audio" for stream in streams))


def audio_levels(source: Path) -> list[tuple[float, float]]:
    """Calcula o RMS de cada segundo sem carregar todo o áudio na memória."""
    command = [
        *_FFMPEG, *_LOCAL_INPUT, "-i", str(source), "-map", "0:a:0",
        "-af", f"aresample={_SAMPLE_RATE}:async=1:first_pts=0", "-ac", "1",
        "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1",
    ]
    levels = []
    samples_read = 0
    with tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
        except OSError as error:
            raise _tool_error(command, error) from error
        with process:
            assert process.stdout is not None
            while block := process.stdout.read(_SAMPLE_RATE * _PCM_BYTES_PER_SAMPLE):
                samples = array("h", block)
                if sys.byteorder != "little":
                    samples.byteswap()
                center = (samples_read + len(samples) / 2) / _SAMPLE_RATE
                rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples)) / 32768
                levels.append((center, rms))
                samples_read += len(samples)
            if process.wait():
                errors.seek(max(0, errors.tell() - 4096))
                raise _diagnostic("Não foi possível analisar a faixa de áudio.", errors.read())
    return levels


def export_clip(source: Path, output: Path, *, start: float, duration: float) -> None:
    """Grava um corte vertical preservando o enquadramento original."""
    _run(
        [
            *_FFMPEG, "-n", "-abort_on", "empty_output", *_LOCAL_INPUT,
            "-ss", f"{start:.6f}", "-i", str(source), "-t", f"{duration:.6f}",
            "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
            "-vf", _VERTICAL_FILTER, "-c:v", "libx264", "-preset", "fast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", "-f", "mp4", str(output),
        ],
        "O FFmpeg falhou ao exportar o corte vertical.",
    )
