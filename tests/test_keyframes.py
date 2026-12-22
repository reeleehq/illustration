"""Frames of a video hit, and the cascade run on them end to end (#85). Offline: the one test that
reads a video serves it from this machine."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

Image = pytest.importorskip("PIL.Image")

from illustration import keyframes as kf  # noqa: E402
from illustration.cascade import keyframe_stage, metadata_stage, poster_stage, run_cascade  # noqa: E402
from illustration.schema import Rendition, TimeSpan, VideoResult  # noqa: E402

RED, BLUE = (200, 0, 0), (0, 0, 200)


def _clip(i=1, **kw):
    kw.setdefault("url", f"https://e.org/{i}.webm")
    return VideoResult(id=str(i), provider="p", **kw)


def _picture(colour=RED):
    return Image.new("RGB", (4, 4), colour)


class RedAndBlue:
    """An embedder double: a picture's vector is its red and its blue; a text's, the word it is."""

    def embed_text(self, text):
        return {"red": (1.0, 0.0), "blue": (0.0, 1.0)}[text]

    def embed_pil_images(self, images):
        pixels = [im.convert("RGB").resize((1, 1)).getpixel((0, 0)) for im in images]
        return [(r / 255, b / 255) for r, _, b in pixels]


def test_the_cheapest_source_with_frames_is_the_only_one_read():
    asked = []

    def source(name, frames):
        return lambda result, n: asked.append((name, n)) or frames

    one = [kf.Keyframe(_picture())]
    got = kf.keyframes_of(_clip(), n=3, sources=[source("a", []), source("b", one), source("c", one)])
    assert got == one and asked == [("a", 3), ("b", 3)]


def test_a_source_that_fails_gives_way_and_the_last_failure_is_raised_when_nothing_is_left():
    def down(result, n):
        raise OSError("503")

    one = [kf.Keyframe(_picture())]
    assert kf.keyframes_of(_clip(), sources=[down, lambda r, n: one]) == one
    with pytest.raises(OSError, match="503"):
        kf.keyframes_of(_clip(), sources=[down, lambda r, n: []])
    assert kf.keyframes_of(_clip(), sources=[]) == []


@pytest.mark.parametrize("n", [0, -1, 2.0, True])
def test_the_number_of_frames_is_checked(n):
    with pytest.raises(ValueError, match="whole number"):
        kf.keyframes_of(_clip(), n=n)


def test_previews_are_spread_over_the_ones_the_provider_gave():
    fetched = []
    urls = [f"https://e.org/p{i}.jpg" for i in range(15)]
    fetch = lambda url: fetched.append(url) or (None if url.endswith("p5.jpg") else _picture())  # noqa: E731
    got = kf.preview_images(_clip(preview_frames=urls), 3, fetch=fetch)
    assert [u.split("/")[-1] for u in fetched] == ["p2.jpg", "p7.jpg", "p12.jpg"] and len(got) == 3
    assert len(kf.preview_images(_clip(preview_frames=urls[5:7]), 3, fetch=fetch)) == 1  # one is gone


def test_a_storyboard_is_read_for_a_youtube_video_only():
    class Board:
        def frames(self):
            return iter([(float(t), _picture()) for t in range(10)])

    frames = partial(kf.storyboard_frames, sampler=lambda url: Board())
    page = "https://www.youtube.com/watch?v=abcdefghijk"
    assert [f.t for f in frames(_clip(source_page_url=page), 2)] == [2.0, 7.0]
    assert [f.t for f in frames(_clip(url=page, moment=TimeSpan(start=6, end=8)), 5)] == [6.0, 7.0, 8.0]
    assert frames(_clip(), 2) == []


@pytest.mark.parametrize(
    "renditions, url",
    [
        ([dict(height=720), dict(height=360), dict(height=144)], "https://e.org/1"),
        ([dict(height=100), dict(height=200)], "https://e.org/1"),  # all small: the tallest
        ([dict(), dict(height=100)], "https://e.org/1"),  # a size nobody said comes last
        ([dict(height=300, mime_type="application/x-mpegURL"), dict(height=720)], "https://e.org/1"),
        ([dict(height=300, url="file:///etc/passwd")], "https://e.org/full.webm"),
        ([], "https://e.org/full.webm"),
    ],
)
def test_the_smallest_rendition_that_can_be_read(renditions, url):
    found = [Rendition(**{"url": f"https://e.org/{i}", **r}) for i, r in enumerate(renditions)]
    assert kf.smallest_rendition(_clip(url="https://e.org/full.webm", renditions=found)) == url


def test_a_clip_known_only_by_its_page_has_no_frames():
    page = "https://e.org/clip"
    clip = _clip(url=page, source_page_url=page)
    assert kf.smallest_rendition(clip) is None and kf.rendition_frames(clip, 3) == []


def test_the_frames_of_a_rendition_are_the_middles_of_equal_parts():
    grab = lambda url, t: _picture()  # noqa: E731
    times = lambda clip, **kw: [f.t for f in kf.rendition_frames(clip, 2, grab=grab, **kw)]  # noqa: E731
    assert times(_clip(duration_s=8)) == [2.0, 6.0]
    assert times(_clip(duration_s=80, moment=TimeSpan(start=10, end=14))) == [11.0, 13.0]
    assert times(_clip(), probe=lambda url: 4.0) == [1.0, 3.0]
    assert times(_clip(), probe=lambda url: None) == [0.0]  # it does not say how long it is


def test_a_read_that_fails_ends_the_clip_with_what_it_gave():
    asked = []

    def grab(url, t):
        asked.append(t)
        if t > 3:
            raise subprocess.TimeoutExpired("ffmpeg", 1)
        return _picture()

    assert [f.t for f in kf.rendition_frames(_clip(duration_s=8), 4, grab=grab)] == [1.0, 3.0]
    assert asked == [1.0, 3.0, 5.0]  # the fourth is not waited for
    with pytest.raises(subprocess.TimeoutExpired):
        kf.rendition_frames(_clip(duration_s=80), 4, grab=grab)


@pytest.mark.parametrize("url", ["file:///etc/passwd", "/etc/passwd", "concat:a|b", "-i"])
def test_only_the_web_is_read(url):
    with pytest.raises(ValueError, match="http"):
        kf.ffmpeg_frame(url, 0.0)


def test_a_missing_ffmpeg_is_said_and_not_taken_for_clips_without_frames(monkeypatch):
    monkeypatch.setattr(kf.shutil, "which", lambda tool: None)
    clips = [_clip(i, duration_s=3) for i in range(2)]
    with pytest.raises(kf.KeyframeDependencyError, match="ffmpeg"):
        run_cascade("red", clips, [keyframe_stage(scorer=kf.frame_scorer(RedAndBlue()))])


# --- end to end, on a real video -----------------------------------------------------------------


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """``(base URL, requested ranges)`` of a server with two 6 s videos: one blue throughout, one
    that turns red after 4 s."""
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("needs ffmpeg")
    root = tmp_path_factory.mktemp("videos")
    late = "[0]drawbox=c=0xC80000:t=fill:enable='gte(t,4)'"
    for name, chain in {"blue": "[0]null", "late_red": late}.items():
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x0000C8:s=320x240:r=10:d=6",
             "-filter_complex", chain, "-g", "10", "-pix_fmt", "yuv420p", str(root / f"{name}.mp4")],
            check=True,
        )
    ranges = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = root / self.path.strip("/")
            if not path.is_file():
                return self.send_error(404)
            data = path.read_bytes()
            asked = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
            ranges.append((path.name, asked and int(asked[1])))
            a = int(asked[1]) if asked else 0
            b = int(asked[2]) if asked and asked[2] else len(data) - 1
            self.send_response(206 if asked else 200)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(b - a + 1))
            if asked:
                self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
            self.end_headers()
            try:
                self.wfile.write(data[a : b + 1])
            except ConnectionError:
                pass  # ffmpeg hangs up once it has its frame

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", ranges
    server.shutdown()
    server.server_close()


def test_the_cascade_finds_what_only_a_late_frame_shows(served):
    """Same title, same poster score: only the frames tell these clips apart, and only a late one."""
    base, _ = served
    clips = [
        _clip(name, title="harbour red", url=f"{base}/{name}.mp4", poster_url=f"{base}/{name}.jpg",
              duration_s=duration)
        for name, duration in [("blue", 6.0), ("late_red", None), ("missing", 6.0)]
    ]
    stages = [
        metadata_stage(),
        poster_stage(lambda query, shown: [0.5] * len(shown)),
        keyframe_stage(scorer=kf.frame_scorer(RedAndBlue()), min_score=0.5),
    ]
    out = run_cascade("red", clips, stages, on_error="raise")
    assert [c.item.id for c in out.ranked] == ["late_red"]
    assert out.counts["keyframes"] == (3, 1) and out.stopped_by is None


def test_a_frame_is_the_one_asked_for_and_past_the_end_there_is_none(served):
    base, _ = served
    red = lambda t: kf.ffmpeg_frame(f"{base}/late_red.mp4", t).getpixel((5, 5))[0] > 150  # noqa: E731
    assert [red(1.0), red(3.0), red(5.0)] == [False, False, True]
    assert kf.ffmpeg_frame(f"{base}/late_red.mp4", 60.0) is None
    with pytest.raises(subprocess.CalledProcessError):
        kf.ffmpeg_frame(f"{base}/missing.mp4", 0.0)
