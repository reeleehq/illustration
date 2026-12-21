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


def _cols(k: int, width: int = 100) -> np.ndarray:
    """A frame whose first ``k`` of ``width`` columns are white and the rest black: the distance
    between two of them is the difference of their ``k`` over ``width``."""
    frame = np.zeros((4, width, 3), np.uint8)
    frame[:, :k] = 255
    return frame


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


def test_a_jump_that_is_only_a_little_bigger_than_the_shot_s_own_motion_is_not_a_cut():
    """The ratio rule: after a busy stretch (distance 0.2 each frame), 0.45 is within 2.5 x 0.2."""
    ks = [0, 20, 0, 20, 0, 45, 45, 45]
    frames = [(float(t), _cols(k)) for t, k in enumerate(ks)]
    assert len(frame_shots(frames, duration=8.0, ratio=2.5, threshold=0.3)) == 1
    assert len(frame_shots(frames, duration=8.0, ratio=1.0, threshold=0.3)) == 2


def test_a_flicker_is_cut_at_its_jumps_the_cost_leans_to_cutting():
    values = [0, 0, 0, 0, 200, 0, 200, 0]
    frames = [(float(t), _flat(v)) for t, v in enumerate(values)]
    assert _bounds(frame_shots(frames, duration=8.0, min_len_s=0.5))[:2] == [(0.0, 4.0), (4.0, 5.0)]


def test_of_cuts_within_the_minimum_shot_only_the_stronger_stays_and_runs_do_not_creep():
    quiet = [(float(t), _flat(0)) for t in range(3)]
    # a weak step (0 -> 100) then a strong one (100 -> 255), 0.2 s apart, in the middle of the clip
    frames = [(t, _cols(0)) for t, _ in quiet] + [(3.0, _cols(30)), (3.2, _cols(100))] + [(float(t), _cols(100)) for t in range(4, 8)]
    assert _bounds(frame_shots(frames, duration=8.0, min_len_s=1.0)) == [(0.0, 3.2), (3.2, 8.0)]
    # cuts every 0.3 s, each stronger than the last: one run only up to min_len_s from its first
    from illustration.shots import _keep_stronger

    cuts = [(1.0, 0.4), (1.3, 0.5), (1.6, 0.6), (1.9, 0.7)]
    assert _keep_stronger(cuts, min_len_s=1.0) == [1.9]  # one run from 1.0 (1.9 is the strongest)
    assert _keep_stronger(cuts + [(2.05, 0.3)], min_len_s=1.0) == [1.9, 2.05]  # 2.05 is past 1.0 + min_len: a new run


def test_a_cut_too_close_to_either_end_of_the_clip_is_dropped():
    frames = [(0.0, _flat(0)), (0.2, _flat(255))] + [(float(t), _flat(255)) for t in range(1, 6)]
    assert len(frame_shots(frames, duration=6.0, min_len_s=1.0)) == 1


def test_two_quick_cuts_in_a_row_are_both_found():
    frames = [(float(t), _flat(v)) for t, v in enumerate([0, 0, 0, 100, 100, 200, 200, 200, 200])]
    assert _bounds(frame_shots(frames, duration=9.0, min_len_s=0.5)) == [(0.0, 3.0), (3.0, 5.0), (5.0, 9.0)]


def test_no_frames_is_no_shots_and_one_frame_is_one_shot():
    assert frame_shots([]) == []
    assert _bounds(frame_shots([(2.0, _flat(5))], duration=5.0)) == [(2.0, 5.0)]
    assert _bounds(frame_shots([(2.0, _flat(5))])) == [(2.0, 2.0)]


def test_frames_out_of_order_are_sorted_and_a_duration_before_the_first_frame_is_refused():
    frames = [(float(t), _flat(20 if t < 4 else 220)) for t in range(8)]
    assert _bounds(frame_shots(frames[::-1], duration=8.0)) == [(0.0, 4.0), (4.0, 8.0)]
    with pytest.raises(ValueError, match="before the first frame"):
        frame_shots(frames, duration=-1.0)


def test_images_of_other_kinds_give_the_same_distance_or_a_clear_error():
    from PIL import Image

    black, white = _flat(0), _flat(255)
    for dark, light in [
        (black[..., 0], white[..., 0]),  # grey
        (np.dstack([black, black[..., :1]]), np.dstack([white, white[..., :1]])),  # RGBA
        (black / 255.0, white / 255.0),  # float in [0, 1]
        (black.astype(np.uint16) * 257, white.astype(np.uint16) * 257),  # 16-bit
        (Image.fromarray(black), Image.fromarray(white)),
        (Image.fromarray(black).convert("P"), Image.fromarray(white).convert("P")),
    ]:
        assert histogram_distance(dark, light) == pytest.approx(1.0)
        assert histogram_distance(dark, dark) == 0.0
    assert histogram_distance(black[..., 0], white) == 1.0  # grey next to RGB
    with pytest.raises(ValueError, match="non-empty"):
        histogram_distance(np.zeros((0, 4, 3), np.uint8), black)


def test_a_list_of_paths_or_bytes_is_refused_by_name():
    with pytest.raises(TypeError, match="pairs"):
        detect_shots(["a.mp4", "b.mp4"])
    with pytest.raises(TypeError, match="pairs"):
        detect_shots([b"abc"])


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
    assert _bounds(detect_shots("clip.mp4", detector=lambda src: [(0, 2), (2, 5)])) == [(0.0, 2.0), (2.0, 5.0)]
    with pytest.raises(ValueError, match="no gap or overlap"):
        detect_shots("clip.mp4", detector=lambda src: [TimeSpan(start=0, end=2), TimeSpan(start=3, end=5)])


class _T:
    def __init__(self, s):
        self.seconds = s


def _fake_scenedetect(monkeypatch, scenes):
    seen = {}
    mod = types.ModuleType("scenedetect")

    class ContentDetector:
        def __init__(self, threshold, min_scene_len):
            seen["detector"] = (threshold, min_scene_len)

    def detect(path, detector, start_in_scene=False):
        seen["path"], seen["start_in_scene"] = path, start_in_scene
        return [(_T(a), _T(b)) for a, b in scenes]

    mod.ContentDetector = ContentDetector
    mod.detect = detect
    monkeypatch.setitem(sys.modules, "scenedetect", mod)
    return seen


def test_a_path_goes_to_scenedetect_with_the_options_in_its_own_units(monkeypatch, tmp_path):
    seen = _fake_scenedetect(monkeypatch, [(0.0, 3.5), (3.5, 9.0)])
    clip = tmp_path / "clip.mp4"
    spans = detect_shots(clip, content_threshold=30.0, min_len_s=1.0)
    assert _bounds(spans) == [(0.0, 3.5), (3.5, 9.0)]
    assert seen["path"] == str(clip) and seen["detector"] == (30.0, 1.0)
    assert seen["start_in_scene"] is True  # a clip with no cut comes back as one scene


def test_a_real_scenedetect_finds_the_cut_in_a_generated_clip(tmp_path):
    """The one test that runs the real library (skips where it or OpenCV is absent)."""
    pytest.importorskip("scenedetect", minversion="0.7")
    cv2 = pytest.importorskip("cv2")
    path = str(tmp_path / "clip.mp4")
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 10, (64, 48))
    if not writer.isOpened():
        pytest.skip("OpenCV has no mp4 writer here")
    rng = np.random.default_rng(1)
    for k in range(40):
        base = 30 if k < 20 else 200
        writer.write(np.clip(base + rng.integers(-5, 6, (48, 64, 3)), 0, 255).astype(np.uint8))
    writer.release()
    spans = detect_shots(path, min_len_s=0.5)
    assert len(spans) == 2 and spans[0].end == pytest.approx(2.0, abs=0.11)
    assert spans[0].start == 0.0 and spans[-1].end == pytest.approx(4.0, abs=0.11)


def test_the_file_route_names_the_extra_when_scenedetect_is_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "scenedetect", None)
    with pytest.raises(ShotDependencyError, match=r"illustration\[shots\]"):
        detect_shots("clip.mp4")
