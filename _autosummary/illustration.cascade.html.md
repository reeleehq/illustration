# illustration.cascade

Cheap-first relevance cascade: spend the expensive scorer only on what the cheap ones leave (#85, part of #37).

Whole-reel archives return many candidates, and the best judges (a vision model on keyframes, a VLM
reading a span) cost more per candidate than the search itself. A cascade runs the scorers
**cheapest first**, and each stage sees only the survivors of the one before:

1. **metadata text** ([`metadata_stage()`](#illustration.cascade.metadata_stage)): the query’s words against the title, description and
   tags the provider returned: free;
2. **poster frame** ([`poster_stage()`](#illustration.cascade.poster_stage)): the SigLIP reranker’s scorer on `poster_url`: one image
   (default: the package’s own scorer, the `[rerank]` extra, built on first use);
3. **keyframes** ([`keyframe_stage()`](#illustration.cascade.keyframe_stage)): a few frames per candidate, max-pooled (“any part matches”).
   By default [`illustration.keyframes.keyframes_of()`](illustration.keyframes.html.md#illustration.keyframes.keyframes_of) finds them (the provider’s previews, a
   storyboard, or a few seeks into the smallest rendition) and SigLIP scores them; both are seams;
4. **judge** ([`judge_stage()`](#illustration.cascade.judge_stage)): a VLM on the top-k only; the judge is the caller’s.

Every stage is a [`Stage`](#illustration.cascade.Stage): a scorer with the package’s `(query, items) -> scores` shape, a
`keep` (how many go on), an optional `min_score` floor and a `cost` per item. Each paid one is an
injectable seam, so tests run offline and a missing one is simply a stage that is not there.
[`run_cascade()`](#illustration.cascade.run_cascade) stops before a stage the `budget` cannot pay for, and says so; a stage that
raises ends the run with the survivors so far (`on_error="stop"`, the package’s fail-soft rule) or
raises (`on_error="raise"`). Only outages are swallowed: a `TypeError`, `AttributeError`,
`NameError` or `ImportError` always raises, as does a scorer that returns the wrong number of scores.

**Which error costs more.** A relevant clip dropped by an early stage is gone for good; an irrelevant one
kept costs a later stage’s price for one more item. So the early stages are generous (a low floor, a wide
`keep`) and the narrow cut is left to the last, most accurate stage. The defaults in [`DFLT_KEEP`](#illustration.cascade.DFLT_KEEP)
lean that way; they are starting points, not benchmarked.

```pycon
>>> from illustration.schema import VideoResult
>>> clips = [VideoResult(id=str(i), provider="p", url="https://e.org/v.webm", title=t)
...          for i, t in enumerate(["a red kite", "a blue whale", "kite festival"])]
>>> out = run_cascade("red kite", clips, [metadata_stage(keep=2)])
>>> [(c.item.id, c.scores["metadata"]) for c in out.ranked]
[('0', 1.0), ('2', 0.5)]
```

### Module Attributes

| [`DFLT_KEEP`](#illustration.cascade.DFLT_KEEP)         | wide early, narrow late (see the module docstring for why).                   |
|--------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`SIGLIP_UNSCORABLE`](#illustration.cascade.SIGLIP_UNSCORABLE) | What the package's SigLIP scorer gives an image it could not fetch or decode. |

### Functions

| [`judge_stage`](#illustration.cascade.judge_stage)(judge, \*[, keep, min_score, cost])    | A paid judge (a VLM reading the top windows) over the few that are left.                       |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------|
| [`keyframe_stage`](#illustration.cascade.keyframe_stage)([frames_of, scorer, keep, ...])     | The best of a few keyframes per result (max-pool: "any part matches").                         |
| [`metadata_stage`](#illustration.cascade.metadata_stage)(\*[, keep, min_score, text_scorer]) | The query's words against a result's title, description and tags: free, and the widest cut.    |
| [`poster_stage`](#illustration.cascade.poster_stage)([scorer, keep, min_score, ...])       | `scorer` (the SigLIP reranker's `(query, results) -> scores`) over each result's poster frame. |
| [`run_cascade`](#illustration.cascade.run_cascade)(query, items, stages, \*[, ...])       | Run `stages` in order over `items`; each scores only what the previous kept.                   |

### Classes

| [`CascadeResult`](#illustration.cascade.CascadeResult)(ranked, spent, counts[, ...])   | The survivors best first, what the stages did, and why the run ended.                    |
|------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`Cascaded`](#illustration.cascade.Cascaded)(item, scores, last_stage)            | A surviving item, with the score each stage gave it and the last stage it was scored in. |
| [`Stage`](#illustration.cascade.Stage)(name, score[, keep, min_score, cost])   | One scorer of the cascade.                                                               |

### Exceptions

| [`StageContractError`](#illustration.cascade.StageContractError)   | A stage broke its contract (the wrong number of scores): a bug in the stage, never swallowed.   |
|-----------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|

### *class* illustration.cascade.CascadeResult`T`(ranked, spent, counts, stopped_by=None, error=None, ran=())

Bases: [`Generic`](https://docs.python.org/3/library/typing.html#typing.Generic)[`T`]

The survivors best first, what the stages did, and why the run ended.

### *class* illustration.cascade.Cascaded`T`(item, scores, last_stage)

Bases: [`Generic`](https://docs.python.org/3/library/typing.html#typing.Generic)[`T`]

A surviving item, with the score each stage gave it and the last stage it was scored in.

### illustration.cascade.DFLT_KEEP *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [int](https://docs.python.org/3/builtins/functions.html#int)]* *= {'judge': 5, 'keyframes': 20, 'metadata': 200, 'poster': 60}*

wide early, narrow late (see the
module docstring for why).

* **Type:**
  How many candidates each stage lets through, by stage name

### illustration.cascade.SIGLIP_UNSCORABLE *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= -1.0*

What the package’s SigLIP scorer gives an image it could not fetch or decode.

### *class* illustration.cascade.Stage(name, score, keep=None, min_score=None, cost=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One scorer of the cascade.

### *exception* illustration.cascade.StageContractError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A stage broke its contract (the wrong number of scores): a bug in the stage, never swallowed.

### illustration.cascade.judge_stage(judge, `*`, keep=5, min_score=None, cost=20.0)

A paid judge (a VLM reading the top windows) over the few that are left.

* **Return type:**
  [`Stage`](#illustration.cascade.Stage)

### illustration.cascade.keyframe_stage(frames_of=None, scorer=None, `*`, keep=20, min_score=None, cost=5.0, workers=None)

The best of a few keyframes per result (max-pool: “any part matches”).

`frames_of(result)`: the images to look at, as objects `scorer` reads (for instance copies of
the result whose `thumbnail_url` is a frame); a result with none (or whose `frames_of` fails) scores
`None` and drops, and the failures are warned of, once, with how many and the first one. All
frames of all results go to `scorer` in one call (the query is embedded once).

Without them, the frames are [`illustration.keyframes.keyframes_of()`](illustration.keyframes.html.md#illustration.keyframes.keyframes_of)’s and the scorer
[`illustration.keyframes.frame_scorer()`](illustration.keyframes.html.md#illustration.keyframes.frame_scorer), which reads those (and is checked to be installed before
a frame is fetched): pass your own scorer with your own `frames_of`. `workers` results are looked
at at once: by default one for your `frames_of`, which may not be thread-safe, and
`illustration.keyframes.WORKERS` for the package’s (more than one runs them in threads, each
with the caller’s context, so bound credentials hold). An `ImportError` in your `frames_of` ends
the run; for the package’s, a missing package or program does so only when no result had a frame:
otherwise it is warned of, and costs the results that needed it. (A `partial` of
`keyframes_of`, to change its `n` or `sources`, counts as yours: give it its `workers`.)

* **Return type:**
  [`Stage`](#illustration.cascade.Stage)

### illustration.cascade.metadata_stage(\*, keep=200, min_score=None, text_scorer=<function word_overlap>)

The query’s words against a result’s title, description and tags: free, and the widest cut.

* **Return type:**
  [`Stage`](#illustration.cascade.Stage)

### illustration.cascade.poster_stage(scorer=None, `*`, keep=60, min_score=None, cost=1.0, unscorable=-1.0)

`scorer` (the SigLIP reranker’s `(query, results) -> scores`) over each result’s poster frame.

`scorer=None` is the package’s own ([`illustration.reranking.default_scorer()`](illustration.reranking.html.md#illustration.reranking.default_scorer), the `[rerank]`
extra), built on first use. A result is shown to the scorer with its poster as the image it reads
(`thumbnail_url`); one with no poster and no thumbnail is not shown at all and scores `None`
(the scorer would otherwise fall back to the video file’s own URL). A score equal to
`unscorable` (what SigLIP gives an image it could not fetch) also counts as `None`.

* **Return type:**
  [`Stage`](#illustration.cascade.Stage)

### illustration.cascade.run_cascade(query, items, stages, `*`, budget=None, on_error='stop')

Run `stages` in order over `items`; each scores only what the previous kept.

The survivors come back in the order of the last stage that ran (best first, ties in the order the
stage before gave). A stage whose cost for its survivors would take the run past `budget` is not
run, nor any after it: the survivors of the stage before are returned and `stopped_by` names it. A
stage that keeps nothing ends the run (`"empty:<stage>"`). A stage that raises ends it too
(`"error:<stage>"`, with the message in `error`) unless `on_error="raise"`.

* **Return type:**
  [`CascadeResult`](#illustration.cascade.CascadeResult)[`T`]
