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


def test_the_place_in_a_shot_where_little_moves_is_where_the_pictures_are_closest():
    base = np.random.default_rng(3).integers(60, 190, (9, 9)).astype(float)
    drift = np.random.default_rng(4).normal(0, 1, (9, 9))

    def at(t):
        return Image.fromarray((base + 3.0 * t * drift).clip(0, 255).astype("uint8")).resize((90, 90))

    still = [(float(t), at(t)) for t in range(16)]
    found = vd.find_clip([(t - 9, im) for t, im in still[9:14]], still, max_distance=30)
    assert found.offset == 9.0 and (found.span.start, found.span.end) == (9.0, 13.0)


def test_a_match_needs_enough_moments_of_both():
    whole = film(1)
    assert vd.find_clip(whole[:2], whole) is None  # too short to tell
    assert vd.find_clip(whole[:3], whole) is not None
    burst = [(k / 10, whole[0][1]) for k in range(9)]  # nine frames of one moment
    assert vd.find_clip(burst, [whole[0], *film(2)[1:]]) is None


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
    results = [hit(1, 24), hit(2, 60), hit(3, 24.9), hit(4, 300), hit(5, 305)]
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


def test_two_moments_of_one_film_stay_two():
    whole = film(1, 60)
    results = [hit("a", 60, moment=TimeSpan(start=0, end=20)), hit("b", 60, moment=TimeSpan(start=30, end=50))]
    frames_of = lambda r: [f for f in whole if r.moment.start <= f[0] < r.moment.end]  # noqa: E731
    assert len(vd.group_duplicate_videos(results, frames_of=frames_of)) == 2


def test_a_film_that_cannot_be_read_is_left_alone_and_said():
    def frames_of(r):
        if r.id == "2":
            raise OSError("429 Too Many Requests")
        return film(1)

    with pytest.warns(UserWarning, match="1 of 3 films could not be read.*429"):
        groups = vd.group_duplicate_videos([hit(1), hit(2), hit(3)], frames_of=frames_of)
    assert [len(g) for g in groups] == [2, 1]


@pytest.mark.parametrize("workers", [1, 4])
def test_a_missing_dependency_is_raised_when_no_film_could_be_read(workers):
    def frames_of(r):
        raise ImportError("install ffmpeg")

    with pytest.raises(ImportError, match="ffmpeg"):
        vd.group_duplicate_videos([hit(1), hit(2)], frames_of=frames_of, workers=workers)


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
