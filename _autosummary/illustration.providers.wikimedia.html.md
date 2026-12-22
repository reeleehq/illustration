# illustration.providers.wikimedia

Wikimedia Commons source — 140M+ free media, **no key**, deep file metadata.

Wikimedia Commons (the MediaWiki Action API at
`https://commons.wikimedia.org/w/api.php`) adds breadth and historical /
editorial / fine-art / scientific reference imagery to the no-key default set.
It uses a `generator=search` query feeding `prop=imageinfo` so each hit
carries the full image URL, a thumbnail, and `extmetadata` (license, license
URL, artist, attribution).

This adapter exercises the base’s general extension hooks (no per-provider hacks
in the façade): `fixed_params` (the constant `action=query` / `format`
/ `generator` / `gsrnamespace` / `prop` / `iiprop` params) and
`_page_params()` (Wikimedia paginates by `gsroffset`, not page number).

Quirks handled here: the response’s `query.pages` is a \*\*dict keyed by
pageid\*\* (sorted here by the search `index` to preserve relevance order);
licenses **vary per file** (so pair with the `license_allow` gate for
commercial use); the `Artist` field is **HTML** (stripped for `author`,
with the first `href` lifted into `author_url`); the File namespace includes
non-images (PDF/audio/video) which are dropped during normalization by MIME.

It supports **none** of the canonical search-time filters (orientation/size/
safe/license_type/color/content_type) — they degrade gracefully.

### Functions

| [`thumbnail_at_width`](#illustration.providers.wikimedia.thumbnail_at_width)(url, width, \*[, ...])   | Rewrite a Commons thumbnail URL to render at least `width` px wide.   |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|

### Classes

| [`WikimediaSource`](#illustration.providers.wikimedia.WikimediaSource)(\*[, session])      | Pure-search adapter for Wikimedia Commons (MediaWiki Action API).                                                                              |
|--------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| [`WikimediaVideoSource`](#illustration.providers.wikimedia.WikimediaVideoSource)(\*[, session]) | Wikimedia Commons **video** (`wikimedia_video`): the image source's search restricted to `filetype:video`, asking for `videoinfo` derivatives. |

### *class* illustration.providers.wikimedia.WikimediaSource(`*`, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for Wikimedia Commons (MediaWiki Action API).

#### api_user_agent *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= True*

Whether this API asks for (and its CORS preflight accepts) an
`Api-User-Agent` header. A browser cannot set `User-Agent`, and an
extra non-simple header makes it preflight, which a source that does not
list the header refuses; so the TS twin sends it to flagged sources only.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://commons.wikimedia.org/w/api.php'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'action': 'query', 'format': 'json', 'formatversion': '2', 'generator': 'search', 'gsrnamespace': '6', 'iiprop': 'url|extmetadata|size|mime|user', 'iiurlwidth': '320', 'origin': '\*', 'prop': 'imageinfo'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='wikimedia', description='140M+ free media files with deep per-file metadata; no key.', requires_key=False, homepage='https://commons.wikimedia.org', default_cacheable=True, license_note='Per-file license varies (CC/PD; some share-alike) — gate for commercial use.', rate_limit='etiquette-bound (descriptive User-Agent required)', tags=('open', 'historical', 'editorial', 'breadth', 'no-key'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 50*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'wikimedia'*

Registry key, e.g. `"openverse"`. Required.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'gsrsearch'*

Native name of the free-text query parameter.

### *class* illustration.providers.wikimedia.WikimediaVideoSource(`*`, session=None)

Bases: [`WikimediaSource`](#illustration.providers.wikimedia.WikimediaSource)

Wikimedia Commons **video** (`wikimedia_video`): the image source’s search
restricted to `filetype:video`, asking for `videoinfo` derivatives.

Shares the image source’s paging, query shapes (`Category:`, `File:`) and
metadata reading; only the filter, the extra `prop` and the result differ.
Commons serves WebM/Ogg only (no H.264), so each rendition records its
`mime_type` and codecs and a consumer is expected to transcode. `url` is the
original upload (the best quality); `renditions` lists the derivatives.
`has_audio` is read from the original’s own tracks (`_has_audio()`).

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'action': 'query', 'format': 'json', 'formatversion': '2', 'generator': 'search', 'gsrnamespace': '6', 'iiprop': 'url|extmetadata|size|mime|user|mediatype', 'iiurlwidth': '320', 'origin': '\*', 'prop': 'imageinfo|videoinfo', 'viprop': 'derivatives|metadata'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='wikimedia_video', description='Free video files from Wikimedia Commons (WebM/Ogg); no key.', requires_key=False, homepage='https://commons.wikimedia.org', default_cacheable=True, license_note='Per-file license varies (CC/PD; some share-alike) — gate for commercial use.', rate_limit='etiquette-bound (descriptive User-Agent required)', tags=('open', 'historical', 'editorial', 'archival', 'no-key'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 49*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'wikimedia_video'*

Registry key, e.g. `"openverse"`. Required.

### illustration.providers.wikimedia.thumbnail_at_width(url, width, `*`, original_width=None)

Rewrite a Commons thumbnail URL to render at least `width` px wide.

Fetching the 15 MB original just to downscale it is the slow path; the
thumbnail service is fast, but only at its standard widths
(`THUMBNAIL_STEPS`): any other width is rejected (HTTP 400/429), so
`width` is rounded **up** to the next step. When the original is narrower
than that step (the service also refuses an upscale), the original file’s
URL is returned for a web image, else the largest step it can serve: never
the small provider thumbnail, which a pipeline would silently upscale. Only
URLs already in `/thumb/` form on the upload host are touched (anything
else comes back unchanged).

```pycon
>>> u = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/320px-X.jpg"
>>> thumbnail_at_width(u, 1280)
'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1280px-X.jpg'
>>> thumbnail_at_width(u, 1600)  # not a standard width: rounded up
'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1920px-X.jpg'
>>> thumbnail_at_width(u, 1280, original_width=900)  # smaller original: the original
'https://upload.wikimedia.org/wikipedia/commons/a/ab/X.jpg'
>>> thumbnail_at_width("https://example.org/a.jpg", 1280)
'https://example.org/a.jpg'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)
