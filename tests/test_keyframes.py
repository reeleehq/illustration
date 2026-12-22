"""Frames of a video hit, and the cascade run on them end to end (#85). Offline: the one test that
reads a video serves it from this machine."""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from contextvars import ContextVar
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


def test_a_missing_extra_costs_a_clip_nothing_when_another_source_has_frames():
    def needs_yb(result, n):
        raise ImportError("install yb")

    def down(result, n):
        raise OSError("503")

    one = [kf.Keyframe(_picture())]
    assert kf.keyframes_of(_clip(), sources=[needs_yb, lambda r, n: one]) == one
    with pytest.raises(ImportError, match="yb"):  # the failure to act on, not the last one
        kf.keyframes_of(_clip(), sources=[needs_yb, down])


def test_the_sources_go_from_cheap_to_dear():
    assert kf.DFLT_SOURCES == (kf.preview_images, kf.storyboard_frames, kf.rendition_frames)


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
    inside = _clip(preview_frames=urls, moment=TimeSpan(start=1, end=2))
    assert kf.preview_images(inside, 3, fetch=fetch) == []  # a preview does not say when it is


def test_a_storyboard_is_read_for_a_youtube_video_only():
    class Board:
        def frames(self):
            return iter([(float(t), _picture()) for t in range(10)])

    frames = partial(kf.storyboard_frames, sampler=lambda url: Board())
    page = "https://www.youtube.com/watch?v=abcdefghijk"
    assert [f.t for f in frames(_clip(source_page_url=page), 2)] == [2.0, 7.0]
    assert [f.t for f in frames(_clip(url=page, moment=TimeSpan(start=6, end=8)), 5)] == [6.0, 7.0, 8.0]
    between = _clip(url=page, moment=TimeSpan(start=6.2, end=6.8))
    assert [f.t for f in frames(between, 5)] in ([6.0], [7.0])  # the nearest, not the whole video
    assert frames(_clip(), 2) == []


@pytest.mark.parametrize(
    "renditions, url",
    [
        ([dict(height=720), dict(height=360), dict(height=144)], "https://e.org/1"),
        ([dict(height=100), dict(height=200)], "https://e.org/1"),  # all small: the tallest
        ([dict(height=100), dict()], "https://e.org/1"),  # unsaid, and one that is too small
        ([dict(height=360), dict()], "https://e.org/0"),
        # NASA: only the original says its size, and the rest are listed best first
        ([dict(height=1080, width=1920), dict(), dict()], "https://e.org/2"),
        # portrait: the short side is what the embedder is given
        ([dict(width=360, height=640), dict(width=135, height=240)], "https://e.org/0"),
        # the Internet Archive may put the original last; no picture size, but the bytes are known
        ([dict(size_bytes=30_000_000), dict(size_bytes=4_000_000_000)], "https://e.org/0"),
        ([dict(size_bytes=900), dict(height=1080)], "https://e.org/1"),  # a stub
        ([dict(url="https://e.org/words.srt"), dict(height=1080)], "https://e.org/1"),
        ([dict(height=300, url="http://[bad"), dict(height=720)], "https://e.org/1"),
        ([dict(height=300, mime_type="application/x-mpegURL"), dict(height=720)], "https://e.org/1"),
        ([dict(height=300, url="file:///etc/passwd")], "https://e.org/full.webm"),
        ([], "https://e.org/full.webm"),
    ],
)
def test_the_smallest_rendition_that_can_be_read(renditions, url):
    found = [Rendition(**{"url": f"https://e.org/{i}", **r}) for i, r in enumerate(renditions)]
    assert kf.smallest_rendition(_clip(url="https://e.org/full.webm", renditions=found)) == url


def test_a_clip_known_only_by_its_page_is_completed_first():
    page = "https://e.org/clip"
    clip = _clip(url=page, source_page_url=page)
    assert kf.smallest_rendition(clip) is None
    assert kf.rendition_frames(clip, 3) == []  # and nobody knows its provider

    def complete(result):
        return result.model_copy(update={"url": "https://e.org/1.mp4", "duration_s": 4.0})

    grab = lambda url, t: (url, t)  # noqa: E731
    got = kf.rendition_frames(clip, 2, grab=grab, complete=complete)
    assert [f.image for f in got] == [("https://e.org/1.mp4", 1.0), ("https://e.org/1.mp4", 3.0)]


def test_a_provider_s_own_hit_is_completed_by_that_provider(monkeypatch):
    import illustration

    asked = []
    monkeypatch.setattr(illustration, "resolve", lambda r: asked.append(r.provider) or r)
    page = "https://images.nasa.gov/details/x"
    hit = VideoResult(id="x", provider="nasa_video", url=page, source_page_url=page)
    assert hit.provider in illustration.sources
    assert kf.rendition_frames(hit, 2) == [] and asked == ["nasa_video"]


def test_an_address_that_may_be_a_player_s_page_is_looked_up_and_kept_when_that_fails():
    def complete(result):
        return result.model_copy(update={"url": "https://e.org/film.mp4"})

    def down(result):
        raise OSError("503")

    grab = lambda url, t: url  # noqa: E731
    read = lambda url, complete: kf.rendition_frames(  # noqa: E731
        _clip(url=url, duration_s=2), 1, grab=grab, complete=complete
    )[0].image
    assert read("https://e.org/player?id=1", complete) == "https://e.org/film.mp4"
    assert read("https://e.org/player?id=1", down) == "https://e.org/player?id=1"
    assert read("https://e.org/own.WEBM?x=1", complete) == "https://e.org/own.WEBM?x=1"  # a file: not looked up


def test_a_lookup_that_fails_is_said_when_there_is_no_address_and_a_bug_always():
    page = "https://e.org/clip"

    def down(result):
        raise OSError("503")

    def bug(result):
        raise TypeError("a coding error")

    with pytest.raises(OSError, match="503"):
        kf.rendition_frames(_clip(url=page, source_page_url=page), 1, complete=down)
    with pytest.raises(TypeError, match="coding"):
        kf.rendition_frames(_clip(url="https://e.org/player?id=1"), 1, complete=bug)


class Clock:
    """``time.monotonic`` that moves only when a read takes ``took`` seconds."""

    def __init__(self, monkeypatch):
        self.now = 0.0
        monkeypatch.setattr(kf.time, "monotonic", lambda: self.now)

    def spending(self, took, answer):
        def read(*args):
            self.now += took
            return answer

        return read


def test_a_slow_clip_starts_no_read_after_its_time(monkeypatch):
    clock = Clock(monkeypatch)
    slow = clock.spending(0.6 * kf.READ_TIMEOUT, _picture())
    assert len(kf.rendition_frames(_clip(duration_s=8), 4, grab=slow)) == 2
    assert len(kf.preview_images(_clip(preview_frames=list("abcd")), 4, fetch=slow)) == 2
    # looking for how long the clip is counts too
    probe = clock.spending(0.9 * kf.READ_TIMEOUT, 8.0)
    assert len(kf.rendition_frames(_clip(), 4, grab=slow, probe=probe)) == 1


def test_a_preview_is_not_waited_for_longer_than_a_read(monkeypatch):
    from illustration import _imageio

    waits = []
    monkeypatch.setattr(_imageio, "fetch_image", lambda url, timeout: waits.append(timeout))
    assert kf.preview_images(_clip(preview_frames=["https://e.org/1.jpg"]), 1) == []
    assert waits == [kf.READ_TIMEOUT]


def test_how_ffmpeg_is_asked(monkeypatch):
    asked = {}

    def run(argv, **kw):
        asked.update(argv=argv, **kw)
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    monkeypatch.setattr(kf.shutil, "which", lambda tool: tool)
    monkeypatch.setattr(kf.subprocess, "run", run)
    assert kf.ffmpeg_frame("https://e.org/v.mp4", 12.5) is None
    argv = asked["argv"]
    after = lambda flag: argv[argv.index(flag) + 1]  # noqa: E731
    assert argv.index("-ss") < argv.index("-i")  # a seek in the file, not a decode up to there
    assert after("-ss") == "12.5" and after("-i") == "https://e.org/v.mp4"
    assert after("-protocol_whitelist") == "http,https,tls,tcp,httpproxy"  # and no local file
    assert after("-user_agent") == kf.user_agent() and after("-rw_timeout") == "15000000"
    assert str(kf.FRAME_WIDTH) in after("-vf")
    assert asked["timeout"] == kf.READ_TIMEOUT and asked["stdin"] == subprocess.DEVNULL


def test_the_default_scorer_is_the_package_s_and_is_checked_before_a_frame_is_fetched(monkeypatch):
    from illustration import reranking

    monkeypatch.setattr(reranking, "default_scorer", RedAndBlue)
    frames = [kf.Keyframe(_picture(RED)), kf.Keyframe(_picture(BLUE))]
    assert kf.frame_scorer()("red", frames) == [pytest.approx(200 / 255), 0.0]

    def missing():
        raise ImportError("install [rerank]")

    fetched = []
    monkeypatch.setattr(reranking, "check_rerank_requirements", missing)
    with pytest.raises(ImportError, match="rerank"):
        run_cascade("red", [_clip()], [keyframe_stage(fetched.append)])
    assert fetched == []


def test_clips_are_looked_at_several_at_a_time_and_stay_in_order():
    together = threading.Barrier(3, timeout=20)  # breaks unless three calls are in flight at once

    def frames_of(clip):
        together.wait()
        return [clip]

    clips = [_clip(i) for i in range(3)]
    stage = keyframe_stage(frames_of, lambda q, frames: [int(f.id) for f in frames], workers=3)
    assert [c.item.id for c in run_cascade("q", clips, [stage]).ranked] == ["2", "1", "0"]


def test_your_own_frames_are_asked_for_one_at_a_time_in_your_thread():
    threads = []

    def frames_of(clip):
        threads.append(threading.current_thread())
        return [clip]

    run_cascade("q", [_clip(1), _clip(2)], [keyframe_stage(frames_of, lambda q, frames: [1.0, 1.0])])
    assert threads == [threading.current_thread()] * 2


def test_a_bug_ends_the_run_without_looking_at_every_clip():
    looked = []

    def frames_of(clip):
        looked.append(clip.id)
        time.sleep(0.02)
        raise TypeError("a coding error")

    stage = keyframe_stage(frames_of, lambda q, frames: [], workers=2)
    with pytest.raises(TypeError, match="coding"):
        run_cascade("q", [_clip(i) for i in range(40)], [stage])
    assert len(looked) < 20


def test_the_package_s_frames_are_read_in_threads_that_see_the_bound_credentials(monkeypatch):
    bound = ContextVar("bound", default=None)
    seen = []

    def frames_of(clip):
        seen.append((threading.current_thread() is threading.main_thread(), bound.get()))
        return [clip]

    monkeypatch.setattr(kf, "keyframes_of", frames_of)
    bound.set("a key")
    run_cascade("q", [_clip(1), _clip(2)], [keyframe_stage(scorer=lambda q, frames: [1.0, 1.0])])
    assert seen == [(False, "a key")] * 2


def test_a_missing_extra_costs_the_clips_that_need_it_unless_none_can_be_read(monkeypatch):
    def frames_of(clip):
        if clip.id == "1":
            raise ImportError("install yb")
        return [clip]

    count = lambda q, frames: [1.0] * len(frames)  # noqa: E731
    with pytest.raises(ImportError, match="yb"):  # yours: a mistake to be told of
        run_cascade("q", [_clip(1), _clip(2)], [keyframe_stage(frames_of, count)])
    monkeypatch.setattr(kf, "keyframes_of", frames_of)
    with pytest.warns(UserWarning, match="1 of 2 .* yb"):
        out = run_cascade("q", [_clip(1), _clip(2)], [keyframe_stage(scorer=count)])
    assert [c.item.id for c in out.ranked] == ["2"]
    with pytest.raises(ImportError, match="yb"):
        run_cascade("q", [_clip(1)], [keyframe_stage(scorer=count)])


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
    # one picture every 5 s: blue, red, green
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x0000C8:s=64x64:r=1/5:d=5",
         "-f", "lavfi", "-i", "color=c=0xC80000:s=64x64:r=1/5:d=5",
         "-f", "lavfi", "-i", "color=c=0x00C800:s=64x64:r=1/5:d=5",
         "-filter_complex", "concat=n=3", "-pix_fmt", "yuv420p", str(root / "slides.mp4")],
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


def _two_encodings():
    return VideoResult(
        id="1",
        provider="p",
        url="https://e.org/full.webm",
        duration_s=10.0,
        renditions=[
            Rendition(url=f"https://e.org/{h}.webm", height=h) for h in (240, 360)
        ],
    )


def _grab_refusing(part, message):
    def grab(url, t):
        if part in url:
            raise OSError(message)
        return url

    return grab


def test_a_dead_encoding_is_left_for_the_next_one():
    frames = kf.rendition_frames(
        _two_encodings(), 2, grab=_grab_refusing("240", "404 Not Found")
    )
    assert {f.image for f in frames} == {"https://e.org/360.webm"}


def test_a_refusal_of_bursts_is_not_tried_on_another_encoding():
    with pytest.raises(OSError, match="429"):
        kf.rendition_frames(
            _two_encodings(), 2, grab=_grab_refusing("240", "429 Too Many Requests")
        )


def test_a_failed_read_says_why(monkeypatch):
    def run(cmd, **kw):
        raise subprocess.CalledProcessError(8, cmd, stderr=b"x\nServer returned 404\n")

    monkeypatch.setattr(kf.shutil, "which", lambda tool: tool)
    monkeypatch.setattr(kf.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError, match="Server returned 404"):
        kf.ffmpeg_frame("https://e.org/a.webm", 0.0)


@pytest.mark.parametrize(
    "said, refused",
    [
        ("{url}: Server returned 4XX Client Error, but not one of 40{{0,1,3,4}}", True),
        ("Server returned 429 Too Many Requests", True),
        ("{url}: Server returned 404 Not Found", False),
    ],
)
def test_the_host_refusing_is_read_from_ffmpeg_not_from_the_address(said, refused):
    url = "https://e.org/429 Too Many/a.webm"
    stderr = said.format(url=url).encode()
    error = kf.ReadError(8, ["ffmpeg", "-i", url], stderr=stderr)
    assert error.host_refuses is refused


def test_an_encoding_that_gives_no_picture_is_left_for_the_next_one():
    grab = lambda url, t: None if "240" in url else url  # noqa: E731
    frames = kf.rendition_frames(_two_encodings(), 2, grab=grab)
    assert {f.image for f in frames} == {"https://e.org/360.webm"}


def test_one_host_is_read_two_films_at_a_time():
    import threading

    lock, running, most = threading.Lock(), [], []

    def grab(url, t):
        with lock:
            running.append(url)
            most.append(len(running))
        time.sleep(0.05)
        with lock:
            running.remove(url)
        return url

    def read(host):
        clip = VideoResult(
            id=host, provider="p", url=f"https://{host}/a.webm", duration_s=4.0
        )
        assert len(kf.rendition_frames(clip, 2, grab=grab)) == 2

    def together(*hosts):
        most.clear()
        threads = [threading.Thread(target=read, args=(h,)) for h in hosts]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return max(most)

    assert together(*["one.example"] * 6) == kf.HOST_CLIPS
    assert together("a.example", "b.example", "c.example", "d.example") > kf.HOST_CLIPS


def _refusing(times, *, said=b"Server returned 4XX Client Error, x"):
    """A ``grab`` that is refused ``times`` times at each moment, then served."""
    asked: dict = {}

    def grab(url, t):
        asked[t] = asked.get(t, 0) + 1
        if asked[t] <= times:
            raise kf.ReadError(8, ["ffmpeg", "-i", url], stderr=said)
        return url

    return grab, asked


@pytest.mark.parametrize(
    "times, said, got, tries",
    [
        (1, b"Server returned 4XX Client Error, x", 4, 2),
        (9, b"Server returned 4XX Client Error, x", 0, 3),
        (9, b"Server returned 404 Not Found", 0, 1),
    ],
)
def test_a_refused_read_is_asked_again_after_a_wait(
    monkeypatch, times, said, got, tries
):
    waits: list = []
    monkeypatch.setattr(kf.time, "sleep", waits.append)
    grab, asked = _refusing(times, said=said)
    clip = VideoResult(id="1", provider="p", url="https://w.example/a.webm", duration_s=8.0)
    if got:
        assert len(kf.rendition_frames(clip, got, grab=grab)) == got
        assert sum(waits) == got * kf.BACKOFF_S[0] <= kf.MAX_WAIT_S
    else:
        with pytest.raises(kf.ReadError):
            kf.rendition_frames(clip, 4, grab=grab)
        assert waits == list(kf.BACKOFF_S[: tries - 1])
    assert max(asked.values()) == tries


def test_waiting_for_a_turn_is_not_reading(monkeypatch):
    import threading

    monkeypatch.setattr(kf, "READ_TIMEOUT", 0.2)
    got: list = []

    def grab(url, t):
        time.sleep(0.05)
        return url

    def read():
        clip = VideoResult(id="1", provider="p", url="https://q.example/a.webm", duration_s=8.0)
        got.append(len(kf.rendition_frames(clip, 3, grab=grab)))

    threads = [threading.Thread(target=read) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert got == [3] * 8


def test_a_wait_between_frames_does_not_cost_later_frames(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(kf.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(kf.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    served = _refusing(1)[0]

    def grab(url, t):
        picture = served(url, t)  # a refusal raises at once
        now[0] += 4.0  # a slow read: the third ends 12 s of reading in, waits aside
        return picture

    clip = VideoResult(id="1", provider="p", url="https://c.example/a.webm", duration_s=8.0)
    assert len(kf.rendition_frames(clip, 4, grab=grab)) == 4


def _small_film(height=240, duration=40.0):
    return VideoResult(
        id="1",
        provider="p",
        url="https://s.example/full.webm",
        duration_s=duration,
        renditions=[Rendition(url="https://s.example/small.webm", height=height)],
    )


@pytest.mark.parametrize(
    "clip, runs",
    [
        (_small_film(), 1),
        (_small_film(height=1080), 0),  # too big to read through
        (_small_film(duration=3600.0), 0),  # too long to read through
        (_small_film(duration=0.5), 0),  # times too close for one run to keep apart
    ],
)
def test_a_short_small_film_is_read_in_one_run(monkeypatch, clip, runs):
    asked = []

    def run(tool, *args, timeout):
        asked.append(args)
        return kf._PNG_HEAD + b"x" + kf._PNG_TAIL if "-fps_mode" in args else b""

    monkeypatch.setattr(kf, "_run", run)
    monkeypatch.setattr("PIL.Image.open", lambda stream: _picture())
    frames = kf.rendition_frames(clip, 4)
    assert sum("-fps_mode" in args for args in asked) == runs
    if runs:
        assert len(asked) == 1 and [f.t for f in frames] == [5.0]


def test_one_run_that_runs_out_of_time_keeps_what_came(monkeypatch):
    def run(tool, *args, timeout):
        out = kf._PNG_HEAD + b"x" + kf._PNG_TAIL + kf._PNG_HEAD + b"cut"
        raise subprocess.TimeoutExpired(tool, timeout, output=out)

    monkeypatch.setattr(kf, "_run", run)
    monkeypatch.setattr("PIL.Image.open", lambda stream: _picture())
    assert len(kf.ffmpeg_film("https://s.example/v.webm", [1.0, 3.0])) == 1


def test_one_run_takes_the_pictures_a_seek_each_would(served):
    base, _ = served  # a film made by the fixture: red only after 4 s
    images = kf.ffmpeg_film(f"{base}/late_red.mp4", [1.0, 3.0, 5.0, 60.0])
    assert [i.getpixel((5, 5))[0] > 150 for i in images] == [False, False, True]


def test_clips_that_cannot_be_read_are_reported():
    def frames_of(result):
        if result.id == "gone":
            raise OSError("429 Too Many Requests")
        return [result]

    stage = keyframe_stage(frames_of, lambda query, frames: [1.0] * len(frames))
    with pytest.warns(UserWarning, match="1 of 2 results could not be read.*429"):
        assert stage.score("q", [_clip("a"), _clip("gone")]) == [1.0, None]


@pytest.mark.parametrize("said", [b"Unrecognized option 'fps_mode'.", b""])
def test_a_run_that_fails_gives_way_to_seeks(monkeypatch, said):
    def run(tool, *args, timeout):
        if "-fps_mode" in args:
            if said:
                raise kf.ReadError(1, [tool], stderr=said)
            return b""  # ran, and gave no picture
        return b"png"

    monkeypatch.setattr(kf, "_run", run)
    monkeypatch.setattr("PIL.Image.open", lambda stream: _picture())
    assert len(kf.rendition_frames(_small_film(), 4)) == 4


def test_one_run_takes_no_later_picture_of_a_slow_film_than_a_seek(served):
    base, _ = served
    url, times = f"{base}/slides.mp4", [0.6, 1.9, 3.1, 6.0]
    seen = lambda image: max(range(3), key=image.getpixel((5, 5)).__getitem__)  # noqa: E731
    red, green = 0, 1
    # a seek takes the next new picture: red (from 5 s) for the first three, green (10 s) for 6 s
    assert [seen(kf.ffmpeg_frame(url, t)) for t in times] == [red, red, red, green]
    # one run takes red for all: at 6 s it is the picture on screen, not one from 4 s later
    assert [seen(image) for image in kf.ffmpeg_film(url, times)] == [red, red, red, red]
