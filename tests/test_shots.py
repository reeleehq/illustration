"""Shot detection (#84): the frame detector, the spans, the file route through a faked PySceneDetect."""

from __future__ import annotations

import sys
import types

import numpy as np
import pytest

from illustration.schema import TimeSpan
from illustration.shots import (
    ShotDependencyError,
    detect_shots,
    frame_shots,
    histogram_distance,
    spans_from_cuts,
)


def _flat(value: int) -> np.ndarray:
    return np.full((12, 16, 3), value, np.uint8)


def _noisy(value: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.clip(value + rng.integers(-6, 7, (12, 16, 3)), 0, 255).astype(np.uint8)


def _bounds(spans):
    return [(s.start, s.end) for s in spans]


def test_a_hard_cut_between_flat_frames_is_found_and_the_spans_touch():
    frames = [(float(t), _flat(20 if t < 4 else 220)) for t in range(8)]
    assert _bounds(frame_shots(frames, duration=8.0)) == [(0.0, 4.0), (4.0, 8.0)]


def test_noise_and_a_slow_fade_are_not_cuts():
    frames = [(float(t), _noisy(100, t)) for t in range(10)]
    assert _bounds(frame_shots(frames, duration=10.0)) == [(0.0, 10.0)]
    base = np.random.default_rng(0).integers(0, 200, (24, 32, 3))
    fade = [(float(t), np.clip(base + 4 * t, 0, 255).astype(np.uint8)) for t in range(10)]
    assert _bounds(frame_shots(fade, duration=10.0)) == [(0.0, 10.0)]


def test_a_flicker_is_not_cut_at_every_jump():
    """The ratio test: once big distances are the local norm, a further jump is not a cut."""
    values = [0, 0, 0, 0, 200, 0, 200, 0, 200, 0, 200, 0]
    frames = [(float(t), _flat(v)) for t, v in enumerate(values)]
    jumps = sum(1 for a, b in zip(values, values[1:]) if a != b)
    assert len(frame_shots(frames, duration=12.0)) - 1 < jumps


def test_cuts_closer_than_the_minimum_shot_keep_the_stronger():
    frames = [(0.0, _flat(0)), (0.2, _flat(120)), (0.4, _flat(255)), (3.0, _flat(255))]
    spans = frame_shots(frames, duration=4.0, threshold=0.3, ratio=0.0, min_len_s=1.0)
    assert len(spans) == 2


def test_no_frames_is_no_shots_and_one_frame_is_one_shot():
    assert frame_shots([]) == []
    assert _bounds(frame_shots([(2.0, _flat(5))], duration=5.0)) == [(2.0, 5.0)]


def test_the_distance_is_a_fraction_whatever_the_size_or_channels():
    a, b = _flat(0), _flat(255)
    assert histogram_distance(a, a) == 0.0 and histogram_distance(a, b) == 1.0
    grey_a, grey_b = a[..., 0], b[..., 0]
    assert histogram_distance(grey_a, grey_b) == 1.0
    assert histogram_distance(np.zeros((3, 3, 3), np.uint8), np.full((30, 30, 3), 255, np.uint8)) == 1.0


def test_spans_from_cuts_drops_cuts_outside_and_dedupes():
    assert _bounds(spans_from_cuts([3, 3, -1, 9, 0], end=6.0)) == [(0.0, 3.0), (3.0, 6.0)]


def test_a_custom_detector_replaces_both_routes_and_a_gap_is_refused():
    spans = detect_shots("clip.mp4", detector=lambda src: [TimeSpan(start=0, end=2), TimeSpan(start=2, end=5)])
    assert _bounds(spans) == [(0.0, 2.0), (2.0, 5.0)]
    with pytest.raises(ValueError, match="no gap or overlap"):
        detect_shots("clip.mp4", detector=lambda src: [TimeSpan(start=0, end=2), TimeSpan(start=3, end=5)])


class _T:
    def __init__(self, s):
        self.s = s

    def get_seconds(self):
        return self.s


def _fake_scenedetect(monkeypatch, scenes, duration=9.0):
    seen = {}
    mod = types.ModuleType("scenedetect")

    class ContentDetector:
        def __init__(self, threshold, min_scene_len):
            seen["detector"] = (threshold, min_scene_len)

    def detect(path, detector):
        seen["path"] = path
        return [(_T(a), _T(b)) for a, b in scenes]

    mod.ContentDetector = ContentDetector
    mod.detect = detect
    mod.open_video = lambda path: types.SimpleNamespace(duration=_T(duration))
    monkeypatch.setitem(sys.modules, "scenedetect", mod)
    return seen


def test_a_path_goes_to_scenedetect_with_the_options(monkeypatch, tmp_path):
    seen = _fake_scenedetect(monkeypatch, [(0.0, 3.5), (3.5, 9.0)])
    clip = tmp_path / "clip.mp4"
    spans = detect_shots(clip, threshold=30.0, min_len_s=1.0)
    assert _bounds(spans) == [(0.0, 3.5), (3.5, 9.0)]
    assert seen["path"] == str(clip) and seen["detector"] == (30.0, "1.0s")


def test_a_file_with_no_cut_is_one_shot_as_long_as_the_file(monkeypatch):
    _fake_scenedetect(monkeypatch, [], duration=7.5)
    assert _bounds(detect_shots("clip.mp4")) == [(0.0, 7.5)]


def test_the_file_route_names_the_extra_when_scenedetect_is_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "scenedetect", None)
    with pytest.raises(ShotDependencyError, match=r"illustration\[shots\]"):
        detect_shots("clip.mp4")
