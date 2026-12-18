# illustration.providers.europeana

Europeana video source — archival and cultural footage, **API key required**.

Europeana (`https://api.europeana.eu/record/v2/search.json`) aggregates European
heritage collections (newsreels, broadcast archives; Open Beelden and EUscreen among
them) and is the free source with the cleanest machine-readable rights: every record
carries a `rights` **URI**, a Creative Commons licence or a rightsstatements.org
statement. [`illustration.licensing.license_from_url()`](illustration.licensing.html.md#illustration.licensing.license_from_url) folds the first onto the
package’s one licence vocabulary; a rights statement (`InC`, `NoC-NC`, …) folds
to its own code, which never passes the allowlist.

The search asks for `TYPE:VIDEO` records that are playable (`media=true`) and open
(`reusability=open`). The key is a query parameter, `wskey`. A search hit carries no
duration: it comes from the record endpoint’s `webResources`, so `resolve()`
fetches it for the items a caller shortlists (and the façade’s `min_duration` /
`max_duration` apply to a hit that has one).

### Classes

| [`EuropeanaVideoSource`](#illustration.providers.europeana.EuropeanaVideoSource)(\*[, session])   | Pure-search adapter for Europeana's video records (`europeana_video`).   |
|----------------------------------------------------------------------------------------|--------------------------------------------------------------------------|

### *class* illustration.providers.europeana.EuropeanaVideoSource(`*`, session=None)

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
