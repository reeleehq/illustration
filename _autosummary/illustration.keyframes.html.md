# illustration.keyframes

A few frames of a video hit, without downloading the video (#85, part of #37).

The keyframe stage of [`illustration.cascade`](illustration.cascade.html.md#module-illustration.cascade) needs pictures of what a clip shows. A search result
already says where some are, so [`keyframes_of()`](#illustration.keyframes.keyframes_of) takes the cheapest source that has any:

1. [`preview_images()`](#illustration.keyframes.preview_images): the preview pictures the provider returned (Pexels): a few small images;
2. [`storyboard_frames()`](#illustration.keyframes.storyboard_frames): YouTube’s seek-bar thumbnails ([`illustration.frames`](illustration.frames.html.md#module-illustration.frames), the
   `[frames]` extra);
3. [`rendition_frames()`](#illustration.keyframes.rendition_frames): `ffmpeg` seeks into the **smallest rendition** big enough to read. Over
   HTTP a seek asks for the bytes around one moment, so an hour-long reel costs a few of its seconds.
   A hit that is only a page (NASA, the Internet Archive) is completed first, with
   [`illustration.resolve()`](illustration.html.md#illustration.resolve): one or two more requests.

The frames sit in the middle of equal parts of the clip ([`frame_times()`](#illustration.keyframes.frame_times)), never on its first
picture, which is often black. A clip that carries a `moment` is
sampled inside that span (so not from its previews, which do not say when they are). [`frame_scorer()`](#illustration.keyframes.frame_scorer) scores them against the query with the package’s SigLIP
embedder. Both are the defaults of [`illustration.cascade.keyframe_stage()`](illustration.cascade.html.md#illustration.cascade.keyframe_stage), so the cheap part of the
cascade runs end to end on a search’s results:

```pycon
>>> from illustration import search
>>> from illustration.cascade import keyframe_stage, metadata_stage, poster_stage, run_cascade
>>> clips = search("storm at sea", media="video", n=50)
>>> stages = [metadata_stage(), poster_stage(), keyframe_stage()]
>>> run_cascade("storm at sea", clips, stages).ranked[0].item.url
```

**Time.** A read of the video is given up after `READ_TIMEOUT` seconds, and a preview when nothing
has come for as long; neither source starts another once it has spent that on the clip. So a clip whose host
never answers costs that long once, twice when it has previews. Looking up a page-only hit comes on top, and
a storyboard takes the time `yb` takes. Video files are read `HOST_CLIPS` clips per host at a time,
and a read the host refuses is asked again after `BACKOFF_S`, at most `MAX_WAIT_S` of waiting
per clip. So 60 clips of one host that never answers take about eight minutes, and clips waiting for that
host hold up the `WORKERS` that would read others.

**Seams.** `sources=` is the list tried in order, each `(result, n) -> [Keyframe]`: add one, drop one,
or bind another `grab` or `sampler` with `functools.partial`. The frames are looked at and thrown
away, never stored, so nothing here depends on a clip’s `cacheable`.

### Module Attributes

| [`DFLT_FRAMES`](#illustration.keyframes.DFLT_FRAMES)   | Frames looked at per clip.              |
|----------------------------------------------------------------|-----------------------------------------|
| [`DFLT_SOURCES`](#illustration.keyframes.DFLT_SOURCES)  | Where frames come from, cheapest first. |

### Functions

| [`ffmpeg_frame`](#illustration.keyframes.ffmpeg_frame)(url, t, \*[, timeout])          | The picture `t` seconds into the video at `url`, or `None` when it ends before that.                    |
|-----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| [`frame_scorer`](#illustration.keyframes.frame_scorer)([embedder])                     | `(query, keyframes) -> scores`: the cosine of the query and each picture.                               |
| [`frame_times`](#illustration.keyframes.frame_times)(duration, n, \*[, start])        | The middles of `n` equal parts of `duration` seconds, counted from `start`.                             |
| [`keyframes_of`](#illustration.keyframes.keyframes_of)(result, \*[, n, sources])       | At most `n` frames of `result`, from the first of `sources` that has any.                               |
| [`preview_images`](#illustration.keyframes.preview_images)(result, n, \*[, fetch])       | The preview pictures the provider returned with the result (`preview_frames`), `n` at most.             |
| [`rendition_frames`](#illustration.keyframes.rendition_frames)(result, n, \*[, grab, ...]) | `n` frames read out of the smallest rendition.                                                          |
| [`smallest_rendition`](#illustration.keyframes.smallest_rendition)(result, \*[, min_side])   | The URL of the smallest encoding whose short side is at least `min_side`; `None` when there is no file. |
| [`storyboard_frames`](#illustration.keyframes.storyboard_frames)(result, n, \*[, sampler])  | `n` frames of a YouTube video's storyboard; none for a video that is not on YouTube.                    |

### Classes

| [`Keyframe`](#illustration.keyframes.Keyframe)(image[, t])   | One picture of a clip; `t` is its time in seconds, when the source says.   |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------|

### Exceptions

| [`KeyframeDependencyError`](#illustration.keyframes.KeyframeDependencyError)   | `ffmpeg` is not installed.   |
|----------------------------------------------------------------------------|------------------------------|

### illustration.keyframes.DFLT_FRAMES *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 4*

Frames looked at per clip. Each is one more image to fetch and embed; too few miss a scene.

### illustration.keyframes.DFLT_SOURCES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[VideoResult](illustration.schema.html.md#illustration.schema.VideoResult), [int](https://docs.python.org/3/builtins/functions.html#int)], [Sequence](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[Keyframe](#illustration.keyframes.Keyframe)]], ...]* *= (<function preview_images>, <function storyboard_frames>, <function rendition_frames>)*

Where frames come from, cheapest first.

### *class* illustration.keyframes.Keyframe(image, t=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One picture of a clip; `t` is its time in seconds, when the source says.

### *exception* illustration.keyframes.KeyframeDependencyError

Bases: [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

`ffmpeg` is not installed. An `ImportError`, so the cascade reports it instead of dropping every clip.

### illustration.keyframes.ffmpeg_frame(url, t, `*`, timeout=15.0)

The picture `t` seconds into the video at `url`, or `None` when it ends before that.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.keyframes.frame_scorer(embedder=None)

`(query, keyframes) -> scores`: the cosine of the query and each picture.

`embedder` is what [`illustration.frames`](illustration.frames.html.md#module-illustration.frames) takes: `embed_text(text)` and
`embed_pil_images(images)`, unit vectors both. Default: the package’s SigLIP (the `[rerank]`
extra), built on first use.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`Keyframe`](#illustration.keyframes.Keyframe)]], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### illustration.keyframes.frame_times(duration, n, `*`, start=0.0)

The middles of `n` equal parts of `duration` seconds, counted from `start`.

```pycon
>>> frame_times(8.0, 4), frame_times(2.0, 1, start=10.0)
([1.0, 3.0, 5.0, 7.0], [11.0])
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### illustration.keyframes.keyframes_of(result, \*, n=4, sources=(<function preview_images>, <function storyboard_frames>, <function rendition_frames>))

At most `n` frames of `result`, from the first of `sources` that has any.

A source that cannot be read gives way to the next one, and when none has a frame the failure is
raised: a missing dependency before an outage, since it is the one to act on.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](#illustration.keyframes.Keyframe)]

### illustration.keyframes.preview_images(result, n, `*`, fetch=None)

The preview pictures the provider returned with the result (`preview_frames`), `n` at most.

None for a clip with a `moment`: a preview does not say when it is.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](#illustration.keyframes.Keyframe)]

### illustration.keyframes.rendition_frames(result, n, \*, grab=None, read_film=None, probe=<function \_probed_duration>, complete=<function \_completed>)

`n` frames read out of the smallest rendition.

`read_film(url, times)` reads them all at once, and is asked for a short span of a small encoding
(`ONE_RUN_MAX_S`, `ONE_RUN_MAX_SIDE`); `grab(url, t)` returns the picture at `t` or
`None`, one seek each. A `grab` of your own is the only reader unless `read_film` is given too.
A result with no file, or with one address
that may be a player’s page, is given to `complete` first, which looks its files up. A clip whose
result has no `duration_s` is probed for it; one that does not say gives its first picture. A read that fails ends the clip,
with the frames it already gave; a file that gives none is left for the next smallest encoding.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](#illustration.keyframes.Keyframe)]

### illustration.keyframes.smallest_rendition(result, `*`, min_side=224)

The URL of the smallest encoding whose short side is at least `min_side`; `None` when there is no file.

When all are smaller, the biggest. Among encodings that do not say it, the one of fewest bytes, else
the last listed, since most providers list the best first; either is chosen over one known to be
larger than `LARGE_SIDE`. `result.url` is used when there is no other, unless it is only the clip’s page.

```pycon
>>> heights = [1080, 120, 360]
>>> clip = VideoResult(id="1", provider="p", url="https://e.org/full.webm",
...     renditions=[Rendition(url=f"https://e.org/{h}.webm", height=h) for h in heights])
>>> smallest_rendition(clip), smallest_rendition(clip, min_side=2000)
('https://e.org/360.webm', 'https://e.org/1080.webm')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.keyframes.storyboard_frames(result, n, `*`, sampler=None)

`n` frames of a YouTube video’s storyboard; none for a video that is not on YouTube.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](#illustration.keyframes.Keyframe)]
