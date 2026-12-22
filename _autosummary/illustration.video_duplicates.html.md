# illustration.video_duplicates

Tell when two video hits are the same film, and where a clip sits in a longer one (#87, part of #37).

Image duplicates ([`illustration.duplicates`](illustration.duplicates.html.md#module-illustration.duplicates)) compare one picture with one picture. Two uploads of
a film share no single picture to compare: they differ in size, encoding, frame rate and length. What
they share is most of their pictures, **at the same distance from each other in time**. So:

1. each film is a few sampled frames, each with its time and its perceptual hash
   ([`illustration.sequence.phash()`](illustration.sequence.html.md#illustration.sequence.phash));
2. two frames match when their hashes are close, and [`find_clip()`](#illustration.video_duplicates.find_clip) looks for the one shift in time
   that lines up the most of them;
3. a clip is in a film when enough of its frames line up, and they show several different pictures.
   Two films are the same when each is in the other, from the start.

```pycon
>>> from illustration.video_duplicates import dedupe_videos
>>> from illustration import search
>>> clips = dedupe_videos(search("storm at sea", media="video", n=30))
```

**Why not vPDQ.** This is its method (hash sampled frames, count how many of one video’s are in the
other), with two changes: the package’s own hash, so there is no compiled dependency, and the times,
which vPDQ leaves out: they tell a film from another that merely shows the same things, and say *where*
the clip is. Hashing one picture per shot was the other candidate; a coarse sampling (a storyboard, a few
seeks) misses shots, and two samplings then name different ones.

**What a wrong answer costs** ([`ERROR_COSTS`](#illustration.video_duplicates.ERROR_COSTS), data): a *false match* drops a film the caller never
learns of; a *missed* one leaves two of the same in a list a person or a later step still sees. So a
match needs [`MIN_PICTURES`](#illustration.video_duplicates.MIN_PICTURES) different pictures, and more frames lined up than chance would give: a
frame that looks like the rest of the film too would line up anywhere.

**Measured** on six Commons films of 21 to 69 s (two volcanoes and two waterfalls among them), each
against a small, brighter, heavily compressed copy of itself and against the five others. Of 1.6 million
pairs of frames from different films none was within [`DFLT_MAX_DISTANCE`](#illustration.video_duplicates.DFLT_MAX_DISTANCE) bits; no film or excerpt was
taken for another, nor one part of a film for another part. A copy read at the same moments
([`DFLT_FRAMES`](#illustration.video_duplicates.DFLT_FRAMES) frames) was always recognised; with every moment moved at random by up to 0.4 s, 88
times in 100, by up to 1 s, 64. An excerpt of 8 s was found 66 times in 100 in a film sampled twice a second,
nearly always within 1 s of its place: nearly all the others show fewer than three different pictures.

**What it does not see.** Fixed-camera footage, unless something in it changes enough. A mirrored or heavily
cropped copy. One whose start was cut: by 1 s, three of the six films above were still recognised. A YouTube
storyboard against a file read by seeks: with a picture every five seconds two of the six, every ten one. A
film whose host stops half way (Commons limits bursts of reads): that one is warned of.

**What it may take for the same:** two edits that share most of their shots and are as long. And
[`find_clip()`](#illustration.video_duplicates.find_clip) can place a piece of one talk in **another talk by the same camera in the same room**: in
drawn talks with a speaker who fills a fifth of the width and walks about, 12 to 21 pieces of 100 up to
three minutes long, up to a third for some talks, fewer with a smaller speaker. Whole talks were never
taken for one another.

### Module Attributes

| [`ERROR_COSTS`](#illustration.video_duplicates.ERROR_COSTS)       | What each kind of wrong answer costs, relative (see the module docstring).   |
|--------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`DFLT_MAX_DISTANCE`](#illustration.video_duplicates.DFLT_MAX_DISTANCE) | Hashes at most this many bits apart (of 64) are one picture.                 |
| [`DFLT_MIN_COVERAGE`](#illustration.video_duplicates.DFLT_MIN_COVERAGE) | The share of a clip's frames that must line up in the film.                  |
| [`MIN_PICTURES`](#illustration.video_duplicates.MIN_PICTURES)      |                                                                              |
| [`DFLT_FRAMES`](#illustration.video_duplicates.DFLT_FRAMES)       | Frames read per search result.                                               |

### Functions

| [`dedupe_videos`](#illustration.video_duplicates.dedupe_videos)(results, \*[, strategy])         | `results` with copies of a film collapsed, order kept: [`illustration.dedupe()`](illustration.html.md#illustration.dedupe) for video.              |
|-------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`find_clip`](#illustration.video_duplicates.find_clip)(clip, film, \*[, max_distance, ...]) | Where `clip` is in `film`, or `None`: both as `(seconds, picture)` pairs.                                                                                                 |
| [`group_duplicate_videos`](#illustration.video_duplicates.group_duplicate_videos)(results, \*[, ...])     | Partition `results` into groups of the same film, as [`illustration.group_duplicates()`](illustration.html.md#illustration.group_duplicates) does. |
| [`timed_frames`](#illustration.video_duplicates.timed_frames)(result, \*[, n])                  | `n` frames of a search result with their times, read without downloading the film.                                                                                        |

### Classes

| [`ClipMatch`](#illustration.video_duplicates.ClipMatch)(span, offset, coverage)   | Where a clip was found in a film.   |
|--------------------------------------------------------------------------------------|-------------------------------------|

### *class* illustration.video_duplicates.ClipMatch(span, offset, coverage)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Where a clip was found in a film.

`span` is the part of the film it covers, from the first frame that matched to the last;
`offset` is what to add to a time in the clip to have it in the film; `coverage` is the share of
the clip’s frames that lined up.

### illustration.video_duplicates.DFLT_FRAMES *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 8*

Frames read per search result.

### illustration.video_duplicates.DFLT_MAX_DISTANCE *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 10*

Hashes at most this many bits apart (of 64) are one picture. Wider than for stills
([`illustration.sequence.DFLT_PHASH_THRESHOLD`](illustration.sequence.html.md#illustration.sequence.DFLT_PHASH_THRESHOLD)): two samplings of a film are a moment apart.

### illustration.video_duplicates.DFLT_MIN_COVERAGE *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.6*

The share of a clip’s frames that must line up in the film.

### illustration.video_duplicates.ERROR_COSTS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]* *= {'false_match': 5.0, 'missed_match': 1.0}*

What each kind of wrong answer costs, relative (see the module docstring).

### illustration.video_duplicates.MIN_PICTURES *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 3*

… and they must show at least this many different pictures. One view held for the whole film is no
evidence: another talk in the same room, or the next minute of the same one, lines up as well.

### illustration.video_duplicates.dedupe_videos(results, `*`, strategy='best', \*\*grouping)

`results` with copies of a film collapsed, order kept: [`illustration.dedupe()`](illustration.html.md#illustration.dedupe) for video.

`strategy` is one of [`illustration.duplicates.DUPLICATE_STRATEGIES`](illustration.duplicates.html.md#illustration.duplicates.DUPLICATE_STRATEGIES) (`"best"` keeps the
largest picture) or a callable; the rest goes to [`group_duplicate_videos()`](#illustration.video_duplicates.group_duplicate_videos).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`VideoResult`](illustration.schema.html.md#illustration.schema.VideoResult)]

### illustration.video_duplicates.find_clip(clip, film, `*`, max_distance=10, min_coverage=0.6)

Where `clip` is in `film`, or `None`: both as `(seconds, picture)` pairs.

Sample `film` densely enough for what moves in it: a frame of the clip can only match a picture
taken close to the same moment (two a second do for most footage;
[`illustration.frames_sources.file_sampler()`](illustration.frames_sources.html.md#illustration.frames_sources.file_sampler) samples a file), and evenly. The two need not be
sampled alike. A clip that shows fewer than [`MIN_PICTURES`](#illustration.video_duplicates.MIN_PICTURES) different pictures is not looked for.
`min_coverage` is the share of its frames that must line up: more when they also look like the rest
of the film.
Memory grows with both lengths: two hours sampled twice a second against itself takes a few GB, and
several times that where little moves.

```pycon
>>> from PIL import Image
>>> import numpy as np
>>> noise = np.random.default_rng(0).integers(0, 255, (20, 6, 6), dtype="uint8")
>>> film = [(float(t), Image.fromarray(n).resize((64, 64))) for t, n in enumerate(noise)]
>>> clip = [(t - 7.0, image) for t, image in film[7:12]]
>>> found = find_clip(clip, film)
>>> found.offset, (found.span.start, found.span.end), found.coverage
(7.0, (7.0, 11.0), 1.0)
>>> find_clip(film, clip) is None  # the film is not in the clip
True
```

* **Return type:**
  [`ClipMatch`](#illustration.video_duplicates.ClipMatch) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.video_duplicates.group_duplicate_videos(results, \*, frames_of=None, max_distance=10, min_coverage=0.6, quality=<function \_film_quality>, workers=None)

Partition `results` into groups of the same film, as [`illustration.group_duplicates()`](illustration.html.md#illustration.group_duplicates) does.

Groups come in the order their first member appears, members best first by `quality` (the larger
picture; a hit that states no size counts as the smallest). Every member matches every other. \*\*Only
films of about the same length are compared\*\*, and only those are read, so a list with no two alike
costs nothing. An excerpt is not the same film as the reel it is from ([`find_clip()`](#illustration.video_duplicates.find_clip) finds those),
nor are two `moment`s of one film.

`frames_of(result)` gives `(seconds, picture)` pairs (default: [`timed_frames()`](#illustration.video_duplicates.timed_frames)), for
`workers` results at once (default: one for your own, `illustration.keyframes.WORKERS` for the
package’s). A film that cannot be read, or not all of it, is warned of, as a copy of it may be
missed; when none could be read and a dependency is missing, that is raised.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`DuplicateGroup`](illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)]

### illustration.video_duplicates.timed_frames(result, `*`, n=8)

`n` frames of a search result with their times, read without downloading the film.

From a YouTube storyboard, or `ffmpeg` seeks into the smallest rendition
([`illustration.keyframes`](illustration.keyframes.html.md#module-illustration.keyframes)): not from a provider’s previews, which do not say when they are.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]
