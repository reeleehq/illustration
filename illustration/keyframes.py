"""A few frames of a video hit, without downloading the video (#85, part of #37).

The keyframe stage of :mod:`illustration.cascade` needs pictures of what a clip shows. A search result
already says where some are, so :func:`keyframes_of` takes the cheapest source that has any:

1. :func:`preview_images`: the preview pictures the provider returned (Pexels): a few small images;
2. :func:`storyboard_frames`: YouTube's seek-bar thumbnails (:mod:`illustration.frames`, the
   ``[frames]`` extra);
3. :func:`rendition_frames`: ``ffmpeg`` seeks into the **smallest rendition** big enough to read. Over
   HTTP a seek asks for the bytes around one moment, so an hour-long reel costs a few of its seconds.
   A hit that is only a page (NASA, the Internet Archive) is completed first, with
   :func:`illustration.resolve`: one or two more requests.

The frames sit in the middle of equal parts of the clip (:func:`frame_times`), never on its first
picture, which is often black. A clip that carries a :attr:`~illustration.schema.VideoResult.moment` is
sampled inside that span (so not from its previews, which do not say when they are). :func:`frame_scorer` scores them against the query with the package's SigLIP
embedder. Both are the defaults of :func:`illustration.cascade.keyframe_stage`, so the cheap part of the
cascade runs end to end on a search's results:

    >>> from illustration import search  # doctest: +SKIP
    >>> from illustration.cascade import keyframe_stage, metadata_stage, poster_stage, run_cascade
    >>> clips = search("storm at sea", media="video", n=50)  # doctest: +SKIP
    >>> stages = [metadata_stage(), poster_stage(), keyframe_stage()]
    >>> run_cascade("storm at sea", clips, stages).ranked[0].item.url  # doctest: +SKIP

**Time.** A read of the video is given up after :data:`READ_TIMEOUT` seconds, and a source starts no new
one once it has spent as long on the clip. So a clip whose host hangs costs one read, and the slowest that
still answers two (its previews likewise, when it has some, and a page-only hit its requests besides). The
stage looks at :data:`WORKERS` clips at once: its default 60 on a dead host take about two minutes.

**Seams.** ``sources=`` is the list tried in order, each ``(result, n) -> [Keyframe]``: add one, drop one,
or bind another ``grab`` or ``sampler`` with ``functools.partial``. The frames are looked at and thrown
away, never stored, so nothing here depends on a clip's ``cacheable``.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from illustration.config import user_agent
from illustration.schema import Rendition, VideoResult

__all__ = [
    "DFLT_FRAMES",
    "DFLT_SOURCES",
    "Keyframe",
    "KeyframeDependencyError",
    "ffmpeg_frame",
    "frame_scorer",
    "frame_times",
    "keyframes_of",
    "preview_images",
    "rendition_frames",
    "smallest_rendition",
    "storyboard_frames",
]

#: Frames looked at per clip. Each is one more image to fetch and embed; too few miss a scene.
DFLT_FRAMES: int = 4
#: A rendition whose short side is under this (pixels) is passed over while a bigger one exists: the
#: embedder reads 224 px, so a smaller picture is blown up and scores worse.
MIN_SIDE: int = 224
#: Above this short side, an encoding of unstated size is tried first: providers list the best one first,
#: so what follows a full-size original is smaller.
LARGE_SIDE: int = 720
#: Seconds one read of a video may take, and after which a source starts no other on the same clip.
READ_TIMEOUT: float = 15.0
#: Clips :func:`illustration.cascade.keyframe_stage` looks at at the same time.
WORKERS: int = 8
#: Frames are scaled down to this width as they are read (never up).
FRAME_WIDTH: int = 448
#: ffmpeg may open these and nothing else: a URL (or a playlist behind it) cannot name a local file.
_PROTOCOLS = "http,https,tls,tcp,httpproxy"


class KeyframeDependencyError(ImportError):
    """``ffmpeg`` is not installed. An ``ImportError``, so the cascade reports it instead of dropping every clip."""


@dataclass(frozen=True)
class Keyframe:
    """One picture of a clip; ``t`` is its time in seconds, when the source says."""

    image: Any  # a PIL image
    t: float | None = None


def frame_times(duration: float, n: int, *, start: float = 0.0) -> list[float]:
    """The middles of ``n`` equal parts of ``duration`` seconds, counted from ``start``.

    >>> frame_times(8.0, 4), frame_times(2.0, 1, start=10.0)
    ([1.0, 3.0, 5.0, 7.0], [11.0])
    """
    return [round(start + duration * (i + 0.5) / n, 3) for i in range(n)]


def _spread(items: Sequence[Any], n: int) -> list[Any]:
    """``n`` of ``items`` evenly spread, in order (all of them when there are no more).

    >>> _spread("abcdefgh", 4), _spread("ab", 4)
    (['b', 'd', 'f', 'h'], ['a', 'b'])
    """
    if len(items) <= n:
        return list(items)
    return [items[int(t)] for t in frame_times(len(items), n)]


def _in_time(items: Iterable[Any], budget: float = READ_TIMEOUT) -> Iterator[Any]:
    """``items``, until ``budget`` seconds have passed since the first was asked for."""
    until = time.monotonic() + budget
    for item in items:
        yield item
        if time.monotonic() >= until:
            return


def preview_images(
    result: VideoResult, n: int, *, fetch: Callable[[str], Any] | None = None
) -> list[Keyframe]:
    """The preview pictures the provider returned with the result (``preview_frames``), ``n`` at most.

    None for a clip with a ``moment``: a preview does not say when it is.
    """
    if result.moment is not None:
        return []
    if fetch is None:
        from illustration._imageio import fetch_image as fetch
    images = (fetch(url) for url in _in_time(_spread(result.preview_frames, n)))
    return [Keyframe(image) for image in images if image is not None]


def storyboard_frames(
    result: VideoResult, n: int, *, sampler: Callable[[str], Any] | None = None
) -> list[Keyframe]:
    """``n`` frames of a YouTube video's storyboard; none for a video that is not on YouTube."""
    from illustration.frames import storyboard_sampler, youtube_video_id

    pages = (result.url, result.source_page_url)
    url = next((u for u in pages if u and youtube_video_id(u)), None)
    if url is None:
        return []
    board = list((sampler or storyboard_sampler)(url).frames())
    if result.moment is not None and board:
        start, end = result.moment.start, result.moment.end
        nearest = min(board, key=lambda f: abs(f[0] - (start + end) / 2))
        board = [f for f in board if start <= f[0] <= end] or [nearest]
    return [Keyframe(image, float(t)) for t, image in _spread(board, n)]


def _is_web(url: str | None) -> bool:
    try:
        return urlsplit(url or "").scheme.lower() in ("http", "https")
    except ValueError:  # a malformed address, as a provider may list one
        return False


def smallest_rendition(result: VideoResult, *, min_side: int = MIN_SIDE) -> str | None:
    """The URL of the smallest encoding whose short side is at least ``min_side``; ``None`` when there is no file.

    When all are smaller, the biggest. Encodings that do not say their size are taken to be listed best
    first, as providers do: the last of them is chosen over one known to be larger than
    :data:`LARGE_SIDE`. ``result.url`` is used when there is no other, unless it is only the clip's page.

    >>> heights = [1080, 120, 360]
    >>> clip = VideoResult(id="1", provider="p", url="https://e.org/full.webm",
    ...     renditions=[Rendition(url=f"https://e.org/{h}.webm", height=h) for h in heights])
    >>> smallest_rendition(clip), smallest_rendition(clip, min_side=2000)
    ('https://e.org/360.webm', 'https://e.org/1080.webm')
    """

    def rank(listed: tuple[int, Rendition]) -> tuple:
        place, r = listed
        sides = [side for side in (r.width, r.height) if side]
        if not r.height:
            return (1, -place)
        side = min(sides)
        if side < min_side:
            return (3, -side)
        return (0 if side <= LARGE_SIDE else 2, side)

    playable = [
        r
        for r in result.renditions
        if _is_web(r.url) and (r.mime_type or "video/").startswith("video/")
    ]
    if playable:
        return min(enumerate(playable), key=rank)[1].url
    if _is_web(result.url) and result.url != result.source_page_url:
        return result.url
    return None


def _http_args(url: str, timeout: float) -> list[str]:
    """How ffmpeg and ffprobe open ``url``: the web only, under the package's User-Agent."""
    if not _is_web(url):
        raise ValueError(f"only http(s) videos are read, got {url!r}")
    return [
        *("-protocol_whitelist", _PROTOCOLS, "-user_agent", user_agent()),
        *("-rw_timeout", str(int(timeout * 1e6)), "-i", url),
    ]


def _run(tool: str, *args: str, timeout: float) -> bytes:
    if shutil.which(tool) is None:
        raise KeyframeDependencyError(
            f"reading frames of a video needs {tool} on the PATH (https://ffmpeg.org/download.html); "
            "or pass sources= without rendition_frames"
        )
    done = subprocess.run(
        [tool, "-v", "error", *args],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=timeout,
    )
    return done.stdout


def ffmpeg_frame(url: str, t: float, *, timeout: float = READ_TIMEOUT) -> Any:
    """The picture ``t`` seconds into the video at ``url``, or ``None`` when it ends before that."""
    from PIL import Image

    png = _run(
        "ffmpeg",
        *("-threads", "1", "-ss", str(t), *_http_args(url, timeout)),
        *("-an", "-sn", "-frames:v", "1", "-vf", f"scale='min({FRAME_WIDTH},iw)':-2"),
        *("-f", "image2pipe", "-c:v", "png", "-"),
        timeout=timeout,
    )
    return Image.open(io.BytesIO(png)).convert("RGB") if png else None


def _probed_duration(url: str, *, timeout: float = READ_TIMEOUT) -> float | None:
    out = _run(
        "ffprobe",
        *_http_args(url, timeout),
        *("-show_entries", "format=duration", "-of", "csv=p=0"),
        timeout=timeout,
    )
    try:
        return float(out)
    except ValueError:  # "N/A": a stream that does not say
        return None


def _completed(result: VideoResult) -> VideoResult:
    """``result`` with its files, from its own provider when that is one of the package's."""
    from illustration import resolve, sources

    return resolve(result) if result.provider in sources else result


def rendition_frames(
    result: VideoResult,
    n: int,
    *,
    grab: Callable[[str, float], Any] = ffmpeg_frame,
    probe: Callable[[str], float | None] = _probed_duration,
    complete: Callable[[VideoResult], VideoResult] = _completed,
) -> list[Keyframe]:
    """``n`` frames read out of the smallest rendition, one seek each.

    ``grab(url, t)`` returns the picture at ``t`` or ``None``. A result with no file is given to
    ``complete`` first, which looks its files up. A clip whose result has no ``duration_s``
    is probed for it; one that does not say gives its first picture. A read that fails ends the clip,
    with the frames it already gave.
    """
    if smallest_rendition(result) is None:
        result = complete(result)
    url = smallest_rendition(result)
    if url is None:
        return []
    if result.moment is not None:
        start, duration = result.moment.start, result.moment.end - result.moment.start
    else:
        start, duration = 0.0, result.duration_s or probe(url)
    times = frame_times(duration, n, start=start) if duration else [start]
    frames: list[Keyframe] = []
    for t in _in_time(times):
        try:
            image = grab(url, t)
        except (OSError, subprocess.SubprocessError):
            if not frames:
                raise
            break
        if image is not None:
            frames.append(Keyframe(image, t))
    return frames


FrameSource = Callable[[VideoResult, int], Sequence[Keyframe]]

#: Where frames come from, cheapest first.
DFLT_SOURCES: tuple[FrameSource, ...] = (
    preview_images,
    storyboard_frames,
    rendition_frames,
)


def keyframes_of(
    result: VideoResult,
    *,
    n: int = DFLT_FRAMES,
    sources: Sequence[FrameSource] = DFLT_SOURCES,
) -> list[Keyframe]:
    """At most ``n`` frames of ``result``, from the first of ``sources`` that has any.

    A source that cannot be read gives way to the next one, and when none has a frame the failure is
    raised: a missing dependency before an outage, since it is the one to act on.
    """
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"n must be a whole number, 1 or more, got {n!r}")
    failure: Exception | None = None
    missing: ImportError | None = None
    for source in sources:
        try:
            frames = list(source(result, n))
        except (TypeError, AttributeError, NameError):
            raise
        except ImportError as error:
            missing = error
            continue
        except Exception as error:  # an outage of one source is not the clip's
            failure = error
            continue
        if frames:
            return frames
    if missing or failure:
        raise missing or failure
    return []


def frame_scorer(
    embedder: Any = None,
) -> Callable[[str, Sequence[Keyframe]], list[float]]:
    """``(query, keyframes) -> scores``: the cosine of the query and each picture.

    ``embedder`` is what :mod:`illustration.frames` takes: ``embed_text(text)`` and
    ``embed_pil_images(images)``, unit vectors both. Default: the package's SigLIP (the ``[rerank]``
    extra), built on first use.
    """

    def score(query: str, frames: Sequence[Keyframe]) -> list[float]:
        model = embedder
        if model is None:
            from illustration.reranking import default_scorer

            model = default_scorer()
        asked = [float(x) for x in model.embed_text(query)]
        seen = model.embed_pil_images([f.image for f in frames])
        return [sum(a * float(b) for a, b in zip(asked, v)) for v in seen]

    return score
