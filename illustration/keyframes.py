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

**Time.** A read of the video is given up after :data:`READ_TIMEOUT` seconds, and a preview when nothing
has come for as long; neither source starts another once it has spent that on the clip. So a clip whose host
never answers costs that long once, twice when it has previews. Looking up a page-only hit comes on top, and
a storyboard takes the time ``yb`` takes. Video files are read :data:`HOST_CLIPS` clips per host at a time,
and a read the host refuses is asked again after :data:`BACKOFF_S`, at most :data:`MAX_WAIT_S` of waiting
per clip. So 60 clips of one host that never answers take about eight minutes, and clips waiting for that
host hold up the :data:`WORKERS` that would read others.

**Seams.** ``sources=`` is the list tried in order, each ``(result, n) -> [Keyframe]``: add one, drop one,
or bind another ``grab`` or ``sampler`` with ``functools.partial``. The frames are looked at and thrown
away, never stored, so nothing here depends on a clip's ``cacheable``.
"""

from __future__ import annotations

import functools
import io
import os
import shutil
import subprocess
import threading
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
#: A file of unstated picture size and fewer bytes than this is passed over too: a stub, not a film.
MIN_BYTES: int = 100_000
#: Seconds one read of a video may take, and after which a source starts no other on the same clip.
READ_TIMEOUT: float = 15.0
#: Clips :func:`illustration.cascade.keyframe_stage` looks at at the same time.
WORKERS: int = 8
#: Films read from one host at a time: Commons answers 429 to a burst, and each frame is several requests.
HOST_CLIPS: int = 2
#: Seconds to wait before asking a host again after it refused a read, once per entry.
BACKOFF_S: tuple[float, ...] = (2.0, 5.0)
#: Most seconds one clip spends on such waits, all its reads together.
MAX_WAIT_S: float = 14.0
#: A span of at most this many seconds, of an encoding stated to be at most :data:`ONE_RUN_MAX_SIDE`
#: tall or wide on its short side (and, when its size is stated, :data:`ONE_RUN_MAX_BYTES`), is read
#: through in one run for at most :data:`ONE_RUN_MAX_FRAMES` pictures; anything else is sought into
#: frame by frame. So is one the run fails on.
ONE_RUN_MAX_S: float = 120.0
ONE_RUN_MAX_SIDE: int = 480
ONE_RUN_MAX_BYTES: int = 15_000_000
ONE_RUN_MAX_FRAMES: int = 90  # ffmpeg's expressions nest about 100 deep
#: Pictures a second the one run is asked to see, so that a slow or uneven film shows at each time
#: what a seek would. Times closer than two of these are sought instead: the run would drift late.
_ONE_RUN_FPS: int = 10
#: How a PNG starts and ends.
_PNG_HEAD, _PNG_TAIL = b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82"
#: Frames are scaled down to this width as they are read (never up).
FRAME_WIDTH: int = 448
#: ffmpeg may open these and nothing else: a URL (or a playlist behind it) cannot name a local file.
_PROTOCOLS = "http,https,tls,tcp,httpproxy"
#: How the address of what comes beside a video ends: words, pictures, sound. A list of our own, as
#: `mimetypes` answers by the machine it runs on.
_OTHER_ENDINGS = (
    *(".srt", ".vtt", ".ass", ".ttml", ".txt", ".json", ".xml", ".pdf"),
    *(".jpg", ".jpeg", ".png", ".gif", ".webp"),
    *(".mp3", ".m4a", ".wav", ".flac", ".oga", ".opus"),
)
#: How the address of a video file ends.
_FILE_ENDINGS = (
    ".mp4",
    ".m4v",
    ".mov",
    ".webm",
    ".ogv",
    ".ogg",
    ".mkv",
    ".avi",
    ".mpg",
    ".mpeg",
)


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


def _in_time(items: Iterable[Any], *, until: float) -> Iterator[Any]:
    """``items``, until the clock (``time.monotonic``) reads ``until``: the first is always given."""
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
        from illustration._imageio import fetch_image

        fetch = functools.partial(fetch_image, timeout=READ_TIMEOUT)
    until = time.monotonic() + READ_TIMEOUT
    urls = _in_time(_spread(result.preview_frames, n), until=until)
    images = (fetch(url) for url in urls)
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


def _may_be_video(rendition: Rendition) -> bool:
    """False when its stated type, or failing that its address, is another kind of file's."""
    if rendition.mime_type:
        return rendition.mime_type.startswith("video/")
    return not urlsplit(rendition.url).path.lower().endswith(_OTHER_ENDINGS)


def smallest_rendition(result: VideoResult, *, min_side: int = MIN_SIDE) -> str | None:
    """The URL of the smallest encoding whose short side is at least ``min_side``; ``None`` when there is no file.

    When all are smaller, the biggest. Among encodings that do not say it, the one of fewest bytes, else
    the last listed, since most providers list the best first; either is chosen over one known to be
    larger than :data:`LARGE_SIDE`. ``result.url`` is used when there is no other, unless it is only the clip's page.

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
            size = r.size_bytes or float("inf")
            return (1 if size >= MIN_BYTES else 4, size, -place)
        side = min(sides)
        if side < min_side:
            return (3, -side)
        return (0 if side <= LARGE_SIDE else 2, side)

    playable = [r for r in result.renditions if _is_web(r.url) and _may_be_video(r)]
    if playable:
        return min(enumerate(playable), key=rank)[1].url
    if _is_web(result.url) and result.url != result.source_page_url:
        return result.url
    return None


def _other_addresses(result: VideoResult, first: str) -> list[str]:
    """What else may play when ``first`` does not: the other encodings, smaller first."""
    rest = [r for r in result.renditions if r.url != first]
    others = []
    while rest:
        url = smallest_rendition(result.model_copy(update={"renditions": rest}))
        if url is None or url == first or url in others:
            break
        others.append(url)
        rest = [r for r in rest if r.url != url]
    return others


def _http_args(url: str, timeout: float) -> list[str]:
    """How ffmpeg and ffprobe open ``url``: the web only, under the package's User-Agent."""
    if not _is_web(url):
        raise ValueError(f"only http(s) videos are read, got {url!r}")
    return [
        *("-protocol_whitelist", _PROTOCOLS, "-user_agent", user_agent()),
        *("-rw_timeout", str(int(timeout * 1e6)), "-i", url),
    ]


class ReadError(subprocess.CalledProcessError):
    """``ffmpeg`` or ``ffprobe`` failed; the message ends with the tool's own last words."""

    #: What ffmpeg says of a 429: recent versions name only the class, "4XX".
    _REFUSALS = ("429 Too Many", "4XX Client Error")

    @property
    def host_refuses(self) -> bool:
        """Whether the host turned the reader away, not this file alone."""
        said = (self.stderr or b"").decode(errors="replace")
        for part in self.cmd:  # ffmpeg repeats the address, which may hold anything
            if "://" in str(part):
                said = said.replace(str(part), "")
        return any(words in said for words in self._REFUSALS)

    def __str__(self) -> str:
        said = (self.stderr or b"").decode(errors="replace").strip().splitlines()
        return "\n".join([super().__str__(), *said[-1:]])


def _run(tool: str, *args: str, timeout: float) -> bytes:
    if shutil.which(tool) is None:
        raise KeyframeDependencyError(
            f"reading frames of a video needs {tool} on the PATH (https://ffmpeg.org/download.html); "
            "or pass sources= without rendition_frames"
        )
    try:
        done = subprocess.run(
            [tool, "-v", "error", *args],
            check=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
        )
    except subprocess.CalledProcessError as e:
        raise ReadError(e.returncode, e.cmd, e.output, e.stderr) from None
    return done.stdout


_host_gates: dict[str, threading.BoundedSemaphore] = {}
_host_gates_lock = threading.Lock()


def _forget_gates() -> None:
    """In a forked child: the turns taken in the parent are nobody's here."""
    global _host_gates_lock
    _host_gates_lock = threading.Lock()
    _host_gates.clear()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_forget_gates)


def _host_gate(url: str) -> threading.BoundedSemaphore:
    """What lets :data:`HOST_CLIPS` films of ``url``'s host be read at once, in this process."""
    with _host_gates_lock:
        return _host_gates.setdefault(
            urlsplit(url).netloc.lower(), threading.BoundedSemaphore(HOST_CLIPS)
        )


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


def ffmpeg_film(
    url: str, times: Sequence[float], *, timeout: float = READ_TIMEOUT
) -> list[Any]:
    """The pictures at ``times`` (ascending), read in one run: one stream from the host, not one per frame.

    Fewer when the video ends before the last of them, or when the time runs out after some came.
    """
    from PIL import Image

    start = times[0]
    pick = "0"  # the k-th picture taken is the first one at or after the k-th time
    for k, t in reversed(list(enumerate(times))):
        pick = f"if(eq(selected_n,{k}),gte(t,{round(t - start, 3)}),{pick})"
    try:
        out = _run(
            "ffmpeg",
            *("-threads", "1", "-ss", str(start), *_http_args(url, timeout)),
            *("-an", "-sn", "-frames:v", str(len(times)), "-fps_mode", "passthrough"),
            *(
                "-vf",
                f"fps={_ONE_RUN_FPS},select='{pick}',scale='min({FRAME_WIDTH},iw)':-2",
            ),
            *("-f", "image2pipe", "-c:v", "png", "-"),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as late:
        out = late.output or b""
        if _PNG_TAIL not in out:
            raise
    pngs = [_PNG_HEAD + part for part in out.split(_PNG_HEAD)[1:]]
    return [
        Image.open(io.BytesIO(png)).convert("RGB")
        for png in pngs
        if png.endswith(_PNG_TAIL)
    ]


def _is_small(result: VideoResult, url: str) -> bool:
    """Whether the encoding at ``url`` is stated to be small enough to read through."""
    for r in result.renditions:
        if r.url == url:
            if (r.size_bytes or 0) > ONE_RUN_MAX_BYTES:
                return False
            sides = [side for side in (r.width, r.height) if side]
            return bool(sides) and min(sides) <= ONE_RUN_MAX_SIDE
    return False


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


def _is_file(url: str) -> bool:
    """Whether ``url`` looks like a media file rather than a page that plays one."""
    return urlsplit(url).path.lower().endswith(_FILE_ENDINGS)


def _completed(result: VideoResult) -> VideoResult:
    """``result`` with its files, from its own provider when that is one of the package's."""
    from illustration import resolve, sources

    return resolve(result) if result.provider in sources else result


def rendition_frames(
    result: VideoResult,
    n: int,
    *,
    grab: Callable[[str, float], Any] | None = None,
    read_film: Callable[[str, Sequence[float]], Sequence[Any]] | None = None,
    probe: Callable[[str], float | None] = _probed_duration,
    complete: Callable[[VideoResult], VideoResult] = _completed,
) -> list[Keyframe]:
    """``n`` frames read out of the smallest rendition.

    ``read_film(url, times)`` reads them all at once, and is asked for a short span of a small encoding
    (:data:`ONE_RUN_MAX_S`, :data:`ONE_RUN_MAX_SIDE`); ``grab(url, t)`` returns the picture at ``t`` or
    ``None``, one seek each. A ``grab`` of your own is the only reader unless ``read_film`` is given too.
    A result with no file, or with one address
    that may be a player's page, is given to ``complete`` first, which looks its files up. A clip whose
    result has no ``duration_s`` is probed for it; one that does not say gives its first picture. A read that fails ends the clip,
    with the frames it already gave; a file that gives none is left for the next smallest encoding.
    """
    url = smallest_rendition(result)
    if url is None or (not result.renditions and not _is_file(url)):
        try:
            result = complete(result)
        except (TypeError, AttributeError, NameError):
            raise
        except (
            Exception
        ):  # it could not be looked up: the address we have may still play
            if url is None:
                raise
        url = smallest_rendition(result)
    if url is None:
        return []
    if grab is None:
        grab, read_film = ffmpeg_frame, read_film or ffmpeg_film
    until, waited = 0.0, 0.0  # set when this clip's turn comes

    def patiently(read: Callable[[], Any]) -> Any:
        """``read()``, asked again after a wait while the host refuses it.

        The waits are not counted as reading, up to :data:`MAX_WAIT_S` for the clip.
        """
        nonlocal until, waited
        for wait in BACKOFF_S:
            try:
                return read()
            except ReadError as e:
                spent = time.monotonic() >= until
                if not e.host_refuses or spent or waited + wait > MAX_WAIT_S:
                    raise
            time.sleep(wait)
            waited, until = waited + wait, until + wait
        return read()

    def frames_at(url: str) -> list[Keyframe]:
        if result.moment is not None:
            start, duration = (
                result.moment.start,
                result.moment.end - result.moment.start,
            )
        else:
            start, duration = 0.0, result.duration_s or patiently(lambda: probe(url))
        times = frame_times(duration, n, start=start) if duration else [start]
        short = duration and duration <= ONE_RUN_MAX_S
        few = len(times) <= ONE_RUN_MAX_FRAMES
        apart = duration and duration >= n * 2 / _ONE_RUN_FPS
        if (
            read_film is not None
            and (short and few and apart)
            and _is_small(result, url)
        ):
            try:
                images = patiently(lambda: read_film(url, times))
            except (OSError, subprocess.SubprocessError) as e:
                # an ffmpeg that cannot do it this way may still seek
                if _host_refuses(e) or time.monotonic() >= until:
                    raise
            else:
                if images or time.monotonic() >= until:
                    return [Keyframe(image, t) for t, image in zip(times, images)]
        frames: list[Keyframe] = []
        for t in times:
            try:
                image = patiently(lambda: grab(url, t))
            except (OSError, subprocess.SubprocessError):
                if not frames:
                    raise
                break
            if image is not None:
                frames.append(Keyframe(image, t))
            if time.monotonic() >= until:  # the live deadline: a wait moves it
                break
        return frames

    urls = [url, *_other_addresses(result, url)]
    with _host_gate(url):
        until = time.monotonic() + READ_TIMEOUT  # waiting for a turn is not reading
        for url in urls:
            try:
                frames = frames_at(url)
            except (OSError, subprocess.SubprocessError) as e:
                # a host refusing bursts refuses its other files too
                if url == urls[-1] or _host_refuses(e) or time.monotonic() >= until:
                    raise
                continue
            if frames or time.monotonic() >= until:
                return frames
    return []


def _host_refuses(error: Exception) -> bool:
    if isinstance(error, ReadError):
        return error.host_refuses
    return "Too Many Requests" in str(error)  # a caller's own ``grab``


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
