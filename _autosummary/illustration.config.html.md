# illustration.config

Configuration: XDG directories and package-wide defaults (the SSOT).

All tunable constants live here so the rest of the package never hardcodes a
magic number. Directories follow the XDG base-directory convention with
per-package environment overrides, mirroring the ecosystem’s `ir`/`aix`
idiom:

| Purpose        | Environment override      | Fallback                        |
|----------------|---------------------------|---------------------------------|
| config         | `ILLUSTRATION_CONFIG_DIR` | `$XDG_CONFIG_HOME`/illustration |
| data (durable) | `ILLUSTRATION_DATA_DIR`   | `$XDG_DATA_HOME`/illustration   |
| cache (regen.) | `ILLUSTRATION_CACHE_DIR`  | `$XDG_CACHE_HOME`/illustration  |
```pycon
>>> p = cache_dir()
>>> p.name
'illustration'
```

### Module Attributes

| [`PROJECT_URL`](#illustration.config.PROJECT_URL)            | Where this project lives; the contact URL in the default User-Agent.                                                                           |
|-------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| [`CONTACT_ENV_VAR`](#illustration.config.CONTACT_ENV_VAR)        | Environment variable holding an operator's own contact (an email or URL) for the User-Agent.                                                   |
| [`WIKIMEDIA_FETCH_WIDTH`](#illustration.config.WIKIMEDIA_FETCH_WIDTH)  | Width (px) of the Wikimedia thumbnail bucket used when fetching bytes for real work.                                                           |
| [`DFLT_N`](#illustration.config.DFLT_N)                 | Default number of results requested *per source*.                                                                                              |
| [`DFLT_DEDUPE`](#illustration.config.DFLT_DEDUPE)            | Collapse same-subject duplicates in `search()`.                                                                                                |
| [`DFLT_DEDUPE_STRATEGY`](#illustration.config.DFLT_DEDUPE_STRATEGY)   | the largest reproduction.                                                                                                                      |
| [`DFLT_SOURCES`](#illustration.config.DFLT_SOURCES)           | Default source set used when `search(..., source=None)`.                                                                                       |
| [`DFLT_VIDEO_SOURCES`](#illustration.config.DFLT_VIDEO_SOURCES)     | the keyless one, so a bare video search works out of the box and never fails for a missing key.                                                |
| [`DFLT_LICENSE_ALLOWLIST`](#illustration.config.DFLT_LICENSE_ALLOWLIST) | Conservative default license allowlist for the (opt-in) license gate.                                                                          |
| [`HTTP_TIMEOUT`](#illustration.config.HTTP_TIMEOUT)           | HTTP request timeout, seconds.                                                                                                                 |
| [`MAX_PAGES`](#illustration.config.MAX_PAGES)              | Hard safety cap on how many pages a single `search` will fetch, so an unbounded `n` (or a misbehaving provider) can never loop forever.        |
| [`SEARCH_CACHE_SCHEMA`](#illustration.config.SEARCH_CACHE_SCHEMA)    | Version token folded into every cache key, so a result-schema change invalidates the cache *structurally* (a new key) rather than by deletion. |

### Functions

| [`config_dir`](#illustration.config.config_dir)(\*[, ensure])   | Directory for durable configuration (e.g. registered sources).           |
|-----------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`data_dir`](#illustration.config.data_dir)(\*[, ensure])     | Directory for durable data.                                              |
| [`cache_dir`](#illustration.config.cache_dir)(\*[, ensure])    | Directory for regenerable caches (the default search-result store).      |
| [`package_version`](#illustration.config.package_version)()          | The installed package version, or `'0+unknown'` if not installed.        |
| [`user_agent`](#illustration.config.user_agent)(\*[, contact])  | A policy-compliant User-Agent: `name/version (contact) library/version`. |

### illustration.config.CONTACT_ENV_VAR *= 'ILLUSTRATION_CONTACT'*

Environment variable holding an operator’s own contact (an email or URL) for
the User-Agent. Wikimedia’s policy asks every client for a way to reach its
operator; the project URL already gives one. Measured (#53): at a polite serial
rate, `upload.wikimedia.org` answered the URL-only form, the default and the
default with a contact alike (no 429, same render time), and refused only a
bare library User-Agent (403). Set it so Wikimedia can reach the operator of a
heavy deployment. Note the User-Agent is shared, so every provider sees it.

### illustration.config.DFLT_DEDUPE *= 'auto'*

Collapse same-subject duplicates in `search()`. A search for one person
routinely returns several reproductions of the same portrait, and a consumer
asking for N images wants N *subjects*, not N files.

The default is `"auto"`, not `True`, and the distinction is the whole
design: telling two engravings of one sitter apart requires \*looking at the
pixels\*, which a bare `search()` deliberately never does — it is a metadata
call with an offline contract. So dedup rides along with image work already
being paid for: `"auto"` means “dedupe when this call fetches images anyway”
(i.e. when reranking). Pass `dedupe=True` to force it and accept the
fetches, or `False` to switch it off. The curation layer, which always
fetches, dedupes unconditionally.

### illustration.config.DFLT_DEDUPE_STRATEGY *= 'best'*

the largest reproduction.

* **Type:**
  What to keep from each duplicate group

### illustration.config.DFLT_LICENSE_ALLOWLIST *= frozenset({'by', 'by-sa', 'cc0', 'pdm', 'pexels-license', 'pixabay-license'})*

Conservative default license allowlist for the (opt-in) license gate.
CC0 / public-domain / CC-BY / CC-BY-SA are commercial-safe (BY-SA imposes
share-alike — flagged, not rejected). NC/ND and unknowns are excluded.
Entries are compared *after* [`illustration.licensing.normalize_license()`](illustration.licensing.html.md#illustration.licensing.normalize_license)
runs over both sides, so a provider’s own spelling (`cc-by-sa-4.0`,
`Pixabay License`) matches the canonical code written here.

### illustration.config.DFLT_N *= 10*

Default number of results requested *per source*.

### illustration.config.DFLT_SOURCES *= ('openverse',)*

Default source set used when `search(..., source=None)`. Openverse first
because it needs no API key (works out of the box).

### illustration.config.DFLT_VIDEO_SOURCES *= ('wikimedia_video',)*

the
keyless one, so a bare video search works out of the box and never fails for a
missing key. A keyed video source (`pexels_video`) is asked by name.

* **Type:**
  The sources `search(q, media="video")` asks when no `source=` is given

### illustration.config.HTTP_TIMEOUT *= 30*

HTTP request timeout, seconds.

### illustration.config.MAX_PAGES *= 25*

Hard safety cap on how many pages a single `search` will fetch, so an
unbounded `n` (or a misbehaving provider) can never loop forever.

### illustration.config.PROJECT_URL *= 'https://github.com/reeleehq/illustration'*

Where this project lives; the contact URL in the default User-Agent.

### illustration.config.SEARCH_CACHE_SCHEMA *= 'illustration.search/v5'*

Version token folded into every cache key, so a result-schema change
invalidates the cache *structurally* (a new key) rather than by deletion.
v2: Wikimedia credits name the licence (#48). v3: Commons video says `has_audio` (#88).
v4: results say what the licence asks (#77). v5: Commons titles and categories come back
once each, with their renditions (#95).

### illustration.config.WIKIMEDIA_FETCH_WIDTH *= 1280*

Width (px) of the Wikimedia thumbnail bucket used when fetching bytes for
real work. 1280 and 1024 are reliable buckets; 1600 answers 400 for many files.

### illustration.config.cache_dir(`*`, ensure=False)

Directory for regenerable caches (the default search-result store).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### illustration.config.config_dir(`*`, ensure=False)

Directory for durable configuration (e.g. registered sources).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### illustration.config.data_dir(`*`, ensure=False)

Directory for durable data.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### illustration.config.package_version()

The installed package version, or `'0+unknown'` if not installed.

```pycon
>>> isinstance(package_version(), str)
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### illustration.config.user_agent(`*`, contact=None)

A policy-compliant User-Agent: `name/version (contact) library/version`.

That is the shape Wikimedia’s User-Agent policy documents.
`upload.wikimedia.org` refuses a bare library User-Agent outright (403
on every request, measured in #53); any form naming the project passed at a
polite serial rate. The contact is `contact`, else the
[`CONTACT_ENV_VAR`](#illustration.config.CONTACT_ENV_VAR) environment variable (an operator’s own email or
URL), else the project URL.

```pycon
>>> user_agent().startswith('illustration/')
True
>>> user_agent(contact='ops@example.org')
'illustration/... (https://github.com/reeleehq/illustration; ops@example.org) ...'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
