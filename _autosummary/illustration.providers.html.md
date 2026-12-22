# illustration.providers

Built-in provider sources, registered on import.

Importing [`illustration`](illustration.html.md#module-illustration) imports this package, which instantiates and
registers each built-in [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource). A
third-party provider registers itself the same way:
`illustration.register_source(MySource())`.

(This subpackage is named `providers` rather than `sources` so it does not
shadow the public `illustration.sources` registry view.)

### Classes

| [`EuropeanaVideoSource`](#illustration.providers.EuropeanaVideoSource)(\*[, session])            | Pure-search adapter for Europeana's video records (`europeana_video`).                                                                         |
|-------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| [`InternetArchiveVideoSource`](#illustration.providers.InternetArchiveVideoSource)(\*[, session, ...]) | Search adapter for the Internet Archive's licensed movies (`internet_archive_video`).                                                          |
| [`LocVideoSource`](#illustration.providers.LocVideoSource)(\*[, session])                  | Search adapter for the National Screening Room (`loc_video`).                                                                                  |
| [`NasaVideoSource`](#illustration.providers.NasaVideoSource)(\*[, session])                 | Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).                                                               |
| [`OpenverseSource`](#illustration.providers.OpenverseSource)(\*[, session])                 | Pure-search adapter for the Openverse image API (anonymous tier).                                                                              |
| [`PexelsSource`](#illustration.providers.PexelsSource)(\*[, session])                    | Pure-search adapter for the Pexels photo API.                                                                                                  |
| [`PexelsVideoSource`](#illustration.providers.PexelsVideoSource)(\*[, session])               | Pure-search adapter for the Pexels video API (`pexels_video`).                                                                                 |
| [`PixabaySource`](#illustration.providers.PixabaySource)(\*[, session])                   | Pure-search adapter for the Pixabay image API.                                                                                                 |
| [`PixabayVideoSource`](#illustration.providers.PixabayVideoSource)(\*[, session])              | Pure-search adapter for the Pixabay video API (`pixabay_video`).                                                                               |
| [`WikimediaSource`](#illustration.providers.WikimediaSource)(\*[, session])                 | Pure-search adapter for Wikimedia Commons (MediaWiki Action API).                                                                              |
| [`WikimediaVideoSource`](#illustration.providers.WikimediaVideoSource)(\*[, session])            | Wikimedia Commons **video** (`wikimedia_video`): the image source's search restricted to `filetype:video`, asking for `videoinfo` derivatives. |

### *class* illustration.providers.EuropeanaVideoSource(`*`, session=None)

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

### *class* illustration.providers.InternetArchiveVideoSource(`*`, session=None, require_license=True)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the Internet Archive’s licensed movies (`internet_archive_video`).

`require_license` (default `True`) skips an item whose `licenseurl` is not one
accepted Creative Commons / public-domain URL; `False` keeps it with no licence.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://archive.org/advancedsearch.php'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'fl[]': ['identifier', 'title', 'description', 'creator', 'licenseurl', 'subject', 'date'], 'output': 'json'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='internet_archive_video', description='Internet Archive movies with a Creative Commons or public-domain licence URL.', requires_key=False, homepage='https://archive.org/details/movies', default_cacheable=True, license_note="Per-item licenseurl, the uploader's unverified claim: only CC licences and public-domain tools are kept. Terms speak of research use; read the item page.", rate_limit='undocumented (anonymous); heavy use may be throttled', tags=('archival', 'keyless', 'lazy-resolve', 'uploader-licensed'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'internet_archive_video'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': None, 'size': None}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'rows'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

#### resolve(result)

Add the playable files (and length and frame size) of one item, and re-read its
licence from the item’s own metadata.

One keyless call (`/metadata/{identifier}`). `url` becomes the best MP4 of the
item’s first video (`_playable()`). The licence is the metadata’s
`licenseurl` read as in search: when it no longer names an accepted licence the
hit keeps no licence (and is not cacheable). A result that is not a video of this
source, or whose id is not an Archive identifier, is returned as it is; an item
with no MP4 keeps its page as `url`.

* **Return type:**
  [`MediaResult`](illustration.schema.html.md#illustration.schema.MediaResult)

### *class* illustration.providers.LocVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the National Screening Room (`loc_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://www.loc.gov/collections/national-screening-room/'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'at': 'results,pagination', 'fo': 'json'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='loc_video', description='Library of Congress National Screening Room: historical film.', requires_key=False, homepage='https://www.loc.gov/collections/national-screening-room/', default_cacheable=False, license_note='No per-item licence: mostly free of known restrictions, but rights assessment is yours. Credit the Library of Congress.', rate_limit='20 requests/minute, one-hour block beyond it', tags=('archival', 'history', 'keyless'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### min_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 25*

Floor on results per page this provider allows. Default 1 (no floor);
raise it for a provider that *rejects* a small page (Pixabay’s documented
minimum is 3), so `search(q, n=1)` asks for a page the API accepts and
the extra rows are trimmed by the `n` slice rather than 400-ing.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'loc_video'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'sp'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': None, 'size': None}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'c'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

### *class* illustration.providers.NasaVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://images-api.nasa.gov/search'*

Search endpoint URL. Required.

#### extra_hosts *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)* *= frozenset({'images-assets.nasa.gov'})*

Other hosts of the SAME API this source may call through `_get(url=...)` (a
lookup that lives on a sibling host, e.g. an asset store). Empty by default: a
request goes only to [`endpoint`](#illustration.providers.NasaVideoSource.endpoint)’s host, because the key rides on it. Set
it only for a source that sends no key (or whose key is valid on those hosts).

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'media_type': 'video'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='nasa_video', description="NASA's video library: space and aeronautics, public domain with conditions.", requires_key=False, homepage='https://images.nasa.gov', default_cacheable=True, license_note='US Government work (generally not copyrighted): acknowledge NASA, imply no endorsement, no NASA insignia, permission for identifiable people (commercial).', rate_limit='undocumented (anonymous); deep paging stops at 10,000 results', tags=('archival', 'space', 'public-domain', 'keyless', 'lazy-resolve'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'nasa_video'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': None, 'size': None}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page_size'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

#### resolve(result)

Add the renditions (and the length, when the metadata gives it) of one item.

Two keyless calls: the asset list (`/asset/{nasa_id}`), then the
`metadata.json` it names for the duration and frame size. `url` becomes the
best progressive file. A result that is not a video of this source, or whose id
is not a NASA id, is returned as it is; an item with no `.mp4` is too.

* **Return type:**
  [`MediaResult`](illustration.schema.html.md#illustration.schema.MediaResult)

### *class* illustration.providers.OpenverseSource(`*`, session=None)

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

### *class* illustration.providers.PexelsSource(`*`, session=None)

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

### *class* illustration.providers.PexelsVideoSource(`*`, session=None)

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

### *class* illustration.providers.PixabaySource(`*`, session=None)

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

### *class* illustration.providers.PixabayVideoSource(`*`, session=None)

Bases: [`PixabaySource`](illustration.providers.pixabay.html.md#illustration.providers.pixabay.PixabaySource)

Pure-search adapter for the Pixabay video API (`pixabay_video`).

The image source’s auth (the `key=` query param, the same `PIXABAY_API_KEY`),
paging (3-200 per page) and licence; its own endpoint and result. The API has no
orientation, colour or duration filter (`min_duration` / `max_duration` are the
façade’s post-filter) and no fps or audio flag (both stay `None`). `size` maps to
`min_width`, `safe` to `safesearch`. A hit lists its four fixed renditions
(`large` / `medium` / `small` / `tiny`, kept as the quality label).

Terms this follows (Pixabay API documentation and Content License, as recorded in
`misc/docs/research/video_footage_sources.md`, read 2026-09-24; **not read live**
when this adapter was written, so re-read before relying on a clause):

- requests must be cached for 24 hours, and the source of the media shown to users;
- unlike images, videos “may be embedded directly in your applications”;
- no systematic mass downloads;
- the licence allows commercial use without attribution, but not standalone
  redistribution of unaltered content, trademarked content on merchandise, or the
  misleading or immoral use of recognisable people; the terms warn that identifiable
  people, logos and “audio or video samples” may need third-party consent.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://pixabay.com/api/videos/'*

Search endpoint URL. Required.

#### info *: [SourceInfo](illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pixabay_video', description='Free commercial-use stock video under the Pixabay Content License.', requires_key=True, homepage='https://pixabay.com/videos/', default_cacheable=True, license_note='Single Pixabay Content License (commercial OK, no attribution required); show the source.', rate_limit='100/60s (raisable); responses must be cached 24h', tags=('stock', 'video', 'free-commercial', 'keyed', 'cacheable'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pixabay_video'*

Registry key, e.g. `"openverse"`. Required.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': {'coerce': <function PixabayVideoSource.<lambda>>, 'name': 'safesearch'}, 'size': {'choices': {'large', 'medium', 'small'}, 'coerce': <function PixabayVideoSource.<lambda>>, 'name': 'min_width'}}*

Canonical→native parameter spec (see [`illustration.translation`](illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

### *class* illustration.providers.WikimediaSource(`*`, session=None)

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

### *class* illustration.providers.WikimediaVideoSource(`*`, session=None)

Bases: [`WikimediaSource`](illustration.providers.wikimedia.html.md#illustration.providers.wikimedia.WikimediaSource)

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

### Modules

| [`europeana`](illustration.providers.europeana.html.md#module-illustration.providers.europeana)               | Europeana video source — archival and cultural footage, **API key required**.           |
|------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| [`internet_archive`](illustration.providers.internet_archive.html.md#module-illustration.providers.internet_archive) | Internet Archive source (`internet_archive_video`): keyless, licensed movies only.      |
| [`loc`](illustration.providers.loc.html.md#module-illustration.providers.loc)                           | Library of Congress National Screening Room source (`loc_video`): keyless film history. |
| [`nasa`](illustration.providers.nasa.html.md#module-illustration.providers.nasa)                         | NASA Image and Video Library source (`nasa_video`): keyless search, lazy renditions.    |
| [`openverse`](illustration.providers.openverse.html.md#module-illustration.providers.openverse)               | Openverse source — 800M+ openly-licensed / public-domain images, **no key**.            |
| [`pexels`](illustration.providers.pexels.html.md#module-illustration.providers.pexels)                     | Pexels source — high-quality stock photos, **API key required**.                        |
| [`pixabay`](illustration.providers.pixabay.html.md#module-illustration.providers.pixabay)                   | Pixabay source — free commercial-use images, **API key required (query param)**.        |
| [`wikimedia`](illustration.providers.wikimedia.html.md#module-illustration.providers.wikimedia)               | Wikimedia Commons source — 140M+ free media, **no key**, deep file metadata.            |
