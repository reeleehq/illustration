# illustration.providers

Built-in provider sources, registered on import.

Importing [`illustration`](illustration.html.md#module-illustration) imports this package, which instantiates and
registers each built-in [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource). A
third-party provider registers itself the same way:
`illustration.register_source(MySource())`.

(This subpackage is named `providers` rather than `sources` so it does not
shadow the public `illustration.sources` registry view.)

### Classes

| [`EuropeanaVideoSource`](#illustration.providers.EuropeanaVideoSource)(\*[, session])   | Pure-search adapter for Europeana's video records (`europeana_video`).                                                                         |
|----------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| [`OpenverseSource`](#illustration.providers.OpenverseSource)(\*[, session])        | Pure-search adapter for the Openverse image API (anonymous tier).                                                                              |
| [`PexelsSource`](#illustration.providers.PexelsSource)(\*[, session])           | Pure-search adapter for the Pexels photo API.                                                                                                  |
| [`PexelsVideoSource`](#illustration.providers.PexelsVideoSource)(\*[, session])      | Pure-search adapter for the Pexels video API (`pexels_video`).                                                                                 |
| [`PixabaySource`](#illustration.providers.PixabaySource)(\*[, session])          | Pure-search adapter for the Pixabay image API.                                                                                                 |
| [`WikimediaSource`](#illustration.providers.WikimediaSource)(\*[, session])        | Pure-search adapter for Wikimedia Commons (MediaWiki Action API).                                                                              |
| [`WikimediaVideoSource`](#illustration.providers.WikimediaVideoSource)(\*[, session])   | Wikimedia Commons **video** (`wikimedia_video`): the image source's search restricted to `filetype:video`, asking for `videoinfo` derivatives. |

### *class* illustration.providers.EuropeanaVideoSource(, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for Europeana’s video records (`europeana_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.europeana.eu/record/v2/search.json'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'media': 'true', 'profile': 'standard', 'qf': ['TYPE:VIDEO'], 'reusability': 'open'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='europeana_video', description='European archival and cultural video; per-record CC or rights-statement URIs.', requires_key=True, homepage='https://www.europeana.eu', default_cacheable=False, license_note='Per-record rights URI (CC / rightsstatements.org): gate with license_allow.', rate_limit='no throttling, but pauses between calls are requested', tags=('archival', 'heritage', 'editorial', 'keyed', 'rights-uris'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'europeana_video'*

Registry key, e.g. `"openverse"`. Required.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'query'*

Native name of the free-text query parameter.

#### resolve(result)

Add the duration and the renditions the record’s `webResources` list.

One call to the record endpoint (`wskey` as for search). A result that is
not a video, or a record with no matching web resource, is returned as it is.

* **Return type:**
  [`MediaResult`](illustration.schema.html.md#illustration.schema.MediaResult)

### *class* illustration.providers.OpenverseSource(, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Openverse image API (anonymous tier).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.openverse.org/v1/images/'*

Search endpoint URL. Required.

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='openverse', description='800M+ CC / public-domain images aggregated from 50+ sources.', requires_key=False, homepage='https://openverse.org', default_cacheable=True, license_note='Per-result CC/PD license; preserve attribution for BY-family.', rate_limit='anonymous: 20/min, 200/day', tags=('open', 'cc', 'public-domain', 'breadth'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 20*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'openverse'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': {'choices': {'illustration', 'photo'}, 'coerce': <function OpenverseSource.<lambda>>, 'name': 'category'}, 'license_type': 'license_type', 'orientation': {'coerce': <function OpenverseSource.<lambda>>, 'name': 'aspect_ratio'}, 'safe': {'coerce': <function OpenverseSource.<lambda>>, 'name': 'mature'}, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page_size'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

### *class* illustration.providers.PexelsSource(, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Pexels photo API.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.pexels.com/v1/search'*

Search endpoint URL. Required.

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pexels', description='Curated high-quality stock photos under the Pexels License.', requires_key=True, homepage='https://www.pexels.com', default_cacheable=True, license_note='Single Pexels License (commercial OK); credit photographer + backlink.', rate_limit='200/hour, 20,000/month', tags=('stock', 'photos', 'keyed'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 80*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pexels'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': 'color', 'content_type': None, 'license_type': None, 'orientation': {'choices': {'landscape', 'portrait', 'square'}, 'name': 'orientation'}, 'safe': None, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'per_page'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'query'*

Native name of the free-text query parameter.

### *class* illustration.providers.PexelsVideoSource(, session=None)

Bases: [`PexelsSource`](illustration.providers.pexels.html.md#illustration.providers.pexels.PexelsSource)

Pure-search adapter for the Pexels video API (`pexels_video`).

The photo source’s auth (raw `Authorization` key, the same `PEXELS_API_KEY`),
paging and licence; its own endpoint and result. There is no duration filter on
this endpoint (only on the popular one), so `min_duration` / `max_duration`
are the façade’s post-filter. `has_audio` is not in the API and stays `None`.
The file links are signed player URLs: each rendition records no expiry, and a
link is never an identity (the video’s `id` is).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.pexels.com/v1/videos/search'*

Search endpoint URL. Required.

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pexels_video', description='Curated stock video under the Pexels License.', requires_key=True, homepage='https://www.pexels.com/videos/', default_cacheable=True, license_note='Single Pexels License (commercial OK); credit the videographer + backlink.', rate_limit='200/hour, 20,000/month', tags=('stock', 'video', 'keyed'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pexels_video'*

Registry key, e.g. `"openverse"`. Required.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': {'choices': {'landscape', 'portrait', 'square'}, 'name': 'orientation'}, 'safe': None, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

### *class* illustration.providers.PixabaySource(, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Pixabay image API.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://pixabay.com/api/'*

Search endpoint URL. Required.

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pixabay', description='Free commercial-use images; license permits caching + self-hosting.', requires_key=True, homepage='https://pixabay.com', default_cacheable=True, license_note='Single Pixabay Content License; download-to-own-server (no hotlink).', rate_limit='100/60s (raisable); responses must be cached 24h', tags=('stock', 'free-commercial', 'keyed', 'cacheable'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 200*

Hard cap on results per page this provider allows.

#### min_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 3*

Floor on results per page this provider allows. Default 1 (no floor);
raise it for a provider that *rejects* a small page (Pixabay’s documented
minimum is 3), so `search(q, n=1)` asks for a page the API accepts and
the extra rows are trimmed by the `n` slice rather than 400-ing.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pixabay'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': 'colors', 'content_type': {'choices': {'illustration', 'photo', 'vector'}, 'name': 'image_type'}, 'license_type': None, 'orientation': {'choices': {'landscape', 'portrait', 'square'}, 'coerce': <function PixabaySource.<lambda>>, 'name': 'orientation'}, 'safe': {'coerce': <function PixabaySource.<lambda>>, 'name': 'safesearch'}, 'size': {'choices': {'large', 'medium', 'small'}, 'coerce': <function PixabaySource.<lambda>>, 'name': 'min_width'}}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'per_page'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

### *class* illustration.providers.WikimediaSource(, session=None)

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

### *class* illustration.providers.WikimediaVideoSource(, session=None)

Bases: [`WikimediaSource`](illustration.providers.wikimedia.html.md#illustration.providers.wikimedia.WikimediaSource)

Wikimedia Commons **video** (`wikimedia_video`): the image source’s search
restricted to `filetype:video`, asking for `videoinfo` derivatives.

Shares the image source’s paging, query shapes (`Category:`, `File:`) and
metadata reading; only the filter, the extra `prop` and the result differ.
Commons serves WebM/Ogg only (no H.264), so each rendition records its
`mime_type` and codecs and a consumer is expected to transcode. `url` is the
original upload (the best quality); `renditions` lists the derivatives.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'action': 'query', 'format': 'json', 'formatversion': '2', 'generator': 'search', 'gsrnamespace': '6', 'iiprop': 'url|extmetadata|size|mime|user|mediatype', 'iiurlwidth': '320', 'origin': '\*', 'prop': 'imageinfo|videoinfo', 'viprop': 'derivatives'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='wikimedia_video', description='Free video files from Wikimedia Commons (WebM/Ogg); no key.', requires_key=False, homepage='https://commons.wikimedia.org', default_cacheable=True, license_note='Per-file license varies (CC/PD; some share-alike) — gate for commercial use.', rate_limit='etiquette-bound (descriptive User-Agent required)', tags=('open', 'historical', 'editorial', 'archival', 'no-key'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'wikimedia_video'*

Registry key, e.g. `"openverse"`. Required.

### Modules

| [`europeana`](illustration.providers.europeana.html.md#module-illustration.providers.europeana)   | Europeana video source — archival and cultural footage, **API key required**.    |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`openverse`](illustration.providers.openverse.html.md#module-illustration.providers.openverse)   | Openverse source — 800M+ openly-licensed / public-domain images, **no key**.     |
| [`pexels`](illustration.providers.pexels.html.md#module-illustration.providers.pexels)         | Pexels source — high-quality stock photos, **API key required**.                 |
| [`pixabay`](illustration.providers.pixabay.html.md#module-illustration.providers.pixabay)       | Pixabay source — free commercial-use images, **API key required (query param)**. |
| [`wikimedia`](illustration.providers.wikimedia.html.md#module-illustration.providers.wikimedia)   | Wikimedia Commons source — 140M+ free media, **no key**, deep file metadata.     |
