# illustration.moments

Moment retrieval in long footage: which span of a video answers a narration beat (#86, part of #37).

A reel of an hour is not a clip. Once it is cut into shots
([`illustration.shots.detect_shots()`](illustration.shots.html.md#illustration.shots.detect_shots)), a beat of narration (a query and a
duration) is answered in three steps, each a small function with a seam:

1. **Score each shot** by what is known of it, from several signals that never share a scale:
   [`frame_shot_scores()`](#illustration.moments.frame_shot_scores) max-pools the frame scores (the SigLIP scores of
   [`illustration.frames`](illustration.frames.html.md#module-illustration.frames)) that fall inside a shot, “any part matches”, and
   [`transcript_shot_scores()`](#illustration.moments.transcript_shot_scores) scores the words said in it against the query
   > (`text_scorer=` swaps the plain word-overlap for anything better).
2. **Fuse the rankings** ([`rank_shots()`](#illustration.moments.rank_shots)): rank-based reciprocal rank fusion, as the package
   does across providers, so a frame score and a transcript score are never added. Equal scores
   share a rank (`ir.fuse_hits` numbers them in list order, which here would let time decide a
   tie), and ties across signals go to the earlier shot. A signal that is absent is left out; with
   one signal the ranking is that signal’s.
3. **Choose the span** ([`best_moment()`](#illustration.moments.best_moment)): around the best shot, as long as the beat, no
   more than the footage, on a shot boundary when it can be: a shot longer than the beat is
   cut around the best frame, a shorter one takes its better neighbour until it is long enough.

**Which error costs more.** A span a little *too short* loses the end of the answer; one \*too
long\* spends the beat’s time on other footage. The beat’s length is the editor’s ask, so the span
is as long as the beat (never longer) and contains the best shot, or the best part of it, whenever
the beat is at least as long as that shot; footage shorter than the beat is returned whole, shorter
than asked, rather than padded with nothing.

[`find_moment()`](#illustration.moments.find_moment) is the three in one call; [`with_moment()`](#illustration.moments.with_moment) puts the result on a
[`VideoResult`](illustration.schema.html.md#illustration.schema.VideoResult) (`moment`).

```pycon
>>> from illustration.schema import TimeSpan
>>> shots = [TimeSpan(start=0, end=4), TimeSpan(start=4, end=10), TimeSpan(start=10, end=12)]
>>> m = find_moment(shots, "red kite", frame_scores=[(1, .1), (6, .9), (11, .2)], target_s=3)
>>> (m.start, m.end)
(4.5, 7.5)
```

### Module Attributes

| [`DFLT_RRF_K`](#illustration.moments.DFLT_RRF_K)   | The reciprocal-rank-fusion constant (`ir.fuse_hits`'s own default).   |
|---------------------------------------------------------------|-----------------------------------------------------------------------|

### Functions

| [`best_moment`](#illustration.moments.best_moment)(shots, ranked, \*, target_s[, ...])    | The span of about `target_s` seconds around the best of `ranked` (see the module docstring).             |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| [`find_moment`](#illustration.moments.find_moment)(shots, query, \*, target_s[, ...])     | The span of `shots` that best answers `query` in `target_s` seconds: score, fuse, choose.                |
| [`frame_shot_scores`](#illustration.moments.frame_shot_scores)(shots, frame_scores)             | Per shot, the best score of the frames inside it (max-pool), `None` where it has no frame.               |
| [`rank_shots`](#illustration.moments.rank_shots)(shots, signals, \*[, weights, rrf_k])   | The shots, best first, fused by rank across the `signals` (name -> a score per shot, `None` = unscored). |
| [`transcript_shot_scores`](#illustration.moments.transcript_shot_scores)(shots, segments, query, \*) | Per shot, the best `text_scorer(query, words)` over the segments that overlap it.                        |
| [`with_moment`](#illustration.moments.with_moment)(result, moment)                        | `result` with its `moment` set (a copy; the span that matched the query).                                |
| [`word_overlap`](#illustration.moments.word_overlap)(query, text)                          | The share of the query's words that `text` has, 0 to 1.                                                  |

### Classes

| [`ScoredShot`](#illustration.moments.ScoredShot)(index, span, score, signals)   | A shot and what the signals said of it; `score` is the fused (ordinal) score.   |
|--------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|

### illustration.moments.DFLT_RRF_K *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 60*

The reciprocal-rank-fusion constant (`ir.fuse_hits`’s own default).

### *class* illustration.moments.ScoredShot(index, span, score, signals)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A shot and what the signals said of it; `score` is the fused (ordinal) score.

### illustration.moments.best_moment(shots, ranked, `*`, target_s, anchor_t=None)

The span of about `target_s` seconds around the best of `ranked` (see the module docstring).

A best shot longer than `target_s` is cut to it, centred on `anchor_t` (the best frame’s
time) when that is inside the shot, else on the shot’s middle, and kept inside the shot. A shorter
one grows through its better-ranked neighbour, one shot at a time, until it is long enough; the
span is then cut to `target_s` and always keeps the best shot whole. Footage shorter than
`target_s` is returned whole. `shots` must be in time order and touch.

* **Return type:**
  [`TimeSpan`](illustration.schema.html.md#illustration.schema.TimeSpan)

### illustration.moments.find_moment(shots, query, \*, target_s, frame_scores=None, segments=None, text_scorer=<function word_overlap>, min_text_score=0.0, weights=None, rrf_k=60)

The span of `shots` that best answers `query` in `target_s` seconds: score, fuse, choose.

Give `frame_scores` (`(t, score)`), `segments` (`(start, end, words)`) or both.
`weights` may name `"frames"` and `"transcript"`; one for a signal not given is ignored.
Raises when no signal scored any shot. A signal whose scores are all equal (a failed model’s
zeros) still ranks, by time; check the scores are informative before trusting the span.

* **Return type:**
  [`TimeSpan`](illustration.schema.html.md#illustration.schema.TimeSpan)

### illustration.moments.frame_shot_scores(shots, frame_scores)

Per shot, the best score of the frames inside it (max-pool), `None` where it has no frame.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### illustration.moments.rank_shots(shots, signals, `*`, weights=None, rrf_k=60)

The shots, best first, fused by rank across the `signals` (name -> a score per shot, `None` = unscored).

Each shot’s `score` is the sum over the signals that ranked it of `weight / (rrf_k + rank)`
(ranks from 1; equal scores share a rank), also with a single signal, so the score is always
ordinal. A shot a signal has no score for is absent from that signal’s ranking, not worst in it;
a non-finite score counts as none. Equal fused scores go to the earlier shot. Shots no signal
scored come last, in time order, with score 0. `weights` (finite, above 0) may name only
the given signals.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ScoredShot`](#illustration.moments.ScoredShot)]

### illustration.moments.transcript_shot_scores(shots, segments, query, \*, text_scorer=<function word_overlap>, min_text_score=0.0)

Per shot, the best `text_scorer(query, words)` over the segments that overlap it.

`None` where no segment overlaps the shot or none scores above `min_text_score`: speech that
shares no word with the query is no evidence, and zeros must not rank the shots among themselves.
A scorer whose scale goes below 0 (a log-probability) sets `min_text_score` lower, or `None`
to let every finite score count.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### illustration.moments.with_moment(result, moment)

`result` with its `moment` set (a copy; the span that matched the query).

* **Return type:**
  [`VideoResult`](illustration.schema.html.md#illustration.schema.VideoResult)

### illustration.moments.word_overlap(query, text)

The share of the query’s words that `text` has, 0 to 1.

```pycon
>>> word_overlap("red kite flying", "A red kite over the hill"), word_overlap("", "x")
(0.6666666666666666, 0.0)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)
