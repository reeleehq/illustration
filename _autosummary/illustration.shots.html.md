# illustration.shots

Cut a video into shots: the first step of moment retrieval (#84, part of #37).

Long footage is not one picture. To say *where* in a reel something is, the
reel is first cut into shots (spans between hard cuts), each shot is scored, and
the best span is chosen. This module is the first step: shots in, as
[`TimeSpan`](illustration.schema.html.md#illustration.schema.TimeSpan) objects that cover the clip with no gap.

Two ways in, one result.

- **Frames in** ([`frame_shots()`](#illustration.shots.frame_shots)): a pure detector over `(t, image)` pairs,
  with no dependency beyond numpy and Pillow. It works on frames the package
  already samples ([`illustration.frames`](illustration.frames.html.md#module-illustration.frames): storyboards, or frames cut from a
  file), so it needs no video file and is testable offline. It compares colour
  histograms of consecutive frames, and calls a cut where the distance is both
  large (`threshold`) and large against its recent neighbours (`ratio`, so a
  camera whip or a flicker that raises every distance is not a cut).
  The resolution is the sampling interval: a cut is placed at the first frame of
  the new shot, so sample about as often as the shortest shot you care about.
- **A file in** ([`scenedetect_shots()`](#illustration.shots.scenedetect_shots)): PySceneDetect’s `ContentDetector`
  on the file, exact to the frame (the `[shots]` extra, imported lazily).

**What a wrong answer costs** ([`ERROR_COSTS`](#illustration.shots.ERROR_COSTS), data): a *missed* cut joins two shots
into one span, and the best-span choice downstream can then return footage from the wrong
scene; a *false* cut only splits a shot in two, which moment retrieval (#86) re-joins when
neighbouring shots score alike. So a missed cut costs more, and the defaults lean towards
cutting too much (a low `threshold` and `ratio`). The numbers are starting points, not
benchmarked: a corpus with marked cuts would set them by expected cost.

[`detect_shots()`](#illustration.shots.detect_shots) picks by the kind of `source` (a path: the file route;
anything else: frames), and takes `detector=` to swap in another (TransNetV2,
a hosted service): a callable `source -> list[TimeSpan]`.

```pycon
>>> import numpy as np
>>> dark, light = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 200, np.uint8)
>>> frames = [(0.0, dark), (1.0, dark), (2.0, light), (3.0, light)]
>>> [(s.start, s.end) for s in detect_shots(frames, duration=4.0, min_len_s=0.5)]
[(0.0, 2.0), (2.0, 4.0)]
```

### Module Attributes

| [`ERROR_COSTS`](#illustration.shots.ERROR_COSTS)            | What each kind of wrong answer costs, relative (see the module docstring).                        |
|-------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| [`DFLT_THRESHOLD`](#illustration.shots.DFLT_THRESHOLD)         | A cut needs a histogram distance (0 = same, 1 = disjoint) of at least this.                       |
| [`DFLT_RATIO`](#illustration.shots.DFLT_RATIO)             |                                                                                                   |
| [`DFLT_MIN_SHOT_S`](#illustration.shots.DFLT_MIN_SHOT_S)        | the stronger one stays.                                                                           |
| [`DFLT_CONTENT_THRESHOLD`](#illustration.shots.DFLT_CONTENT_THRESHOLD) | PySceneDetect's `ContentDetector` threshold (its own scale, 0-255 of colour change; its default). |

### Functions

| [`detect_shots`](#illustration.shots.detect_shots)(source, \*[, detector])     | The shots of `source`, as ordered spans that touch.                                               |
|-------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| [`frame_shots`](#illustration.shots.frame_shots)(frames, \*[, duration, ...]) | Shots of a clip from frames sampled over it, by histogram distance.                               |
| [`histogram_distance`](#illustration.shots.histogram_distance)(a, b, \*[, bins])     | How different two frames' colour histograms are: 0 identical, 1 disjoint.                         |
| [`scenedetect_shots`](#illustration.shots.scenedetect_shots)(path, \*[, ...])       | Shots of a video file by PySceneDetect's `ContentDetector` (the `[shots]` extra, 0.7+).           |
| [`spans_from_cuts`](#illustration.shots.spans_from_cuts)(cuts, \*[, start])       | Gap-free spans from `start` to `end` split at `cuts` (cuts outside, or at the ends, are dropped). |

### Exceptions

| [`ShotDependencyError`](#illustration.shots.ShotDependencyError)   | The optional extra the chosen detector needs is not installed.   |
|------------------------------------------------------------------------|------------------------------------------------------------------|

### illustration.shots.DFLT_CONTENT_THRESHOLD *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 27.0*

PySceneDetect’s `ContentDetector` threshold (its own scale, 0-255 of colour change; its default).

### illustration.shots.DFLT_MIN_SHOT_S *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.5*

the stronger one stays.

* **Type:**
  Cuts closer than this (seconds) are one cut

### illustration.shots.DFLT_RATIO *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 2.5*

… and at least this many times the mean of the last `window` distances that were not cuts.

### illustration.shots.DFLT_THRESHOLD *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.3*

A cut needs a histogram distance (0 = same, 1 = disjoint) of at least this.

### illustration.shots.ERROR_COSTS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]* *= {'false_cut': 1.0, 'missed_cut': 3.0}*

What each kind of wrong answer costs, relative (see the module docstring). A missed cut
merges two shots; a false cut splits one, and is undone by neighbours that score alike.

### *exception* illustration.shots.ShotDependencyError

Bases: [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

The optional extra the chosen detector needs is not installed.

### illustration.shots.detect_shots(source, `*`, detector=None, \*\*options)

The shots of `source`, as ordered spans that touch.

`source`: one file path (PySceneDetect) or `(t, image)` frames (the pure
detector); `options` go to that detector (their names differ: `threshold` for
frames, `content_threshold` for a file). `detector=`: any callable
`(source, **options) -> spans` replaces both (TransNetV2, a hosted service); its
answer (`TimeSpan` objects or `(start, end)` pairs) is checked to touch. The built-in
routes also start at the clip’s start and end at its end.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](illustration.schema.html.md#illustration.schema.TimeSpan)]

### illustration.shots.frame_shots(frames, `*`, duration=None, threshold=0.3, ratio=2.5, window=5, min_len_s=0.5, bins=16)

Shots of a clip from frames sampled over it, by histogram distance.

`frames`: `(t, image)` pairs in time order. `duration`: the clip’s
length, the end of the last shot (default: the last frame’s time). A cut is
placed at the first frame of the new shot. See the module docstring for
`threshold` and `ratio`; `min_len_s` merges cuts closer than it.

A single frame, or none, is one shot (or no shot). A cut closer than `min_len_s` to the
start or the end of the clip is dropped: that is the shortest shot kept. Frames are sorted by time.

```pycon
>>> import numpy as np
>>> a, b = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 255, np.uint8)
>>> [(s.start, s.end) for s in frame_shots([(0, a), (1, a), (2, b), (3, b)], duration=4)]
[(0.0, 2.0), (2.0, 4.0)]
>>> frame_shots([])
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](illustration.schema.html.md#illustration.schema.TimeSpan)]

### illustration.shots.histogram_distance(a, b, `*`, bins=16)

How different two frames’ colour histograms are: 0 identical, 1 disjoint.

Half the L1 distance between the per-channel normalised histograms, so the
scale does not depend on the frame size or the number of channels.

```pycon
>>> import numpy as np
>>> black, white = np.zeros((4, 4, 3), np.uint8), np.full((4, 4, 3), 255, np.uint8)
>>> histogram_distance(black, black), histogram_distance(black, white)
(0.0, 1.0)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### illustration.shots.scenedetect_shots(path, `*`, content_threshold=27.0, min_len_s=0.5)

Shots of a video file by PySceneDetect’s `ContentDetector` (the `[shots]` extra, 0.7+).

Exact to the frame. `content_threshold` is PySceneDetect’s own scale (0-255 of colour
change), not [`frame_shots()`](#illustration.shots.frame_shots)’s `threshold` fraction. A clip with no cut is one shot.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](illustration.schema.html.md#illustration.schema.TimeSpan)]

### illustration.shots.spans_from_cuts(cuts, `*`, start=0.0, end)

Gap-free spans from `start` to `end` split at `cuts` (cuts outside, or at the ends, are dropped).

```pycon
>>> [(s.start, s.end) for s in spans_from_cuts([2.0, 5.0], end=8.0)]
[(0.0, 2.0), (2.0, 5.0), (5.0, 8.0)]
>>> [(s.start, s.end) for s in spans_from_cuts([0.0, 9.0], end=8.0)]
[(0.0, 8.0)]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](illustration.schema.html.md#illustration.schema.TimeSpan)]
