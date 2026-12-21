"""Cut a video into shots: the first step of moment retrieval (#84, part of #37).

Long footage is not one picture. To say *where* in a reel something is, the
reel is first cut into shots (spans between hard cuts), each shot is scored, and
the best span is chosen. This module is the first step: shots in, as
:class:`~illustration.schema.TimeSpan`\\ s that cover the clip with no gap.

Two ways in, one result.

- **Frames in** (:func:`frame_shots`): a pure detector over ``(t, image)`` pairs,
  with no dependency beyond numpy and Pillow. It works on frames the package
  already samples (:mod:`illustration.frames`: storyboards, or frames cut from a
  file), so it needs no video file and is testable offline. It compares colour
  histograms of consecutive frames, and calls a cut where the distance is both
  large (``threshold``) and large against its recent neighbours (``ratio``, so a
  camera whip or a flicker that raises every distance is not a cut).
  The resolution is the sampling interval: a cut is placed at the first frame of
  the new shot, so sample about as often as the shortest shot you care about.
- **A file in** (:func:`scenedetect_shots`): PySceneDetect's ``ContentDetector``
  on the file, exact to the frame (the ``[shots]`` extra, imported lazily).

:func:`detect_shots` picks by the kind of ``source`` (a path: the file route;
anything else: frames), and takes ``detector=`` to swap in another (TransNetV2,
a hosted service): a callable ``source -> list[TimeSpan]``.

>>> import numpy as np
>>> dark, light = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 200, np.uint8)
>>> frames = [(0.0, dark), (1.0, dark), (2.0, light), (3.0, light)]
>>> [(s.start, s.end) for s in detect_shots(frames, duration=4.0, min_len_s=0.5)]
[(0.0, 2.0), (2.0, 4.0)]
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from illustration.schema import TimeSpan

__all__ = [
    "DFLT_MIN_SHOT_S",
    "DFLT_RATIO",
    "DFLT_THRESHOLD",
    "DFLT_WINDOW",
    "ShotDependencyError",
    "detect_shots",
    "frame_shots",
    "histogram_distance",
    "scenedetect_shots",
    "spans_from_cuts",
]

#: A cut needs a histogram distance (0 = same, 1 = disjoint) of at least this.
DFLT_THRESHOLD: float = 0.35
#: ... and at least this many times the mean distance of the ``window`` frames before it.
DFLT_RATIO: float = 3.0
DFLT_WINDOW: int = 5
#: Cuts closer than this (seconds) are one cut: the stronger one stays.
DFLT_MIN_SHOT_S: float = 0.5
#: Histogram bins per colour channel.
DFLT_BINS: int = 16
#: PySceneDetect's ``ContentDetector`` threshold (its own default).
DFLT_SCENEDETECT_THRESHOLD: float = 27.0

Frame = tuple[float, Any]  # (seconds, a PIL image or an array)


class ShotDependencyError(ImportError):
    """The optional extra the chosen detector needs is not installed."""


def _as_array(image: Any):
    import numpy as np

    if hasattr(image, "convert"):  # a PIL image
        image = image.convert("RGB")
    array = np.asarray(image)
    if array.ndim == 2:  # grey: one channel
        array = array[..., None]
    return array


def _histogram(image: Any, bins: int):
    import numpy as np

    array = _as_array(image)
    parts = []
    for channel in range(array.shape[-1]):
        counts, _ = np.histogram(array[..., channel], bins=bins, range=(0, 256))
        parts.append(counts / max(1, counts.sum()))
    return np.concatenate(parts) / len(parts)


def histogram_distance(a: Any, b: Any, *, bins: int = DFLT_BINS) -> float:
    """How different two frames' colour histograms are: 0 identical, 1 disjoint.

    Half the L1 distance between the per-channel normalised histograms, so the
    scale does not depend on the frame size or the number of channels.

    >>> import numpy as np
    >>> black, white = np.zeros((4, 4, 3), np.uint8), np.full((4, 4, 3), 255, np.uint8)
    >>> histogram_distance(black, black), histogram_distance(black, white)
    (0.0, 1.0)
    """
    return _distance(_histogram(a, bins), _histogram(b, bins))


def _distance(x: Any, y: Any) -> float:
    """Half the L1 distance of two histograms made by :func:`_histogram` (each sums to 1): in [0, 1]."""
    return float(0.5 * abs(x - y).sum())


def spans_from_cuts(
    cuts: Sequence[float], *, start: float = 0.0, end: float
) -> list[TimeSpan]:
    """Gap-free spans from ``start`` to ``end`` split at ``cuts`` (cuts outside, or at the ends, are dropped).

    >>> [(s.start, s.end) for s in spans_from_cuts([2.0, 5.0], end=8.0)]
    [(0.0, 2.0), (2.0, 5.0), (5.0, 8.0)]
    >>> [(s.start, s.end) for s in spans_from_cuts([0.0, 9.0], end=8.0)]
    [(0.0, 8.0)]
    """
    inner = sorted({float(c) for c in cuts if start < c < end})
    edges = [float(start), *inner, float(end)]
    return [TimeSpan(start=a, end=b) for a, b in zip(edges, edges[1:])]


def _keep_stronger(cuts: list[tuple[float, float]], *, min_len_s: float) -> list[float]:
    """Cuts ``(t, score)`` in time order; of two closer than ``min_len_s`` only the stronger survives."""
    kept: list[tuple[float, float]] = []
    for t, score in cuts:
        if kept and t - kept[-1][0] < min_len_s:
            if score > kept[-1][1]:
                kept[-1] = (t, score)
            continue
        kept.append((t, score))
    return [t for t, _ in kept]


def frame_shots(
    frames: Iterable[Frame],
    *,
    duration: float | None = None,
    threshold: float = DFLT_THRESHOLD,
    ratio: float = DFLT_RATIO,
    window: int = DFLT_WINDOW,
    min_len_s: float = DFLT_MIN_SHOT_S,
    bins: int = DFLT_BINS,
) -> list[TimeSpan]:
    """Shots of a clip from frames sampled over it, by histogram distance.

    ``frames``: ``(t, image)`` pairs in time order. ``duration``: the clip's
    length, the end of the last shot (default: the last frame's time). A cut is
    placed at the first frame of the new shot. See the module docstring for
    ``threshold`` and ``ratio``; ``min_len_s`` merges cuts closer than it.

    A single frame, or none, is one shot (or no shot).

    >>> import numpy as np
    >>> a, b = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 255, np.uint8)
    >>> [(s.start, s.end) for s in frame_shots([(0, a), (1, a), (2, b), (3, b)], duration=4)]
    [(0.0, 2.0), (2.0, 4.0)]
    >>> frame_shots([])
    []
    """
    sampled = list(frames)
    if not sampled:
        return []
    histograms = [_histogram(image, bins) for _, image in sampled]
    distances = [_distance(histograms[i], histograms[i - 1]) for i in range(1, len(sampled))]
    cuts: list[tuple[float, float]] = []
    for i, d in enumerate(distances):
        recent = distances[max(0, i - window) : i]
        local = sum(recent) / len(recent) if recent else 0.0
        if d >= threshold and (not recent or d >= ratio * local):
            cuts.append((float(sampled[i + 1][0]), d))
    start = float(sampled[0][0])
    end = float(duration) if duration is not None else float(sampled[-1][0])
    if end <= start:
        end = start + 1e-6 if len(sampled) == 1 else end
    return spans_from_cuts(_keep_stronger(cuts, min_len_s=min_len_s), start=start, end=end)


def scenedetect_shots(
    path: "str | os.PathLike[str]",
    *,
    threshold: float = DFLT_SCENEDETECT_THRESHOLD,
    min_len_s: float = DFLT_MIN_SHOT_S,
) -> list[TimeSpan]:
    """Shots of a video file by PySceneDetect's ``ContentDetector`` (the ``[shots]`` extra).

    Exact to the frame. A clip with no cut is one shot.
    """
    try:
        from scenedetect import ContentDetector, detect, open_video
    except ImportError as exc:  # pragma: no cover - exercised through a fake module
        raise ShotDependencyError(
            "shot detection from a file needs PySceneDetect: pip install 'illustration[shots]'"
        ) from exc
    scenes = detect(
        str(path), ContentDetector(threshold=threshold, min_scene_len=f"{min_len_s}s")
    )
    if scenes:
        return [
            TimeSpan(start=a.get_seconds(), end=b.get_seconds()) for a, b in scenes
        ]
    return [TimeSpan(start=0.0, end=open_video(str(path)).duration.get_seconds())]


def _checked(spans: Sequence[TimeSpan]) -> list[TimeSpan]:
    """A detector's answer, refused unless its spans are ordered and touch."""
    out = list(spans)
    for a, b in zip(out, out[1:]):
        if abs(b.start - a.end) > 1e-6:
            raise ValueError(
                f"shots must follow each other with no gap or overlap; "
                f"[{a.start}, {a.end}] is followed by [{b.start}, {b.end}]"
            )
    return out


def detect_shots(
    source: Any,
    *,
    detector: Callable[..., Sequence[TimeSpan]] | None = None,
    **options: Any,
) -> list[TimeSpan]:
    """The shots of ``source``, as ordered spans that touch.

    ``source``: a file path (PySceneDetect) or ``(t, image)`` frames (the pure
    detector); ``options`` go to that detector. ``detector=``: any callable
    ``(source, **options) -> spans`` replaces both (TransNetV2, a hosted service);
    its answer is checked for gaps.
    """
    if detector is not None:
        return _checked(detector(source, **options))
    if isinstance(source, (str, os.PathLike)):
        return _checked(scenedetect_shots(source, **options))
    return _checked(frame_shots(source, **options))
