"""Two uploads of one film, and a clip in a longer one (#87). Offline: films are drawn here."""

from __future__ import annotations

import warnings

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")

from illustration import video_duplicates as vd  # noqa: E402
from illustration.schema import TimeSpan, VideoResult  # noqa: E402


def film(seed, seconds=24, *, every=1.0, shot_s=2):
    """``(t, picture)`` pairs of a film that shows a new picture every ``shot_s`` seconds."""
    shots = np.random.default_rng(seed).integers(0, 255, (99, 6, 6), dtype="uint8")
    return [
        (float(t), Image.fromarray(shots[int(t // shot_s)]).resize((160, 90)).convert("RGB"))
        for t in np.arange(0, seconds, every)
    ]


def poor_copy(frames):
    """Smaller, brighter, with less contrast."""
    return [(t, im.resize((64, 36)).point(lambda v: 40 + v * 0.8)) for t, im in frames]


def hit(i, duration=24.0, **kw):
    return VideoResult(provider="p", id=str(i), url=f"https://e.org/{i}.webm", duration_s=duration, **kw)


def groups_of(films, results, **kw):
    groups = vd.group_duplicate_videos(results, frames_of=lambda r: films[r.id], **kw)
    return [[m.id for m in g.members] for g in groups]


# --- a clip in a film -----------------------------------------------------------------


def test_a_clip_is_found_where_it_is_however_the_two_were_sampled():
    whole = film(1, 60, every=0.5)
    clip = [(t - 20.25, im) for t, im in film(1, 60, every=0.75) if 20.25 <= t < 32]
    found = vd.find_clip(poor_copy(clip), whole)
    assert found.offset == pytest.approx(20.25, abs=1.0) and found.coverage > 0.9
    assert found.span.start == pytest.approx(20.25, abs=1.0)
    assert found.span.end == pytest.approx(31.5, abs=1.0)


def test_another_film_is_not_the_film():
    assert vd.find_clip(film(1), film(2, 60)) is None


def test_the_same_pictures_at_other_times_are_not_the_clip():
    """What the times add to comparing pictures: a recut is not the film."""
    frames = film(1, 24, shot_s=1)
    shuffled = np.random.default_rng(0).permutation(len(frames))
    recut = [(t, frames[k][1]) for (t, _), k in zip(frames, shuffled)]
    assert vd.find_clip(recut, frames) is None


def shaky(frames, amount, seed=9):
    """The same shots taken again: nearly the same pictures."""
    rng = np.random.default_rng(seed)
    out = []
    for t, im in frames:
        noise = np.asarray(Image.fromarray(rng.integers(0, 255, (9, 9), dtype="uint8")).resize(im.size))
        mixed = np.asarray(im.convert("L")) * (1 - amount) + noise * amount
        out.append((t, Image.fromarray(mixed.astype("uint8"))))
    return out


def test_of_two_places_that_look_alike_the_closest_is_the_one():
    shots = film(1, 10)
    first, second = shaky(shots, 0.12), [(t + 10, im) for t, im in shots]
    distance = [vd._signature([a])[1] @ vd._signature([b])[1].T for a, b in zip(first, second)]
    assert any(0 < (64 - d.item()) / 2 <= vd.DFLT_MAX_DISTANCE for d in distance)
    found = vd.find_clip(shots, first + second)
    assert found.offset == pytest.approx(10.0, abs=0.01) and found.coverage == 1.0
    assert vd.find_clip(shots, first).coverage >= 0.6  # the other place would have done


def test_a_copy_that_differs_by_a_few_bits_is_the_film():
    whole = film(1)
    copy = shaky(whole, 0.12)
    assert vd.find_clip(copy, whole) is not None
    assert vd.find_clip(copy, whole, max_distance=0) is None


def test_frames_that_fall_on_both_sides_of_a_step_still_line_up():
    whole = film(1, 30, shot_s=1)
    times = [10.0, 11.9, 12.4, 13.9, 14.1, 15.9, 16.1, 17.9]
    clip = [(t - 10, whole[int(t)][1]) for t in times]
    whole[2] = (2.0, whole[12][1])  # seen before: where the steps are counted from
    assert vd.find_clip(clip, whole).coverage == 1.0


def test_a_film_sampled_unevenly_is_searched_with_its_longer_steps():
    pictures = dict(film(1, 60, every=0.25, shot_s=2))
    whole = [(t, im) for t, im in pictures.items() if t % 2 < 0.75]  # bursts of three
    clip = [(t - 21.5, pictures[t]) for t in np.arange(21.5, 33.5, 1.0)]
    assert vd.find_clip(clip, whole).offset == pytest.approx(21.5, abs=1.5)


def test_a_match_needs_enough_different_pictures():
    whole = film(1, shot_s=1)
    assert vd.find_clip(whole[:2], whole) is None  # too short to tell
    assert vd.find_clip(whole[:3], whole).coverage == 1.0
    burst = [(k / 10, whole[0][1]) for k in range(9)]  # nine frames of one moment
    assert vd.find_clip(burst, whole) is None


def test_five_frames_of_eight_are_enough_when_nothing_else_looks_like_them():
    whole, other = film(1, 32, every=4), film(2, 32, every=4)
    assert vd.find_clip(whole[:5] + other[5:], whole).coverage == 0.625
    assert vd.find_clip(whole[:4] + other[4:], whole) is None


def talk(room, speaker):
    """A fixed camera: one room, and a small speaker who hardly moves."""
    picture = film(room, 1)[0][1]
    frames = []
    for t in range(24):
        frame = picture.copy()
        frame.paste((40 * speaker, 90, 60), (70 + 3 * speaker + t % 2, 40, 80 + 3 * speaker, 60))
        frames.append((float(t), frame))
    return frames


def walking_talk(seed, seconds=180):
    """The same fixed camera; a large speaker who walks about, twice a second."""
    rng = np.random.default_rng(seed)
    room = np.random.default_rng(7).integers(0, 255, (5, 8), dtype="uint8")
    room = Image.fromarray(room).resize((160, 90), Image.BICUBIC)
    grey, x, frames = int(rng.integers(0, 255)), 80.0, []
    for k in range(seconds * 2):
        x = float(np.clip(x + rng.normal(0, 5), 20, 110))
        frame = room.copy()
        frame.paste(grey, (int(x), 30, int(x) + 30, 90))
        frames.append((k / 2, frame))
    return frames


def test_a_piece_of_a_talk_is_not_placed_in_another_one_by_the_same_camera():
    talks = {seed: walking_talk(seed) for seed in (3, 4, 5, 6)}
    for i, one in talks.items():
        for j, other in talks.items():
            assert i == j or vd.find_clip(one, other) is None, (i, j)
    assert vd.find_clip(talks[3], talks[3]).offset == 0  # it is not that nothing is ever found


def test_two_talks_in_one_room_are_not_one_film():
    films = {"1": talk(5, 1), "2": talk(5, 2), "3": talk(5, 3)}
    assert groups_of(films, [hit(1), hit(2), hit(3)]) == [["1"], ["2"], ["3"]]


def test_blank_frames_say_nothing():
    black = Image.new("RGB", (160, 90))
    dark = [(float(t), black) for t in range(20)]
    assert vd.find_clip(dark, dark) is None
    faded = [(t, black) if t < 4 else (t, im) for t, im in film(1)]
    assert vd.find_clip(faded, film(1)).coverage == 1.0


def test_no_frames_is_no_match():
    assert vd.find_clip([], film(1)) is None and vd.find_clip(film(1), []) is None


# --- search results -------------------------------------------------------------------


def test_uploads_of_one_film_are_one_group_best_first():
    films = {"1": film(1), "2": film(2), "3": poor_copy(film(1))}
    results = [hit(1, width=320, height=180), hit(2), hit(3, 24.4, width=1920, height=1080)]
    assert groups_of(films, results) == [["3", "1"], ["2"]]
    kept = vd.dedupe_videos(results, frames_of=lambda r: films[r.id])
    assert [r.id for r in kept] == ["3", "2"]
    everything = vd.dedupe_videos(results, frames_of=lambda r: films[r.id], strategy="all")
    assert [r.id for r in everything] == ["3", "1", "2"]


def test_only_films_of_about_one_length_are_read():
    read = []
    results = [hit(1, 24), hit(2, 60), hit(3, 24.9), hit(4, 300), hit(5, 301), hit(6, 305)]
    frames_of = lambda r: read.append(r.id) or film(int(r.id))  # noqa: E731
    vd.group_duplicate_videos(results, frames_of=frames_of)
    assert read == ["1", "3", "4", "5"]
    vd.group_duplicate_videos([hit(1, 24), hit(2, 60)], frames_of=lambda r: 1 / 0)


def test_a_film_that_does_not_say_its_length_is_compared_with_all():
    films = {"1": film(1), "2": film(2), "3": film(1)}
    assert groups_of(films, [hit(1), hit(2, 60), hit(3, None)]) == [["1", "3"], ["2"]]


def test_an_excerpt_is_not_the_film():
    films = {"1": film(1, 24), "2": film(1, 60)}
    assert groups_of(films, [hit(1, None), hit(2, None)]) == [["1"], ["2"]]


def test_two_moments_of_one_film_stay_two_even_when_they_overlap():
    whole = film(1, 60)
    results = [hit("a", 60, moment=TimeSpan(start=s, end=s + 20)) for s in (0, 1, 6)]
    frames_of = lambda r: [f for f in whole if r.moment.start <= f[0] < r.moment.end]  # noqa: E731
    assert len(vd.group_duplicate_videos(results, frames_of=frames_of)) == 3
    copies = [results[0], hit("b", 60, moment=TimeSpan(start=6, end=26))]
    assert len(vd.group_duplicate_videos(copies, frames_of=frames_of)) == 2


def test_the_same_moment_of_two_uploads_is_one_wherever_it_is_in_each():
    whole = film(1, 60)
    results = [hit("a", 60, moment=TimeSpan(start=10, end=30)), hit("b", 90, moment=TimeSpan(start=40, end=60))]
    late = [(t + 30, im) for t, im in whole]
    frames_of = lambda r: [f for f in (whole if r.id == "a" else late)  # noqa: E731
                           if r.moment.start <= f[0] < r.moment.end]
    assert len(vd.group_duplicate_videos(results, frames_of=frames_of)) == 1


def test_a_moment_is_compared_by_its_own_length():
    read = []
    results = [hit(1, 60, moment=TimeSpan(start=0, end=20)), hit(2, 60, moment=TimeSpan(start=0, end=50))]
    vd.group_duplicate_videos(results, frames_of=lambda r: read.append(r.id) or [])
    assert read == []


def test_every_member_of_a_group_matches_every_other():
    a, b, c = film(1, 24), film(2, 24), film(3, 24)
    half = a[:8] + b[8:]  # each shares two thirds of its shots with the next
    films = {"1": a[:16] + c[16:], "2": a[:8] + a[8:16] + b[16:], "3": half}
    results = [hit(1), hit(2), hit(3)]
    assert vd.find_clip(films["1"], films["3"]) is None
    assert groups_of(films, results) == [["1", "2"], ["3"]]


def test_two_moments_of_one_film_stay_two():
    whole = film(1, 60)
    results = [hit("a", 60, moment=TimeSpan(start=0, end=20)), hit("b", 60, moment=TimeSpan(start=30, end=50))]
    frames_of = lambda r: [f for f in whole if r.moment.start <= f[0] < r.moment.end]  # noqa: E731
    assert len(vd.group_duplicate_videos(results, frames_of=frames_of)) == 2


def test_a_film_read_half_way_is_said():
    films = {"1": film(1), "2": film(1)[:2]}
    with pytest.warns(UserWarning, match="1 of 2 films could not be read, or gave too few"):
        assert groups_of(films, [hit(1), hit(2)]) == [["1"], ["2"]]


def test_a_search_result_that_gives_fewer_frames_than_asked_is_said(monkeypatch):
    monkeypatch.setattr(vd, "timed_frames", lambda r: film(1, 24, every=3)[: 8 if r.id == "1" else 4])
    with pytest.warns(UserWarning, match="8 frames were asked"):
        vd.group_duplicate_videos([hit(1), hit(2)])


def test_the_size_is_the_largest_rendition_s_when_the_hit_states_none():
    from illustration.schema import Rendition

    large = hit(2, renditions=[Rendition(url="u", width=w, height=w // 2) for w in (320, 1920)])
    films = {"1": film(1), "2": film(1)}
    assert groups_of(films, [hit(1, width=640, height=360), large]) == [["2", "1"]]


def test_results_may_be_an_iterator():
    films = {"1": film(1), "2": film(1)}
    assert groups_of(films, (hit(i) for i in (1, 2))) == [["1", "2"]]


def test_the_caller_s_context_holds_in_the_threads():
    from contextvars import ContextVar

    key = ContextVar("key")
    key.set("mine")
    seen = []
    vd.group_duplicate_videos([hit(1), hit(2)], frames_of=lambda r: seen.append(key.get()) or film(1), workers=2)
    assert seen == ["mine", "mine"]


def test_a_film_that_cannot_be_read_is_left_alone_and_said():
    def frames_of(r):
        if r.id == "2":
            raise OSError("429 Too Many Requests")
        return film(1)

    with pytest.warns(UserWarning, match="1 of 3 films could not be read.*429 Too"):
        groups = vd.group_duplicate_videos([hit(1), hit(2), hit(3)], frames_of=frames_of)
    assert [len(g) for g in groups] == [2, 1]


@pytest.mark.parametrize("workers", [1, 4])
def test_a_missing_dependency_is_raised_when_no_film_could_be_read(workers):
    def frames_of(r):
        raise ImportError("install ffmpeg")

    with pytest.raises(ImportError, match="ffmpeg"):
        vd.group_duplicate_videos([hit(1), hit(2)], frames_of=frames_of, workers=workers)


def test_an_outage_beside_it_does_not_hide_a_missing_dependency():
    def frames_of(r):
        raise OSError("503") if r.id == "1" else ImportError("install ffmpeg")

    with pytest.raises(ImportError, match="ffmpeg"):
        vd.group_duplicate_videos([hit(1), hit(2)], frames_of=frames_of)


def test_a_bug_in_the_frame_reader_is_not_an_outage():
    with pytest.raises(TypeError):
        vd.group_duplicate_videos([hit(1), hit(2)], frames_of=lambda r: None)


def test_reading_several_at_once_changes_nothing():
    films = {str(i): film(i % 3) for i in range(1, 8)}
    results = [hit(i) for i in range(1, 8)]
    assert groups_of(films, results, workers=4) == groups_of(films, results)


def test_images_and_unknown_strategies_are_refused():
    from illustration.schema import ImageResult

    with pytest.raises(TypeError, match="group_duplicates groups images"):
        vd.group_duplicate_videos([ImageResult(provider="p", id="1", url="u")])
    with pytest.raises(ValueError, match="unknown duplicate strategy"):
        vd.dedupe_videos([hit(1)], strategy="biggest")


def test_search_results_are_read_where_the_times_are_known(monkeypatch):
    """Not from previews: a provider does not say when they were taken."""
    from illustration import keyframes as kf

    frames = {t: im for t, im in film(1)}
    grab = lambda url, t: frames[float(int(t))]  # noqa: E731
    clip = hit(1, preview_frames=["https://e.org/p.jpg"])
    read = kf.rendition_frames
    source = lambda r, n: read(r, n, grab=grab)  # noqa: E731
    monkeypatch.setattr(kf, "rendition_frames", source)
    assert [t for t, _ in vd.timed_frames(clip, n=4)] == [3.0, 9.0, 15.0, 21.0]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        (group,) = vd.group_duplicate_videos([clip, hit(2)])
    assert len(group) == 2


def test_a_recording_that_starts_one_frame_later_is_another_one():
    long = film(1, 270, shot_s=3)
    every = 30  # seconds between the frames read from each
    at = {t: im for t, im in long}
    films = {
        "1": [(float(t), at[float(t)]) for t in range(0, 240, every)],
        "2": [(float(t), at[float(t + every)]) for t in range(0, 240, every)],
    }
    assert groups_of(films, [hit(1, 240), hit(2, 240)]) == [["1"], ["2"]]


def test_one_hit_listed_twice_is_one_film_and_is_read_once():
    read = []
    groups = vd.group_duplicate_videos(
        [hit(1), hit(1), hit(2)], frames_of=lambda r: read.append(r.id) or []
    )
    assert [[m.id for m in g.members] for g in groups] == [["1", "1"], ["2"]]
    assert read == ["1", "2"]


def test_one_film_read_at_slightly_other_times_is_still_one():
    at = dict(film(1, 270, shot_s=10))
    films = {
        "1": [(float(t), at[float(t)]) for t in range(0, 240, 30)],
        "2": [(float(t), at[float(t)]) for t in range(8, 248, 30)],  # a storyboard's
    }
    assert groups_of(films, [hit(1, 240), hit(2, 240)]) == [["1", "2"]]


def test_blank_frames_do_not_widen_the_allowed_start_offset():
    from PIL import Image

    at = dict(film(1, 270, shot_s=10))
    black = Image.new("RGB", (160, 90))
    read = lambda shift: [  # noqa: E731
        (float(t), black if t in (60, 150) else at[float(t + shift)])
        for t in range(0, 240, 30)
    ]
    films = {"1": read(0), "2": read(30)}
    assert groups_of(films, [hit(1, 240), hit(2, 240)]) == [["1"], ["2"]]
