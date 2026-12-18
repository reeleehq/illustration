# illustration.providers.nasa

NASA Image and Video Library source (`nasa_video`): keyless search, lazy renditions.

`GET https://images-api.nasa.gov/search?q=...&media_type=video` needs no key. A search
hit carries the title, description, centre, keywords, photographer and preview images but
**not** the playable files or the duration: those take one more call per chosen item
(`/asset/{nasa_id}` for the file list, the `metadata.json` it lists for the length), so
they live in [`NasaVideoSource.resolve()`](#illustration.providers.nasa.NasaVideoSource.resolve), called only for a shortlisted result. A
search result’s `url` is therefore its page (never a media link) until it is resolved.

Licence. NASA material is generally not copyrighted, but there is no per-item licence
field. Every hit is recorded as [`NASA_LICENSE`](#illustration.providers.nasa.NASA_LICENSE) (`PD-USGov`, shown as a US
Government work in the public domain) **with conditions the code cannot enforce**:
acknowledge NASA as the source, imply no NASA endorsement, do not use the NASA insignia
(logo, “meatball”, “worm”) without permission, and get permission to use an identifiable
person’s likeness commercially. A record that marks a third party (a `copyright` field or
a copyright line in the description) is recorded with **no** licence and not cacheable, so
it fails the gate. `PD-USGov` is deliberately not in the default licence allowlist: a
caller opts in with `license_allow`, and takes the conditions with it.

Terms (NASA Images and Media Usage Guidelines, as recorded in
`misc/docs/research/video_footage_sources.md`, read 2026-09-24; **not read live** when
this adapter was written, so re-read before relying on a clause).

### Module Attributes

| [`NASA_LICENSE`](#illustration.providers.nasa.NASA_LICENSE)   | The licence code a NASA-made item is recorded under (see the module docstring).   |
|-----------------------------------------------------------------|-----------------------------------------------------------------------------------|

### Classes

| [`NasaVideoSource`](#illustration.providers.nasa.NasaVideoSource)(\*[, session])   | Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).   |
|-----------------------------------------------------------------------------------|------------------------------------------------------------------------------------|

### illustration.providers.nasa.NASA_LICENSE *= 'PD-USGov'*

The licence code a NASA-made item is recorded under (see the module docstring).

### *class* illustration.providers.nasa.NasaVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://images-api.nasa.gov/search'*

Search endpoint URL. Required.

#### extra_hosts *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)* *= frozenset({'images-assets.nasa.gov'})*

Other hosts of the SAME API this source may call through `_get(url=...)` (a
lookup that lives on a sibling host, e.g. an asset store). Empty by default: a
request goes only to [`endpoint`](#illustration.providers.nasa.NasaVideoSource.endpoint)’s host, because the key rides on it. Set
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
