# illustration.providers.internet_archive

Internet Archive source (`internet_archive_video`): keyless, licensed movies only.

`GET https://archive.org/advancedsearch.php?q=...&output=json` needs no key. A search
hit carries the identifier, title, description, creator, subjects and the item’s
`licenseurl`, but **not** its files: those take one more call
(`/metadata/{identifier}`), so they live in
[`InternetArchiveVideoSource.resolve()`](#illustration.providers.internet_archive.InternetArchiveVideoSource.resolve), called only for a shortlisted result. A search
result’s `url` is therefore its details page (never a media link) until it is resolved.

**Licence: fails closed.** Rights sit per item in the `licenseurl` field, which most
items do not have. An item is kept only when that field is **one** Creative Commons
licence or public-domain tool URL that [`illustration.licensing.license_from_url()`](illustration.licensing.html.md#illustration.licensing.license_from_url)
reads (`/licenses/by-sa/4.0/`, `/publicdomain/mark/1.0/`, `/publicdomain/zero/1.0/`,
with or without `www`, `https`, a jurisdiction port or a trailing slash). It is
recorded under the code that URL names, `nc` and `nd` included, so the licence gate
does with it what it does with any other source’s (the default allowlist drops NC and ND).
No `licenseurl`, two different ones, a URL that is not a CC licence or tool (a
rights statement, a bare `/licenses/publicdomain/` with no version, any other page),
or rights in free text only: the item is skipped. `require_license=False` keeps such
items instead, with `license=None` and `cacheable=False`, so they fail the gate.

The search asks for `mediatype:movies AND licenseurl:*` to spare the skipped items, but
each item is still checked, and [`resolve()`](#illustration.providers.internet_archive.InternetArchiveVideoSource.resolve) re-reads the
licence from the item’s own metadata (the hit takes that one, or none).

`licenseurl` is the **uploader’s** claim, which the Archive does not verify: a 1940s
feature film marked with the Public Domain Mark may or may not be. The terms of use also
speak of scholarship and research use; both are why this is not a default video source
(name it, `source="internet_archive_video"`) and why a caller should read the item’s
page (`source_page_url`) before publishing a hit.

### Module Attributes

| [`IA_LICENSE_CODES`](#illustration.providers.internet_archive.IA_LICENSE_CODES)   | The canonical codes ([`normalize_license()`](illustration.licensing.html.md#illustration.licensing.normalize_license)) an item may carry: the six Creative Commons licences and the two public-domain tools.   |
|---------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Classes

| [`InternetArchiveVideoSource`](#illustration.providers.internet_archive.InternetArchiveVideoSource)(\*[, session, ...])   | Search adapter for the Internet Archive's licensed movies (`internet_archive_video`).   |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|

### illustration.providers.internet_archive.IA_LICENSE_CODES *= frozenset({'by', 'by-nc', 'by-nc-nd', 'by-nc-sa', 'by-nd', 'by-sa', 'cc0', 'pdm'})*

The canonical codes ([`normalize_license()`](illustration.licensing.html.md#illustration.licensing.normalize_license)) an item may
carry: the six Creative Commons licences and the two public-domain tools.

### *class* illustration.providers.internet_archive.InternetArchiveVideoSource(`*`, session=None, require_license=True)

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
