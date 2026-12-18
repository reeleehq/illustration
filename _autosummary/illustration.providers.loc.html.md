# illustration.providers.loc

Library of Congress National Screening Room source (`loc_video`): keyless film history.

`GET https://www.loc.gov/collections/national-screening-room/?fo=json&q=...` needs no
key, and one search response already carries each film’s progressive MP4, its length,
frame size and poster, so there is no second call and no `resolve`.

**Licence: none is recorded.** The collection has one blanket rights statement, not a
licence per item: the Library “is not aware of any U.S. copyright or other restrictions in
the vast majority” of these films, some are available by special permission for
educational use only, and “rights assessment is your responsibility”. So every hit has
`license=None` and `cacheable=False`: it fails a licence gate (`license_allow`), and
a caller who wants one reads the item’s page (`source_page_url`) first. For the same
reason it is not one of the default video sources: name it, `source="loc_video"`.

Operations (`misc/docs/research/video_footage_sources.md` §5.3): 20 requests a minute,
with an hour’s block beyond it, and some hosts are refused with a Cloudflare challenge
(a [`ProviderError`](illustration.errors.html.md#illustration.errors.ProviderError) here). The response shape was checked
against a live call on 2026-12-08.

### Classes

| [`LocVideoSource`](#illustration.providers.loc.LocVideoSource)(\*[, session])   | Search adapter for the National Screening Room (`loc_video`).   |
|----------------------------------------------------------------------------------|-----------------------------------------------------------------|

### *class* illustration.providers.loc.LocVideoSource(`*`, session=None)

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
