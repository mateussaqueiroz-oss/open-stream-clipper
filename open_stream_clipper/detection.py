"""Seleção de janelas de corte por energia do áudio."""

from dataclasses import dataclass
from statistics import median


@dataclass(frozen=True)
class Clip:
    start: float
    duration: float

    @property
    def end(self) -> float:
        return self.start + self.duration


def detect_clips(
    levels: list[tuple[float, float]],
    video_duration: float,
    clip_duration: float,
    limit: int,
) -> list[Clip]:
    in_video = [(time, level) for time, level in levels if 0 <= time < video_duration]
    if not in_video:
        return []

    threshold = max(0.015, median(level for _, level in in_video) * 1.25)
    peaks = sorted(in_video, key=lambda entry: (-entry[1], entry[0]))
    duration = min(clip_duration, video_duration)
    clips: list[Clip] = []
    for time, level in peaks:
        if level <= threshold:
            break
        start = min(max(time - duration / 3, 0), video_duration - duration)
        candidate = Clip(start, duration)
        if any(candidate.start < clip.end and clip.start < candidate.end for clip in clips):
            continue
        clips.append(candidate)
        if len(clips) == limit:
            break
    return sorted(clips, key=lambda clip: clip.start)
