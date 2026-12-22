> built 2026-12-22 20:45 UTC from 087de03 (main) · illustration 0.0.55. Details: build_info.json

# index.html.md

# illustration

Find **existing images and video** from open-media and stock sources to illustrate narration, licence first — cross-modal text-to-media retrieval over stock / open-media corpora. Not a *generator*: given narration text, it *retrieves* fitting images and footage, each with its licence and attribution.

```bash
pip install illustration
```

```python
import illustration

# No API key needed — Openverse is the default source.
hits = illustration.search("a stormy harbour at dusk", n=10)

hit = hits[0]
hit.url  # full-resolution image URL
hit.license  # e.g. 'by-sa'  (license carried through from day one)
hit.attribution  # ready-to-render attribution sentence
hit.cacheable  # may you download/cache the bytes?
```

From the shell:

```bash
illustration search "a stormy harbour at dusk" --n 10
illustration search "rusty bicycle" --source openverse --size large --json
illustration sources
illustration info openverse
```

Video is the same call with `media="video"`; hits are `VideoResult`s (same rights fields, plus duration and renditions):

```python
clips = illustration.search(
    "a stormy harbour at dusk", n=5, media="video"
)  # Wikimedia video, no key
clips = illustration.search(
    "harbour", media="video", source=["pexels_video", "nasa_video"]
)
```

That’s the whole common case. Everything below is optional depth.

---

## Sources

| source                   | images   | video   | key needed          | Python   | browser (`illustration-search`)   |
|--------------------------|----------|---------|---------------------|----------|-----------------------------------|
| `openverse`              | yes      |         | no                  | yes      | yes                               |
| `wikimedia`              | yes      |         | no                  | yes      | yes                               |
| `pexels`                 | yes      |         | `PEXELS_API_KEY`    | yes      | yes                               |
| `pixabay`                | yes      |         | `PIXABAY_API_KEY`   | yes      | yes                               |
| `wikimedia_video`        |          | yes     | no                  | yes      | yes                               |
| `pexels_video`           |          | yes     | `PEXELS_API_KEY`    | yes      | yes                               |
| `europeana_video`        |          | yes     | `EUROPEANA_API_KEY` | yes      | yes                               |
| `pixabay_video`          |          | yes     | `PIXABAY_API_KEY`   | yes      | no                                |
| `internet_archive_video` |          | yes     | no                  | yes      | no                                |
| `loc_video`              |          | yes     | no                  | yes      | no                                |
| `nasa_video`             |          | yes     | no                  | yes      | no                                |

## What it is

`illustration` has two layers:

1. **The provider façade** — one unified `search()` over many heterogeneous image-search backends (Openverse, Pexels, …), normalizing every result into one schema with license/attribution/cacheability first-class.
2. **An agentic curation layer** — query expansion, multi-provider search, classical-CV + vision-LM inspection, reranking, a bounded corrective loop that returns one vetted image per beat (`illustration.curate`), and **sequence-level selection** across a whole storyboard with cross-shot coherence + near-duplicate suppression (`illustration.curate_sequence`). Built on the `aix` AI façade and `ir` retrieval substrate; the narrated-video and persistence hooks reuse the `burns` / `walkthru` / `lacing` ecosystem packages rather than reinventing them.

The design — provider comparison, canonical parameter mapping, escape-hatch design, result schema, and roadmap — is in [`misc/docs/design/illustration_design.md`](misc/docs/design/illustration_design.md). AI agents: [`.claude/skills/illustration/SKILL.md`](.claude/skills/illustration/SKILL.md) is the condensed usage guide (including the licence/attribution obligations); [`CLAUDE.md`](CLAUDE.md) is the contributor’s map of the package.

## Install

Install with `pip install illustration` (see the top). Local-ecosystem dependencies (`dol`, `config2py`) are developed alongside this package; in the dev environment they resolve to local source.

### From the browser

The same `search()` ships to npm as **`illustration-search`** (the `ts/` directory): the result schema, rights fields, licence tables and provider registry are generated from this package, and the provider code is pinned to it by fixtures. All four providers answer browser requests directly; Pexels and Pixabay take the caller’s own key as an argument.

```ts
import { search } from 'illustration-search';
const hits = await search('stormy harbour at dusk', { n: 5 });  // Openverse, no key
```

See [`ts/README.md`](ts/README.md).

## The result schema

`search()` returns a list of `ImageResult` (Pydantic v2 — the single source of truth shared with the agentic layer):

| field                                     | meaning                                             |
|-------------------------------------------|-----------------------------------------------------|
| `provider`, `id`                          | which source, and its native id                     |
| `url`, `thumbnail_url`                    | full-resolution image, and a thumbnail              |
| `width`, `height`                         | pixel dimensions                                    |
| `title`, `description`, `tags`            | text metadata (normalized)                          |
| `license`, `license_url`, `attribution`   | **licensing, populated from day one**               |
| `source_page_url`, `author`, `author_url` | provenance                                          |
| `cacheable`                               | may the bytes be downloaded/cached to your server?  |
| `raw`                                     | the untranslated provider payload (nothing is lost) |

## Same-subject duplicates

A search for one person returns several *reproductions of the same portrait* — a painting, engravings after it, a library’s re-scan of an engraving. Different ids, different bytes, different rasters; one picture, as far as a viewer is concerned. A film that uses four of them looks like it ran out of pictures.

```python
illustration.dedupe(hits)  # best of each subject, order kept
illustration.dedupe(hits, strategy="all")  # group, but keep everything
illustration.group_duplicates(hits)  # inspect the grouping yourself
```

“Best” is the largest reproduction, then the most permissive licence, then the one with a recorded author — all replaceable via `quality=`.

This is a different question from the near-duplicate suppression in `sequence`, which uses a perceptual hash. **pHash finds the same raster; it cannot tell that two engravings after one painting are one subject.** Measured on a real 43-image set, pHash found 1 duplicate pair and DINOv2 found all four engravings of the sitter, three portraits of her husband, and two near-identical genre paintings — while keeping her *sister* correctly separate.

Three tiers, strongest first: `dinov2_signature` (`pip install 'illustration[dedupe]'`) and `phash_signature` (always available, and honest about it — `Signature.subject_level` is `False`) are chosen automatically by what is installed. `siglip_signature` is opt-in by name — it needs the same wheels as DINOv2 and is weaker here, so it is worth asking for only when a rerank has already paid for its embeddings.

### Files on disk

The same question gets asked of a folder — “here are 200 stills, which of them are the same picture?” — so there is a path-shaped pair of the above:

```python
illustration.dedupe_paths(folder.glob("*.jpg"))  # -> the surviving Paths
illustration.group_duplicate_paths(folder.glob("*.jpg"))  # -> DuplicateGroups
```

Same `strategy=`/`quality=`/`threshold=` vocabulary, and `dedupe_paths` hands back `Path` objects rather than wrappers. Nothing is fetched: `local_signature` points the chosen tier’s image loader at the file instead of at a URL, so a local pass touches no network at all. Pin the cheap tier with `signature=local_signature(illustration.phash_signature)` when you only want “same raster” and don’t want the torch download.

Telling subjects apart needs the pixels, so `search()` defaults to `dedupe="auto"`: it dedupes when the call already fetches images (i.e. when reranking) and leaves a bare metadata search offline. Pass `dedupe=True` to force it. `select_sequence(signature=...)` applies the same test across beats, so one subject cannot win four of them.

### The same film twice

Two uploads of one film differ in size, encoding and frame rate. `dedupe_videos` looks at a few frames of each and keeps the best copy:

```python
from illustration.video_duplicates import dedupe_videos, find_clip

clips = dedupe_videos(illustration.search("storm at sea", media="video", n=30))
```

Only films of about the same length are read, a few seconds of each (`ffmpeg`, or a YouTube storyboard with the `[frames]` extra). Fixed-camera footage is mostly left alone: two talks in one room look the same, and `find_clip` sometimes places a piece of one in the other. An excerpt is not a duplicate; `find_clip` says where one sits in a longer film, from frames you sample:

```python
from illustration.frames_sources import file_sampler

found = find_clip(
    file_sampler("clip.mp4", every_s=1).frames(),
    file_sampler("reel.mp4", every_s=0.5).frames(),
)
found.span  # the part of the reel it covers, or found is None
```

## Browsing a Wikimedia category

A Commons **category** is a curated list; free-text search is a guess at the filename. Searching `"Hamilton Grange"` returns a branch library of that name — `"Category:Hamilton Grange National Memorial"` returns the house.

```python
illustration.search("Category:Elizabeth Schuyler Hamilton", source="wikimedia")
```

Detected from MediaWiki’s own namespace prefix, so it works through the façade, the cache and the CLI with no new parameter. The `File:` prefix works the same way and fetches **exact titles** — relevance ranking cannot reliably surface a generic filename, and a caller who already knows the file should not have to hope:

```python
illustration.search("File:Alexander Hamilton.jpg", source="wikimedia")
illustration.search("File:A.jpg|File:B.jpg", source="wikimedia")  # several
```

## Sources (providers)

| source                     | key needed?       | notes                                                              |
|----------------------------|-------------------|--------------------------------------------------------------------|
| **openverse**  *(default)* | no                | 800M+ CC / public-domain images; works out of the box              |
| **wikimedia**              | no                | 140M+ free media; historical / editorial / fine-art; deep metadata |
| **pexels**                 | `PEXELS_API_KEY`  | curated high-quality stock photos                                  |
| **pixabay**                | `PIXABAY_API_KEY` | free commercial-use; license permits caching / self-hosting        |

Pick a source (or several), and filter:

```python
illustration.search(
    "harbour", source="openverse", orientation="landscape", size="large"
)
illustration.search(
    "harbour", source=["openverse", "wikimedia"], n=5
)  # per-source, no key
```

Canonical filters (`orientation`, `size`, `safe`, `license_type`, `color`, `content_type`) translate to each provider’s native parameters and degrade gracefully where a provider doesn’t support one.

### Keys

Pexels and Pixabay need a key (Openverse and Wikimedia do not). Provide it however suits you:

```python
import os

os.environ["PEXELS_API_KEY"] = "..."  # env var
# or per-request (the bring-your-own-key seam, e.g. a web backend):
with illustration.using_credentials(pexels="...", pixabay="..."):
    illustration.search("harbour", source=["pexels", "pixabay"])
```

A missing key raises an informative `MissingCredentialError` that names the key, how to set it, and where to get one — and never logs the value.

## Caching

Results are SHA-256 content-addressed and cached behind an injectable `dol` store (default: JSON files under `~/.cache/illustration/`), so an identical second call is free:

```python
illustration.search("harbour")  # hits the network
illustration.search("harbour")  # served from cache
illustration.search("harbour", refresh=True)  # force a re-fetch
illustration.search("harbour", cache=False)  # bypass the cache

# to inject your own store, wrap it — `cache=` takes True/False or a SearchCache
from illustration import SearchCache

illustration.search("harbour", cache=SearchCache(my_mutable_mapping))
```

## Rerank (precision)

Provider tag/lexical search is a cheap, high-**recall** stage. For **precision**, rerank the candidates by true cross-modal (text↔image) similarity with a local SigLIP-2 model — the recall→rerank pattern:

```python
hits = illustration.search("a stormy harbour at dusk", n=50)  # recall
top = illustration.rerank("a stormy harbour at dusk", hits)[:10]  # precision
# or the one-liner:
top = illustration.search("a stormy harbour at dusk", n=50, rerank=True)[:10]
```

`rerank` populates each result’s `.score` and sorts by it. The default SigLIP-2 encoder needs the optional extra (`pip install 'illustration[rerank]'`); a clear error tells you if it’s missing. The scorer is injectable — pass any `(query, results) -> scores` callable to use a different model:

```python
illustration.rerank("harbour", hits, scorer=my_scorer)
```

Image embeddings are content-addressed and cached, so re-ranking overlapping candidates is cheap.

## Curate (agentic, the bounded CRAG loop)

`search` + `rerank` give you ranked candidates; `curate` goes one step further and returns *one vetted image* for a narration beat, self-correcting across a hard-bounded number of rounds. The loop is corrective-RAG-shaped — retrieve → grade → conditionally re-query — with a classical-CV pre-filter gating the expensive vision-LM, caption-first / judge-on-ambiguity escalation, and a `Budget` of caps **enforced in code**:

```python
from illustration import curate, Budget

result = curate(
    "a stormy harbour at dusk, fishermen hauling nets",
    sources=["openverse", "pexels"],
    budget=Budget(max_iter=3, max_judge_calls=8, accept_threshold=0.62),
)
result.best.result.url  # the chosen image
result.best.rubric.overall  # its VLM rubric score (when judged)
result.accepted, result.reason
for step in result.trace:  # per-iteration run-log (queries, grade, action, spend)
    print(step.iteration, step.grade, step.action)
```

```bash
illustration curate "a stormy harbour at dusk" --source openverse --max-iter 3
```

This needs the optional `[curate]` extra (`pip install 'illustration[curate]'` — `aix` + `ir` + Pillow/NumPy) plus provider and LLM API keys; the NSFW safety gate and SigLIP rerank additionally want `[rerank]` (so `illustration[rerank,curate]` for the full pipeline). Every paid step is an **injectable seam** — pass your own `search_fn`, `expander`/`refiner`, `scorer`, `describe`, `grader`, or `checks` to swap a model, add a test double, or run the loop entirely offline.

The image→text capability the judge/caption uses lives in `aix` (`aix.describe_image`, provider-neutral over LiteLLM), so any vision-capable model (Claude, GPT-4o, Gemini, …) works by model id alone.

## Sequence (storyboard selection)

`curate` picks the best image for *one* beat; `curate_sequence` picks one image per beat across a whole storyboard, optimizing **cross-shot coherence** and **diversity** with a perceptual-hash **near-duplicate** hard constraint — so consecutive shots cohere and no two beats land on the same picture:

```python
from illustration import curate_sequence

result = curate_sequence(
    [
        "a stormy harbour at dawn",
        "fishermen hauling nets",
        "the catch unloaded at the quay",
    ]
)
for bs in result.selection.selections:
    print(bs.beat_index, bs.chosen.url, bs.coherence, bs.forced_duplicate)
```

```bash
illustration curate-sequence "dawn harbour" "hauling nets" "the quay"
```

The selection math is **in-house and dependency-light** (NumPy MMR + a DCT perceptual hash; coherence reuses the SigLIP embeddings the reranker already caches) — `select_sequence(per_beat_candidates, *, relevance, embed, hasher, shortlist, alpha, beta, phash_threshold)` exposes every part as an injectable seam. `apricot` (submodular shortlisting) and `imagededup` (CNN dedup) are optional upgrades you plug into the `shortlist` / `hasher` seams.

## Persist & render (ecosystem hooks)

The narrated-video and persistence steps are owned by other ecosystem packages; illustration provides thin, opt-in hooks rather than reinventing them.

```python
# Render the selected stills into a Ken-Burns film (burns + your narration audio):
from illustration import render_sequence_video

render_sequence_video(result, saveas="film.mp4", narration_audio="narration.mp3")

# Or hand a walkthru DemoDocument to a walkthru/reelee consumer to render its way:
from illustration import to_walkthru_document

doc = to_walkthru_document(result, narration=["dawn…", "nets…", "quay…"])

# Persist selections (and director overrides) as lacing standoff annotations:
from illustration import persist_sequence, record_override, resolve_selection

store = persist_sequence(result)
record_override(store, 1, my_preferred_image, reason="better composition")
resolve_selection(store, 1)  # the director's choice now supersedes the machine's

# The stored body keeps the whole rights record (illustration.RIGHTS_FIELDS),
# under ImageResult's own field names — attribution survives the round trip:
resolve_selection(store, 1)["selected"]["attribution"]
```

These need the opt-in extras: `illustration[video]` (`burns` + `walkthru`) and `illustration[persist]` (`lacing`; add `lacing[otio]` for `export_otio`). The render hook uses `burns` directly — the same renderer `walkthru` uses — so it never pulls the app layer.

## The escape hatch

A pure façade exposes only the common interface — but you can always reach a provider’s special powers, via a four-rung ladder (cleanest → rawest):

```python
# 1. pick the source(s)
illustration.search("q", source="pexels")

# 2. canonical filters (translated per provider)
illustration.search("q", orientation="portrait", size="large")

# 3. native passthrough — anything the façade doesn't name; flat for one
#    source, namespaced for many (flat raises on a multi-source fan-out)
illustration.search("q", source="pixabay", image_type="photo")
illustration.search(
    "q",
    source=["openverse", "pixabay"],
    provider_params={"pixabay": {"image_type": "photo"}},
)

# 4. the raw provider client
illustration.sources["openverse"].raw_search(q="q", page_size=2)  # raw JSON
hits[0].raw  # raw item
```

A parameter is promoted from the escape hatch to a canonical façade argument once **two or more** providers support it (so the interface evolves predictably).

## Adding a provider

Open-closed — subclass `RetrievalSource` and register it; the façade is untouched:

```python
from illustration import RetrievalSource, ImageResult, register_source


class MySource(RetrievalSource):
    name = "mysource"
    endpoint = "https://api.example.com/search"
    query_param = "q"
    per_page_param = "limit"
    max_per_page = 50
    param_map = {"size": "size", "orientation": {"name": "orient"}}

    def _items(self, response):
        return response.get("results", [])

    def _normalize(self, item, *, query):
        return ImageResult(
            provider=self.name, id=str(item["id"]), url=item["image_url"], query=query
        )


register_source(MySource())
```

A provider ships on both sides: after registering it, run `illustration export-schema` (its declared vocabulary and a `schema/fixtures/<name>.payload.json` canned page become the contract the TypeScript twin is generated from and tested against), then port its hooks under `ts/src/providers/`.

## Licensing

Licensing is first-class for commercial-adjacent video. Each result carries its license, license URL, attribution, and a `cacheable` flag. Aggregators (Wikimedia, Openverse) disclaim license accuracy, so gate on a known-good set when it matters — either inline on `search()` or with the standalone helper:

```python
# inline gate (R3): keep only commercial-safe licenses
illustration.search("harbour", source="openverse", license_allow=True)
illustration.search("harbour", license_allow={"cc0", "pdm"})  # public-domain only

# or filter an existing result list
from illustration import license_allowlist

safe = license_allowlist(hits)  # CC0/PD/BY/BY-SA default
safe = license_allowlist(hits, allow={"cc0", "pdm"})  # public-domain only
```

The gate normalizes both sides with `illustration.normalize_license` before comparing, so every provider’s own spelling reaches the same canonical code — Wikimedia’s `cc-by-sa-4.0` and Pixabay’s `Pixabay License` both match the default `DFLT_LICENSE_ALLOWLIST` (`cc0`, `pdm`, `by`, `by-sa`, `pexels-license`, `pixabay-license`). Mechanically, normalization only ever strips a `cc-` prefix and a trailing version number: restrictions survive (`cc-by-nc-nd-4.0` → `by-nc-nd`, dropped), and an unrecognized code is left as-is and therefore dropped too — unknown is not allowed. On top of that, `illustration.LICENSE_ALIASES` is a short hand-written table folding ten further public-domain spellings onto `cc0`/`pdm` — so `pd` (what Wikimedia Commons actually emits for many files), `public domain`, `publicdomain`, `public-domain-mark`, `cc-zero`, `cc-0`, `zero`, `cc-pdm`, `cc-publicdomain` and `pdm-owner` all **pass** the default gate. Read that table, not just the prefix/version rule, when auditing what `license_allow=True` will keep. Name anything else you want explicitly in `allow={...}`.

Passing that gate is not the end of it: Pixabay’s and Pexels’ licences allow commercial use but not, for instance, selling the picture unaltered. Each result carries `license_conditions`, what its licence asks beyond its name (`[]` = nothing more, `None` = not known). Say which ones you cannot meet, and the hits that carry them, or whose conditions are not known, are dropped:

```python
illustration.search(
    "harbour", source="pixabay", license_refuse={"no-standalone-resale"}
)  # selling prints

hit.license_conditions  # ['no-standalone-resale', 'no-trademark-use', ...]
[
    illustration.LICENSE_CONDITIONS[c] for c in hit.license_conditions or ()
]  # as sentences
```

`illustration.LICENSE_CONDITIONS` lists the codes, and `misc/docs/design/license_conditions.md` says which licence asks what. It is a reading aid, not legal advice: the text at `license_url` binds.

## License

MIT


# api.html.md

# API reference

| [`illustration`](_autosummary/illustration.html.md#module-illustration)   | illustration — find existing images to illustrate narrated video.   |
|-------------------------------------------------------------------------------------|---------------------------------------------------------------------|


# _autosummary/illustration.html.md

# illustration

illustration — find existing images to illustrate narrated video.

A façade + (future) agentic layer for **cross-modal text-to-image retrieval**:
given narration text, retrieve fitting images from stock / open-media corpora.
It is *not* an image generator.

Quick start (no API key needed — Openverse is the default source):

```pycon
>>> import illustration
>>> hits = illustration.search("a stormy harbour at dusk", n=10)
>>> hits[0].url, hits[0].license, hits[0].cacheable
('https://...', 'by-sa', True)
```

The first argument is the query; everything else is keyword. `search` returns
a list of [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) (the normalized,
license-carrying result schema). Results are cached (SHA-256 content-addressed),
so an identical second call is free.

Adding a provider is open-closed — subclass
[`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource) and
[`register_source()`](_autosummary/illustration.html.md#illustration.register_source) it; the façade is untouched.

See `misc/docs/design/illustration_design.md` for the full design.

### Functions

| [`search`](_autosummary/illustration.html.md#illustration.search)(query, \*[, n, source, orientation, ...])   | Search for up to `n` images (or videos) matching `query` from one or more sources.                                                    |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| [`resolve`](_autosummary/illustration.html.md#illustration.resolve)(result, \*[, source])                      | Complete a shortlisted `result` through its source's `resolve` hook.                                                                  |
| [`parse_media_result`](_autosummary/illustration.html.md#illustration.parse_media_result)(obj)                            | Validate a dict (or pass through a model) into the right result type.                                                                 |
| [`require_image`](_autosummary/illustration.html.md#illustration.require_image)(obj, \*[, where, strict])            | Return `obj` if it is an [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult), else raise `TypeError`.                        |
| [`license_allowlist`](_autosummary/illustration.html.md#illustration.license_allowlist)(results, \*[, allow])            | Keep only results whose license is on the allowlist (R3's license gate).                                                              |
| [`without_conditions`](_autosummary/illustration.html.md#illustration.without_conditions)(results, refuse)                | Drop the results whose licence sets a condition you cannot meet.                                                                      |
| [`check_attributions`](_autosummary/illustration.html.md#illustration.check_attributions)(results)                        | Return the results whose `attribution` does not visibly name a licence.                                                               |
| [`normalize_license`](_autosummary/illustration.html.md#illustration.normalize_license)(value)                           | Fold a provider's licence spelling onto one canonical, comparable code.                                                               |
| [`display_license`](_autosummary/illustration.html.md#illustration.display_license)(value)                             | The conventional human spelling of a licence, for on-screen credit.                                                                   |
| [`to_search_hit`](_autosummary/illustration.html.md#illustration.to_search_hit)(result)                              | Map an [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) to an `ir.SearchHit` for Layer-2 fusion.                          |
| [`register_source`](_autosummary/illustration.html.md#illustration.register_source)(source, \*[, name])                | Register a source instance under `name` (default `source.name`).                                                                      |
| [`unregister_source`](_autosummary/illustration.html.md#illustration.unregister_source)(name)                            | Remove a source from the registry (no error if absent).                                                                               |
| [`get_source`](_autosummary/illustration.html.md#illustration.get_source)(name)                                   | Return the registered source named `name` (raises if unknown).                                                                        |
| [`list_sources`](_autosummary/illustration.html.md#illustration.list_sources)()                                     | Sorted names of all registered sources.                                                                                               |
| [`default_sources`](_autosummary/illustration.html.md#illustration.default_sources)([media])                           | The default source set for `media` (`"image"` or `"video"`).                                                                          |
| [`search_cache_key`](_autosummary/illustration.html.md#illustration.search_cache_key)(source, query, params)            | Content-addressed SHA-256 key for `(source, query, params)`.                                                                          |
| [`default_search_store`](_autosummary/illustration.html.md#illustration.default_search_store)()                             | A `JsonFiles` store under `<cache_dir>/search` (created on demand).                                                                   |
| [`using_credentials`](_autosummary/illustration.html.md#illustration.using_credentials)(\*\*provider_keys)               | Bind per-request provider API keys for the duration of the `with` block.                                                              |
| [`resolve_api_key`](_autosummary/illustration.html.md#illustration.resolve_api_key)(provider, \*[, api_key])           | Resolve the API key for `provider` by precedence, or `None` if absent.                                                                |
| [`check_requirements`](_autosummary/illustration.html.md#illustration.check_requirements)(provider, \*[, api_key])        | Return the key for `provider`, raising if a *required* key is missing.                                                                |
| [`requires_credentials`](_autosummary/illustration.html.md#illustration.requires_credentials)(provider)                     | Decorator separating credential-checking from a function's business logic.                                                            |
| [`make_param_translator`](_autosummary/illustration.html.md#illustration.make_param_translator)(param_map, \*[, ...])        | Build a translator from a `param_map` (see module docstring).                                                                         |
| [`cache_dir`](_autosummary/illustration.html.md#illustration.cache_dir)(\*[, ensure])                            | Directory for regenerable caches (the default search-result store).                                                                   |
| [`package_version`](_autosummary/illustration.html.md#illustration.package_version)()                                  | The installed package version, or `'0+unknown'` if not installed.                                                                     |
| [`rerank`](_autosummary/illustration.html.md#illustration.rerank)(query, results, \*[, scorer, descending])   | Re-score `results` against `query` and return them sorted by score.                                                                   |
| [`make_siglip_scorer`](_autosummary/illustration.html.md#illustration.make_siglip_scorer)(\*[, model, cache, ...])        | Build a SigLIP `SiglipScorer` (raises if the extra is missing).                                                                       |
| [`check_rerank_requirements`](_autosummary/illustration.html.md#illustration.check_rerank_requirements)()                        | Raise [`RerankDependencyError`](_autosummary/illustration.html.md#illustration.RerankDependencyError) if the rerank extra isn't installed.                     |
| [`curate`](_autosummary/illustration.html.md#illustration.curate)(beat, \*[, sources, n, budget, ...])        | Curate the single best image for a narration `beat` via the CRAG loop.                                                                |
| [`score_grade`](_autosummary/illustration.html.md#illustration.score_grade)(results, selection)                    | The default, model-free grader — scale-robust via `ir.select` structure.                                                              |
| [`expand_query`](_autosummary/illustration.html.md#illustration.expand_query)(beat, \*[, n, expander, model, ...])  | Expand a narration `beat` into a deduped list of image-search queries.                                                                |
| [`refine_query`](_autosummary/illustration.html.md#illustration.refine_query)(beat, critique, \*[, refiner, model]) | Refine a query for `beat` given a short `critique` of the last round.                                                                 |
| [`prefilter`](_autosummary/illustration.html.md#illustration.prefilter)(results, \*[, checks, field, fetch])     | Run `checks` over `results`, keeping only candidates that pass all.                                                                   |
| [`blur_check`](_autosummary/illustration.html.md#illustration.blur_check)(\*[, min_variance])                     | Reject blurry images via variance of the Laplacian (R2 §3; OpenCV-free).                                                              |
| [`brightness_check`](_autosummary/illustration.html.md#illustration.brightness_check)(\*[, min_brightness, ...])        | Reject near-black / blown-out images.                                                                                                 |
| [`nsfw_check`](_autosummary/illustration.html.md#illustration.nsfw_check)(\*[, max_prob, classifier])             | Hard-drop unsafe images (R2: NSFW is a non-negotiable drop).                                                                          |
| [`inspect_candidate`](_autosummary/illustration.html.md#illustration.inspect_candidate)(query, result, \*[, mode, ...])  | Inspect one candidate: a cheap caption (default) or a full rubric judge.                                                              |
| [`judge_candidate`](_autosummary/illustration.html.md#illustration.judge_candidate)(query, result, \*[, ...])          | Score one candidate against `query` with a pointwise VLM rubric.                                                                      |
| [`select_sequence`](_autosummary/illustration.html.md#illustration.select_sequence)(per_beat_candidates, \*[, ...])    | Choose one image per beat optimizing relevance + coherence − redundancy.                                                              |
| [`curate_sequence`](_autosummary/illustration.html.md#illustration.curate_sequence)(beats, \*[, sources, n, per_beat]) | Curate a whole sequence: gather a candidate pool per beat, then select.                                                               |
| [`phash`](_autosummary/illustration.html.md#illustration.phash)(image, \*[, hash_size, highfreq_factor])     | A DCT perceptual hash of a PIL image, as a `hash_size**2`-bit integer.                                                                |
| [`dedupe`](_autosummary/illustration.html.md#illustration.dedupe)(results, \*[, strategy, signature, ...])    | `results` with same-subject duplicates collapsed, original order kept.                                                                |
| [`dedupe_paths`](_autosummary/illustration.html.md#illustration.dedupe_paths)(paths, \*[, strategy, ...])           | The paths in `paths` with same-subject duplicates collapsed, order kept.                                                              |
| [`group_duplicates`](_autosummary/illustration.html.md#illustration.group_duplicates)(results, \*[, signature, ...])    | Partition `results` into groups of the same subject.                                                                                  |
| [`group_duplicate_paths`](_autosummary/illustration.html.md#illustration.group_duplicate_paths)(paths, \*[, signature, ...]) | Partition image files on disk into groups of the same subject.                                                                        |
| [`default_signature`](_autosummary/illustration.html.md#illustration.default_signature)(\*\*kwargs)                      | The strongest signature whose dependencies are installed.                                                                             |
| [`local_signature`](_autosummary/illustration.html.md#illustration.local_signature)([tier])                            | A signature that reads its pixels off the filesystem instead of the network.                                                          |
| [`dinov2_signature`](_autosummary/illustration.html.md#illustration.dinov2_signature)([model, field, fetch])            | DINOv2 embeddings — the preferred tier for "is this the same thing?".                                                                 |
| [`siglip_signature`](_autosummary/illustration.html.md#illustration.siglip_signature)([model])                          | SigLIP image embeddings, reusing the reranker's on-disk embedding cache.                                                              |
| [`phash_signature`](_autosummary/illustration.html.md#illustration.phash_signature)(\*[, field, fetch])                | Perceptual hash as ±1 bits — the always-available tier.                                                                               |
| [`hamming_distance`](_autosummary/illustration.html.md#illustration.hamming_distance)(a, b)                             | Number of differing bits between two perceptual hashes.                                                                               |
| [`make_phash_hasher`](_autosummary/illustration.html.md#illustration.make_phash_hasher)(\*[, field, fetch])              | A pHash hasher that fetches each result's image once (cached for the pass).                                                           |
| [`persist_sequence`](_autosummary/illustration.html.md#illustration.persist_sequence)(result, \*[, store, actor, ...])  | Persist a [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult) as lacing annotations. |
| [`record_override`](_autosummary/illustration.html.md#illustration.record_override)(store, beat_index, chosen, \*)     | Append a director override for `beat_index` (a new, superseding annotation).                                                          |
| [`resolve_selection`](_autosummary/illustration.html.md#illustration.resolve_selection)(store, beat_index)               | The *active* selection body for a beat — the latest annotation wins.                                                                  |
| [`resolved_selections`](_autosummary/illustration.html.md#illustration.resolved_selections)(store)                         | The active selection body per beat index (resolved over all overrides).                                                               |
| [`export_otio`](_autosummary/illustration.html.md#illustration.export_otio)(store[, target])                       | Export the annotation store to OpenTimelineIO (needs `lacing[otio]`).                                                                 |
| [`index_video_frames`](_autosummary/illustration.html.md#illustration.index_video_frames)(videos, \*[, store, ...])       | Embed every frame of `videos` into the corpus; return what happened.                                                                  |
| [`search_frames`](_autosummary/illustration.html.md#illustration.search_frames)(text, \*[, store, scorer, ...])      | The `k` frames that best match `text`, best first.                                                                                    |
| [`render_sequence_video`](_autosummary/illustration.html.md#illustration.render_sequence_video)(selections, \*, saveas)      | Render chosen images into a single Ken-Burns film via `burns`.                                                                        |
| [`to_walkthru_document`](_autosummary/illustration.html.md#illustration.to_walkthru_document)(selections, \*[, ...])        | Build a `walkthru.DemoDocument` from the selections (pure data, no render).                                                           |

### Classes

| [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult)(\*, provider, id, url[, ...])          | One normalized image hit from any provider.                                                                                                                                                                              |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`VideoResult`](_autosummary/illustration.html.md#illustration.VideoResult)(\*, provider, id, url[, ...])          | One normalized video hit from any provider.                                                                                                                                                                              |
| [`MediaResult`](_autosummary/illustration.html.md#illustration.MediaResult)(\*, provider, id, url[, ...])          | What every normalized hit from any provider carries, whatever the media.                                                                                                                                                 |
| [`Rendition`](_autosummary/illustration.html.md#illustration.Rendition)(\*, url[, mime_type, video_codec, ...])  | One playable encoding of a video, as a provider offers it.                                                                                                                                                               |
| [`TimeSpan`](_autosummary/illustration.html.md#illustration.TimeSpan)(\*, start, end)                           | A span of a media file, in seconds.                                                                                                                                                                                      |
| [`RetrievalSource`](_autosummary/illustration.html.md#illustration.RetrievalSource)(\*[, session])                     | Abstract base for a pure image-search provider.                                                                                                                                                                          |
| [`SourceInfo`](_autosummary/illustration.html.md#illustration.SourceInfo)(name[, description, ...])               | Static, human-facing metadata about a source (for discovery + the gate).                                                                                                                                                 |
| [`SourcesView`](_autosummary/illustration.html.md#illustration.SourcesView)()                                      | A live `Mapping` over the registry with dict- *and* attribute-access.                                                                                                                                                    |
| [`SearchCache`](_autosummary/illustration.html.md#illustration.SearchCache)([store])                               | A thin read/write facade over an injectable `MutableMapping` store.                                                                                                                                                      |
| [`CurationResult`](_autosummary/illustration.html.md#illustration.CurationResult)(\*, beat, best, accepted, ...)      | The outcome of curating one beat.                                                                                                                                                                                        |
| [`Candidate`](_autosummary/illustration.html.md#illustration.Candidate)(\*, result[, score, caption, ...])       | One scored (and optionally inspected) candidate.                                                                                                                                                                         |
| [`Budget`](_autosummary/illustration.html.md#illustration.Budget)([max_iter, max_search_calls, ...])          | Hard loop bounds — the safety net, enforced in controller code (R2).                                                                                                                                                     |
| [`Grade`](_autosummary/illustration.html.md#illustration.Grade)(\*values)                                    | CRAG's three-way retrieval grade (R2 §1).                                                                                                                                                                                |
| [`IterationRecord`](_autosummary/illustration.html.md#illustration.IterationRecord)(\*, iteration, queries, ...)       | One iteration of the loop — the run-log R2 requires for observability.                                                                                                                                                   |
| [`PrefilterResult`](_autosummary/illustration.html.md#illustration.PrefilterResult)(passed, reports)                   | The outcome of pre-filtering a candidate set.                                                                                                                                                                            |
| [`PrefilterReport`](_autosummary/illustration.html.md#illustration.PrefilterReport)(\*, provider, id, passed[, ...])   | Per-candidate pre-filter verdict (the R2 PREFILTER stage record).                                                                                                                                                        |
| [`InspectReport`](_autosummary/illustration.html.md#illustration.InspectReport)(\*, provider, id, mode[, ...])       | A VLM inspection of one candidate (caption or judge mode; R2 INSPECT).                                                                                                                                                   |
| [`RubricScore`](_autosummary/illustration.html.md#illustration.RubricScore)(\*[, subject, action, setting, ...])   | A pointwise VLM judgement of one candidate (R2 §4 rubric dimensions).                                                                                                                                                    |
| [`SequenceSelection`](_autosummary/illustration.html.md#illustration.SequenceSelection)(\*[, selections, ...])           | One image chosen per beat, optimized for the cross-shot objective.                                                                                                                                                       |
| [`SequenceResult`](_autosummary/illustration.html.md#illustration.SequenceResult)(\*, beats, selection)               | The result of curating a whole sequence of beats.                                                                                                                                                                        |
| [`BeatSelection`](_autosummary/illustration.html.md#illustration.BeatSelection)(\*, beat_index, chosen[, ...])       | The chosen image (and why) for one beat in a sequence.                                                                                                                                                                   |
| [`DuplicateGroup`](_autosummary/illustration.html.md#illustration.DuplicateGroup)(members[, signature])               | Images judged to be the same subject, best first.                                                                                                                                                                        |
| [`DuplicateSignature`](_autosummary/illustration.html.md#illustration.DuplicateSignature)                                 |                                                                                                                                                                                                                          |
| [`SelectionBody`](_autosummary/illustration.html.md#illustration.SelectionBody)(\*, beat, beat_index, source[, ...]) | The typed body of an illustration selection annotation (lacing body schema).                                                                                                                                             |
| [`FrameHit`](_autosummary/illustration.html.md#illustration.FrameHit)(video_id, video_url, t, score[, ...])     | One frame that matches a query: which video, when, how well, and the rights record ([`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)) of that video. |

### Exceptions

| [`NoSourcesWarning`](_autosummary/illustration.html.md#illustration.NoSourcesWarning)                                 | A search had no source to ask (e.g. `media="video"` with no video source registered): the result is empty, and this says why.   |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| [`IllustrationError`](_autosummary/illustration.html.md#illustration.IllustrationError)                                | Base class for every error raised by [`illustration`](_autosummary/illustration.html.md#module-illustration).                             |
| [`UnknownSourceError`](_autosummary/illustration.html.md#illustration.UnknownSourceError)(name[, known])                | A source name was requested that is not in the registry.                                                                        |
| [`MissingCredentialError`](_autosummary/illustration.html.md#illustration.MissingCredentialError)(provider, \*[, ...])      | A source needs an API key that could not be resolved.                                                                           |
| [`ProviderError`](_autosummary/illustration.html.md#illustration.ProviderError)(provider, message, \*[, status])   | A provider's HTTP API returned an error or an unusable response.                                                                |
| [`RateLimitError`](_autosummary/illustration.html.md#illustration.RateLimitError)(provider, message, \*[, status])  | A provider returned HTTP 429 (rate limit exceeded).                                                                             |
| [`RerankDependencyError`](_autosummary/illustration.html.md#illustration.RerankDependencyError)([missing])                 | The optional local-rerank dependencies are not installed.                                                                       |
| [`CurateDependencyError`](_autosummary/illustration.html.md#illustration.CurateDependencyError)([missing, extra, purpose]) | An optional Layer-2 (agentic curation) dependency is not installed.                                                             |

### *class* illustration.BeatSelection(`*`, beat_index, chosen, relevance=0.0, coherence=0.0, redundancy=0.0, forced_duplicate=False, n_candidates=0)

Bases: `BaseModel`

The chosen image (and why) for one beat in a sequence.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.Budget(max_iter=3, max_search_calls=8, max_caption_calls=12, max_judge_calls=8, accept_threshold=0.62, correct_min_score=None, select_max_k=3, select_rel=0.9, min_score=None, max_cost=None, cost_estimator=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Hard loop bounds — the safety net, enforced in controller code (R2).

Counts and iterations are the deterministic, provider-independent caps. The
optional `cost_estimator` / `max_cost` overlay lets a caller add a money
ceiling on top; with no estimator the call/iteration caps alone bound spend.

#### accept_threshold *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.62*

Rubric `overall` (0-1) at/above which a judged candidate is accepted.

#### correct_min_score *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Optional absolute relevance floor below which a *Correct*-graded dominant
candidate is escalated to the VLM judge instead of auto-accepted. `None`
(default) keeps the cheap fast-path; set it (on the reranker’s score scale)
when a dominant-but-weak top must still be rubric-verified.

#### cost_estimator *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[Callable](https://docs.python.org/3/library/typing.html#typing.Callable)[[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)], [float](https://docs.python.org/3/builtins/functions.html#float)]]* *= None*

`(call_type, info) -> cost` estimate; `call_type` in
{“search”, “caption”, “judge”}.

#### max_cost *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Optional money ceiling overlay. The count/iteration caps above are the
strict hard bound; `max_cost` is a *soft* ceiling — the run halts once
accrued `est_cost` reaches it, so the one call already decided upon may
push the total slightly past `max_cost` (effective bound ≈ `max_cost` +
one call’s estimate).

#### max_search_calls *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 8*

Cap on individual `(query, source)` search requests across the whole run.

#### min_score *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Optional absolute relevance floor for `ir.select` abstention. `None` =
relative-only (the loop’s quality bar lives in the rubric, which is 0-1).

#### select_max_k *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 3*

`ir.select` tuning for the grade (conservative selector).

### *class* illustration.Candidate(`*`, result, score=None, caption=None, rubric=None, rationale=None)

Bases: `BaseModel`

One scored (and optionally inspected) candidate.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### *property* quality *: [float](https://docs.python.org/3/builtins/functions.html#float)*

the rubric overall if judged, else 0.

* **Type:**
  A 0-1 comparable quality

### *exception* illustration.CurateDependencyError(missing=None, `*`, extra='curate', purpose='agentic curation')

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError), [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

An optional Layer-2 (agentic curation) dependency is not installed.

The message names the missing packages and the extra that provides them,
so the failure is actionable (e.g. `pip install 'illustration[curate]'`).

### *class* illustration.CurationResult(\*, beat, best, accepted, grade, reason, candidates=<factory>, trace=<factory>, spend=<factory>)

Bases: `BaseModel`

The outcome of curating one beat.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.DuplicateGroup(members, signature='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Images judged to be the same subject, best first.

#### *property* best *: [ImageResult](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)*

The member a consumer should get — highest quality of the group.

### illustration.DuplicateSignature

alias of [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### *class* illustration.FrameHit(video_id, video_url, t, score, title=None, license=None, license_raw=None, license_url=None, attribution=None, author=None, author_url=None, cacheable=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One frame that matches a query: which video, when, how well, and the
rights record ([`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)) of that video.

#### *property* license_conditions *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)] | [None](https://docs.python.org/3/builtins/constants.html#None)*

What the licence asks beyond its name ([`illustration.licensing.license_conditions()`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_conditions)).

What a source marks on one file (a Commons `Restrictions`) is not in the index.

#### *property* rights *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

The rights record, by [`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)’ names.

#### *property* source_page_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

the video at this moment ([`watch_url`](_autosummary/illustration.html.md#illustration.FrameHit.watch_url)).

* **Type:**
  The page the frame is on

#### *property* watch_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The video URL opening at this frame (whole seconds).

```pycon
>>> FrameHit("v", "https://www.youtube.com/watch?v=v", 75.4, 0.2).watch_url
'https://www.youtube.com/watch?v=v&t=75s'
>>> FrameHit("v", "https://youtu.be/v", 9.0, 0.2).watch_url
'https://youtu.be/v?t=9s'
```

### *class* illustration.Grade(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

CRAG’s three-way retrieval grade (R2 §1).

### *exception* illustration.IllustrationError

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Base class for every error raised by [`illustration`](_autosummary/illustration.html.md#module-illustration).

### *class* illustration.ImageResult(\*, provider, id, url, thumbnail_url=None, width=None, height=None, title=None, description=None, tags=<factory>, license=None, license_url=None, license_conditions=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=False, avg_color=None, query=None, score=None, raw=<factory>)

Bases: [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

One normalized image hit from any provider.

The first eight fields plus `cacheable` are the cross-provider minimum the
design guarantees; the rest are populated when a provider supplies them.

#### *property* media_type *: [Literal](https://docs.python.org/3/library/typing.html#typing.Literal)['image']*

Always `"image"`; deliberately not a serialized field (see [`MediaResult`](_autosummary/illustration.html.md#illustration.MediaResult)).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.InspectReport(`*`, provider, id, mode, caption=None, rubric=None, rationale=None)

Bases: `BaseModel`

A VLM inspection of one candidate (caption or judge mode; R2 INSPECT).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.IterationRecord(`*`, iteration, queries, n_candidates, n_passed, grade, action, best_score=None, search_calls=0, caption_calls=0, judge_calls=0, notes='')

Bases: `BaseModel`

One iteration of the loop — the run-log R2 requires for observability.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.MediaResult(\*, provider, id, url, thumbnail_url=None, width=None, height=None, title=None, description=None, tags=<factory>, license=None, license_url=None, license_conditions=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=False, avg_color=None, query=None, score=None, raw=<factory>)

Bases: `BaseModel`

What every normalized hit from any provider carries, whatever the media.

A base, not a result: instantiate [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) or
[`VideoResult`](_autosummary/illustration.html.md#illustration.VideoResult). Neither subclasses the other, on purpose — code typed
on images (the `burns` render hook, `sequence`’s pHash dedupe) must not
silently accept a video; see [`require_image()`](_autosummary/illustration.html.md#illustration.require_image).

`media_type` tells them apart: `"image"` or `"video"`. It is a real
serialized field on [`VideoResult`](_autosummary/illustration.html.md#illustration.VideoResult) only. [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) reports
`"image"` through a read-only property and does not serialize it, so the
image contract (dumps, JSON Schema, stored selections, parity fixtures) is
byte-for-byte what it was; a payload with no tag *is* an image
([`parse_media_result()`](_autosummary/illustration.html.md#illustration.parse_media_result)).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### model_copy(`*`, update=None, deep=False)

A copy with `update` applied; a new `license` brings its own conditions.

What the provider added to the old licence’s stays, “not known” included. This is
the way to change a result’s licence: setting the attribute leaves the old
licence’s conditions on it.

#### to_search_hit()

Adapt to an `ir.SearchHit` for Layer-2 cross-provider fusion.

Imported lazily so `import illustration` never requires `ir`.

### *exception* illustration.MissingCredentialError(provider, `*`, env_var=None, console_url=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError)

A source needs an API key that could not be resolved.

The message tells the user exactly what to do; key values are never logged.

### *exception* illustration.NoSourcesWarning

Bases: [`UserWarning`](https://docs.python.org/3/builtins/exceptions.html#UserWarning)

A search had no source to ask (e.g. `media="video"` with no video source
registered): the result is empty, and this says why.

### *class* illustration.PrefilterReport(\*, provider, id, passed, reasons=<factory>, values=<factory>)

Bases: `BaseModel`

Per-candidate pre-filter verdict (the R2 PREFILTER stage record).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.PrefilterResult(passed, reports)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The outcome of pre-filtering a candidate set.

#### *property* dropped *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[PrefilterReport](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterReport)]*

Reports for the candidates that failed at least one check.

### *exception* illustration.ProviderError(provider, message, `*`, status=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError)

A provider’s HTTP API returned an error or an unusable response.

### *exception* illustration.RateLimitError(provider, message, `*`, status=None)

Bases: [`ProviderError`](_autosummary/illustration.errors.html.md#illustration.errors.ProviderError)

A provider returned HTTP 429 (rate limit exceeded).

### *class* illustration.Rendition(`*`, url, mime_type=None, video_codec=None, width=None, height=None, fps=None, size_bytes=None, quality_label=None, expires_at=None)

Bases: `BaseModel`

One playable encoding of a video, as a provider offers it.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *exception* illustration.RerankDependencyError(missing=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError), [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

The optional local-rerank dependencies are not installed.

The message names the missing packages and the extra that provides them.

### *class* illustration.RetrievalSource(`*`, session=None)

Bases: [`ABC`](https://docs.python.org/3/library/abc.html#abc.ABC)

Abstract base for a pure image-search provider.

Subclasses set the class attributes below and implement `_items()` and
`_normalize()` (and `_auth_headers()` if the provider needs a key).
[`search()`](_autosummary/illustration.html.md#illustration.search) and [`raw_search()`](_autosummary/illustration.html.md#illustration.RetrievalSource.raw_search) are \*\*template methods — do not
override them\*\*: they enforce credential checks, canonical→native
translation, pagination (capped by `MAX_PAGES`), and per-item normalization
that skips rather than fails on a malformed item. Override a hook, not the
template, so a provider can never silently lose those guarantees.

#### api_user_agent *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

Whether this API asks for (and its CORS preflight accepts) an
`Api-User-Agent` header. A browser cannot set `User-Agent`, and an
extra non-simple header makes it preflight, which a source that does not
list the header refuses; so the TS twin sends it to flagged sources only.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= ''*

Search endpoint URL. Required.

#### extra_hosts *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)* *= frozenset({})*

Other hosts of the SAME API this source may call through `_get(url=...)` (a
lookup that lives on a sibling host, e.g. an asset store). Empty by default: a
request goes only to [`endpoint`](_autosummary/illustration.html.md#illustration.RetrievalSource.endpoint)’s host, because the key rides on it. Set
it only for a source that sends no key (or whose key is valid on those hosts).

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= mappingproxy({})*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='', description='', requires_key=False, homepage=None, default_cacheable=True, license_note='', rate_limit='', tags=(), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 20*

Hard cap on results per page this provider allows.

#### min_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 1*

Floor on results per page this provider allows. Default 1 (no floor);
raise it for a provider that *rejects* a small page (Pixabay’s documented
minimum is 3), so `search(q, n=1)` asks for a page the API accepts and
the extra rows are trimmed by the `n` slice rather than 400-ing.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= ''*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= mappingproxy({})*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page_size'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

#### raw_search(`*`, api_key=None, \*\*native_params)

Hit the endpoint with zero translation — the deepest escape hatch.

`native_params` are passed through verbatim as the provider’s own
query parameters; the raw decoded JSON response is returned.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### resolve(result)

Complete a shortlisted `result` with what needs a second call.

The default is a no-op: the hit already carries everything. A provider
overrides it when renditions or a duration take another request (an asset
manifest, a metadata record) or when a signed rendition URL has expired.
It is called for the items a caller shortlists or chooses
([`illustration.resolve()`](_autosummary/illustration.html.md#illustration.resolve)), never per search hit. Never mutates
`result`; returns it as it is, or a completed copy.

* **Return type:**
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

#### search(query, `*`, n=10, api_key=None, native_params=None, \*\*canonical)

Search `query` and return up to `n` normalized [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult).

`canonical` are façade-canonical filters (see the façade `search` and
the design doc §2); each is translated to the provider’s native param via
`param_map`, degrading gracefully where unsupported. `native_params`
are raw provider-native params (the escape hatch) merged last, overriding
translated ones.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]

### *class* illustration.RubricScore(`*`, subject=0.0, action=0.0, setting=0.0, mood=0.0, style=0.0, quality=0.0, overall=0.0, rationale='', parsed=True)

Bases: `BaseModel`

A pointwise VLM judgement of one candidate (R2 §4 rubric dimensions).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### recompute_overall()

Set `overall` to the mean of the six rubric dimensions.

* **Return type:**
  [`RubricScore`](_autosummary/illustration.inspection.html.md#illustration.inspection.RubricScore)

### *class* illustration.SearchCache(store=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A thin read/write facade over an injectable `MutableMapping` store.

Values are stored as a small JSON envelope
`{schema, source, query, stored_at, results: [ImageResult.model_dump(), ...]}`.

#### get(source, query, params)

Return cached results for the key, or `None` on a miss.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### put(source, query, params, results)

Store `results` under the key; return the key.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### *class* illustration.SelectionBody(\*, beat, beat_index, source, selected=None, candidates=<factory>, forced_duplicate=False, reason=None)

Bases: `BaseModel`

The typed body of an illustration selection annotation (lacing body schema).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.SequenceResult(`*`, beats, selection)

Bases: `BaseModel`

The result of curating a whole sequence of beats.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.SequenceSelection(\*, selections=<factory>, objective=0.0, notes=<factory>)

Bases: `BaseModel`

One image chosen per beat, optimized for the cross-shot objective.

#### *property* chosen *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[ImageResult](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) | [None](https://docs.python.org/3/builtins/constants.html#None)]*

The chosen image per beat, in order (`None` where a beat was empty).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.SourceInfo(name, description='', requires_key=False, homepage=None, default_cacheable=True, license_note='', rate_limit='', tags=tuple(), media_type='image')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Static, human-facing metadata about a source (for discovery + the gate).

#### media_type *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'image'*

`"image"` or `"video"` (one of
[`illustration.schema.MEDIA_TYPES`](_autosummary/illustration.schema.html.md#illustration.schema.MEDIA_TYPES)). A provider that serves both from
different endpoints is two sources, e.g. `pexels` and `pexels_video`,
so each subclass stays single-endpoint.

* **Type:**
  What the source returns

### *class* illustration.SourcesView

Bases: [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)

A live `Mapping` over the registry with dict- *and* attribute-access.

Attribute access (`sources.openverse`) is a convenience; dict access
(`sources["openverse"]`) is the canonical form and the only one that works
for a source whose name collides with a `Mapping` method (`get`,
`keys`, `values`, …).

### *class* illustration.TimeSpan(`*`, start, end)

Bases: `BaseModel`

A span of a media file, in seconds.

Maps onto an OTIO `TimeRange`, a schema.org `Clip` and a media-fragment
`#t=start,end`.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *exception* illustration.UnknownSourceError(name, known=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError), [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError)

A source name was requested that is not in the registry.

### *class* illustration.VideoResult(\*, provider, id, url, thumbnail_url=None, width=None, height=None, title=None, description=None, tags=<factory>, license=None, license_url=None, license_conditions=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=False, avg_color=None, query=None, score=None, raw=<factory>, media_type='video', duration_s=None, fps=None, has_audio=None, renditions=<factory>, poster_url=None, preview_frames=<factory>, moment=None, editorial_only=None, has_model_release=None, has_property_release=None, audio_policy=None)

Bases: [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

One normalized video hit from any provider.

Carries the [`MediaResult`](_autosummary/illustration.html.md#illustration.MediaResult) fields plus what is specific to footage.
`url` stays the best *progressive* rendition at search time, so a reader
of `.url` keeps working; `renditions` lists every encoding on offer.

The four `VIDEO_RIGHTS_FIELDS` are optional; `None` means \*not
recorded\*.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.blur_check(`*`, min_variance=100.0)

Reject blurry images via variance of the Laplacian (R2 §3; OpenCV-free).

The 3x3 Laplacian is applied with NumPy (no OpenCV) on the grayscale image;
a low response variance means few sharp edges, i.e. blur.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.brightness_check(`*`, min_brightness=0.1, max_brightness=0.95)

Reject near-black / blown-out images. Mean luminance, normalized to [0, 1].

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.cache_dir(`*`, ensure=False)

Directory for regenerable caches (the default search-result store).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### illustration.check_attributions(results)

Return the results whose `attribution` does not visibly name a licence.

`license_allowlist` gates on the *machine-readable* `license` field;
this is the companion audit for the *human-readable* `attribution`
string a credit roll actually renders. CC BY / CC BY-SA require the
licence to be identified in the credit — a licensed result with a
populated, correct `license` can still carry an `attribution` that is
just an author’s name (illustration#22, seen on ~4% of one Wikimedia
session’s hits), which silently breaches that condition if a consumer
renders `attribution` verbatim, as the package’s own guide tells them
to. This never rewrites or drops a result — it is read-only, for a
pipeline to review, log, or compose a fallback credit from `author` /
`license` / `license_url` for exactly the results it returns.

What counts as “naming the licence” depends on the licence. For the
CC BY family (`by`, `by-sa`, `by-nc`, …) the attribution must name
*that* licence (see [`illustration.licensing.licenses_named()`](_autosummary/illustration.licensing.html.md#illustration.licensing.licenses_named)), or
contain the result’s `license_url`: “© Jane Doe”, “Public domain”, or a
different CC code (e.g. “CC BY” for a `by-nc` image, which drops the NC
restriction) are all flagged. For any other licence, the looser
[`illustration.licensing.mentions_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.mentions_license) signal is used.

A result with no `license` at all is not flagged: there is nothing to
name, and it should already have been dropped by `license_allowlist` if
that matters to the caller.

```pycon
>>> a = ImageResult(provider="p", id="1", url="u", license="by-sa", attribution="Jane Doe")
>>> b = ImageResult(provider="p", id="2", url="u", license="by-sa",
...                  attribution="Jane Doe / CC BY-SA 4.0, via Wikimedia Commons")
>>> c = ImageResult(provider="p", id="3", url="u", license=None, attribution=None)
>>> [r.id for r in check_attributions([a, b, c])]
['1']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]

### illustration.check_requirements(provider, `*`, api_key=None)

Return the key for `provider`, raising if a *required* key is missing.

A provider with no entry in `PROVIDER_ENV_VARS` needs no key and
returns `None`. Otherwise a missing key raises
[`MissingCredentialError`](_autosummary/illustration.errors.html.md#illustration.errors.MissingCredentialError).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.check_rerank_requirements()

Raise [`RerankDependencyError`](_autosummary/illustration.html.md#illustration.RerankDependencyError) if the rerank extra isn’t installed.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.curate(beat, `*`, sources=None, n=12, budget=None, expander=None, refiner=None, grader=None, describe=None, scorer=None, checks=None, model=None, search_fn=None, fetch=None)

Curate the single best image for a narration `beat` via the CRAG loop.

* **Parameters:**
  * **beat** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The narration beat / scene description to illustrate.
  * **sources** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Source name(s) to search, or `None` for the default set.
  * **n** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Candidates requested per source per query (recall width).
  * **budget** ([`Budget`](_autosummary/illustration.curation.html.md#illustration.curation.Budget) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Hard loop bounds (defaults to [`Budget`](_autosummary/illustration.html.md#illustration.Budget)).
  * **refiner** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Query generation / refinement seams (default: `aix`).
  * **grader** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade)]]) – `(results, selection) -> Grade` (default [`score_grade()`](_autosummary/illustration.html.md#illustration.score_grade)).
  * **describe** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – VLM `(image, prompt) -> text` seam (default: `aix`).
  * **scorer** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – SigLIP-style `(beat, results) -> scores` reranker. `None` uses
    the local SigLIP scorer when its deps are present, else falls back to
    the rank-fused order.
  * **checks** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]]]) – Classical-CV pre-filter checks (default: dependency-aware set).
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – LLM model id passed to the default expander / refiner / describe.
  * **search_fn** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – `(query, *, source, n, ...) -> [ImageResult]` (default:
    [`illustration.search()`](_autosummary/illustration.html.md#illustration.search)). Inject a stub to test offline.
  * **fetch** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – Image fetch override for the pre-filters (test double).
* **Return type:**
  [`CurationResult`](_autosummary/illustration.curation.html.md#illustration.curation.CurationResult)
* **Returns:**
  A [`CurationResult`](_autosummary/illustration.html.md#illustration.CurationResult) — the accepted (or best-so-far) candidate, the
  full candidate set, the per-iteration trace, and the spend accounting.

### illustration.curate_sequence(beats, `*`, sources=None, n=12, per_beat=None, \*\*select_kwargs)

Curate a whole sequence: gather a candidate pool per beat, then select.

`per_beat` produces the candidate pool for one beat — a sequence of
[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) (default: a recall + SigLIP rerank
via [`illustration.search()`](_autosummary/illustration.html.md#illustration.search), so pools carry relevance `.score`). For
the full per-beat CRAG loop, unwrap the loop’s `Candidate` envelopes:
`per_beat=lambda b: [c.result for c in illustration.curate(b).candidates]`.
Remaining keyword args pass through to [`select_sequence()`](_autosummary/illustration.html.md#illustration.select_sequence).

* **Return type:**
  [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult)

### illustration.dedupe(results, \*, strategy='best', signature=None, threshold=None, quality=<function quality_key>)

`results` with same-subject duplicates collapsed, original order kept.

`strategy` is `"best"` (default — one image per subject, the largest),
`"all"` (group but keep everything, so a caller can choose), `"first"`
(keep the provider’s own pick), or any callable taking a
[`DuplicateGroup`](_autosummary/illustration.html.md#illustration.DuplicateGroup).

Order is the order of first appearance, so the top hit stays the top hit
even when a lower-ranked member of its group is the one kept.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]

### illustration.dedupe_paths(paths, \*, strategy='best', signature=None, threshold=None, quality=<function quality_key>)

The paths in `paths` with same-subject duplicates collapsed, order kept.

[`dedupe()`](_autosummary/illustration.html.md#illustration.dedupe) for a folder: same `strategy` vocabulary (`"best"`,
`"all"`, `"first"`, or a callable), same first-appearance ordering, and
the same no-fetch default as [`group_duplicate_paths()`](_autosummary/illustration.html.md#illustration.group_duplicate_paths). `"best"` keeps
the largest reproduction of each subject, which for a pool of stills is the
one a pan-and-zoom render can actually use.

Returns [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) objects, not [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) wrappers —
a caller who handed in paths wants paths back, and the wrapper carries no
information the file does not.

```pycon
>>> import pathlib, tempfile
>>> from PIL import Image
>>> tmp = pathlib.Path(tempfile.mkdtemp())
>>> picture = Image.linear_gradient("L").convert("RGB")
>>> picture.save(tmp / "small.png")
>>> picture.resize((512, 512)).save(tmp / "big.png")  # same picture, rescaled
>>> kept = dedupe_paths(
...     sorted(tmp.glob("*.png")), signature=local_signature(phash_signature)
... )
>>> [p.name for p in kept]
['big.png']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### illustration.default_search_store()

A `JsonFiles` store under `<cache_dir>/search` (created on demand).

* **Return type:**
  [`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### illustration.default_signature(\*\*kwargs)

The strongest signature whose dependencies are installed.

DINOv2 when `[dedupe]` is installed, pHash otherwise. pHash is always
available, so this never raises; check `Signature.subject_level` if
you need to know whether you got subject-level grouping or only raster
matching. `kwargs` (`field`, `fetch`) reach whichever tier is chosen,
so a caller can redirect *where the pixels come from* without knowing which
tier they got — see [`local_signature()`](_autosummary/illustration.html.md#illustration.local_signature).

[`siglip_signature()`](_autosummary/illustration.html.md#illustration.siglip_signature) is deliberately not in this chain. It needs the
same torch wheels as DINOv2 and is weaker at this job, so it can only ever
be chosen for a reason this function cannot see (the reranker has already
paid for its embeddings). It also has no `fetch` seam — it reads network
URLs only — so auto-selecting it would silently put [`local_signature()`](_autosummary/illustration.html.md#illustration.local_signature)
back on the network and drop the `kwargs` on the floor. Ask for it by name.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.default_sources(media='image')

The default source set for `media` (`"image"` or `"video"`).

Config `DFLT_SOURCES` (images) or `DFLT_VIDEO_SOURCES` (video), filtered to
registered, falling back to every registered source of that media if none of the
configured defaults are present, so the façade always has something to query
(`[]` when there is none).

```pycon
>>> default_sources("video")
['wikimedia_video']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.dinov2_signature(model='facebook/dinov2-small', `*`, field='thumbnail_url', fetch=None)

DINOv2 embeddings — the preferred tier for “is this the same thing?”.

Self-supervised, trained for invariance to crop and perturbation, and
stronger than caption-aligned encoders at fine-grained instance retrieval.
Uses the pooled CLS embedding and compares by cosine.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.display_license(value)

The conventional human spelling of a licence, for on-screen credit.

Unlike [`normalize_license()`](_autosummary/illustration.html.md#illustration.normalize_license) (a canonical code for *comparison*, with
the version stripped by design), this is for *display* — a credit line, a
video description, an attribution card — and works on the **recorded**
spelling rather than the normalised one, because the version is
information a normalised code deliberately drops and a credit arguably
should keep: `cc-by-sa-4.0` and a hypothetical `cc-by-sa-3.0` compare
equal under [`normalize_license()`](_autosummary/illustration.html.md#illustration.normalize_license) but are not the same licence to name
on screen.

Recognised Creative Commons / public-domain codes (the same vocabulary
[`normalize_license()`](_autosummary/illustration.html.md#illustration.normalize_license) produces) get the conventional spelling —
`"by-sa"` → `"CC BY-SA"`, `"cc0"` → `"CC0"`, `"pdm"` →
`"Public Domain Mark"` — with the recorded version appended if the input
carried one. This is presentation only: an input that does not resolve to
a known permission code is returned as recorded (whitespace collapsed,
case and version kept), never reinterpreted — it must still fail [`normalize_license()`](_autosummary/illustration.html.md#illustration.normalize_license)’s consumers
(e.g. [`illustration.schema.license_allowlist()`](_autosummary/illustration.schema.html.md#illustration.schema.license_allowlist)) exactly as before.

```pycon
>>> display_license("cc-by-sa-4.0")
'CC BY-SA 4.0'
>>> display_license("CC BY-SA 4.0")
'CC BY-SA 4.0'
>>> display_license("by-sa")           # no version in the recorded spelling
'CC BY-SA'
>>> display_license("cc0"), display_license("CC0 1.0")
('CC0', 'CC0 1.0')
>>> display_license("pd"), display_license("public domain")
('Public Domain Mark', 'Public Domain Mark')
>>> display_license("cc-by-nc-nd-4.0")  # restrictions survive, same as normalize_license
'CC BY-NC-ND 4.0'
>>> display_license("Pixabay License")  # not a CC/PD code -- shown, not invented
'Pixabay License'
>>> display_license("cc-0")  # whole-code alias: "-0" is not a version
'CC0'
>>> display_license("GFDL 1.3"), display_license("PD-US-expired")
('GFDL 1.3', 'PD-US-expired')
>>> display_license("http://creativecommons.org/licenses/by-sa/4.0/")
'CC BY-SA 4.0'
>>> display_license("http://rightsstatements.org/vocab/InC/1.0/")
'In Copyright'
>>> display_license(None) is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.expand_query(beat, `*`, n=3, expander=None, model=None, include_verbatim=True)

Expand a narration `beat` into a deduped list of image-search queries.

The verbatim beat is included first by default (so the literal phrasing is
never lost), followed by the expander’s suggestions. `expander` defaults to
an `aix.prompt_func()`-backed generator (built lazily); inject a
`beat -> [query, ...]` callable to override it or to test offline.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.export_otio(store, target=None)

Export the annotation store to OpenTimelineIO (needs `lacing[otio]`).

Thin passthrough to lacing’s OTIO adapter, so selections can flow into video
tools. Returns the bytes when `target` is None, else writes the file.

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.get_source(name)

Return the registered source named `name` (raises if unknown).

* **Return type:**
  [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

### illustration.group_duplicate_paths(paths, \*, signature=None, threshold=None, quality=<function quality_key>)

Partition image files on disk into groups of the same subject.

[`group_duplicates()`](_autosummary/illustration.html.md#illustration.group_duplicates) for a folder rather than a search — “here are 200
stills, which of them are the same picture?”. The motivating case is a
Ken Burns still pool assembled from several searches, where the same image
arrives twice under two provider ids and the film shows it twice.

The default `signature` is [`local_signature()`](_autosummary/illustration.html.md#illustration.local_signature), so \*\*nothing is
fetched\*\*: the strongest installed tier is wired to open the files directly.
That is a correctness property, not an optimisation — the generic path would
treat each `url` as an address and hand every image back as `None`,
which grouping reads as “unembeddable”, so a silently-networked default
would report *no duplicates at all* rather than failing.

Groups come back in first-appearance order, members best-first. Each member
is an [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) whose `url` is the path it came from
(`Path(member.url)`); use [`dedupe_paths()`](_autosummary/illustration.html.md#illustration.dedupe_paths) if you only want the
survivors.

Two copies of one picture and one different picture:

```pycon
>>> import pathlib, tempfile
>>> from PIL import Image
>>> tmp = pathlib.Path(tempfile.mkdtemp())
>>> stripes = Image.linear_gradient("L").convert("RGB")
>>> rings = Image.radial_gradient("L").convert("RGB")
>>> for name, image in [("a.png", stripes), ("a_copy.png", stripes),
...                     ("b.png", rings)]:
...     image.save(tmp / name)
>>> paths = sorted(tmp.glob("*.png"))
```

Pinning the pHash tier keeps this example offline and torch-free; drop the
`signature=` argument to get the strongest tier you have installed.

```pycon
>>> groups = group_duplicate_paths(
...     paths, signature=local_signature(phash_signature)
... )
>>> [sorted(pathlib.Path(m.url).name for m in g.members) for g in groups]
[['a.png', 'a_copy.png'], ['b.png']]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`DuplicateGroup`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)]

### illustration.group_duplicates(results, \*, signature=None, threshold=None, quality=<function quality_key>)

Partition `results` into groups of the same subject.

Single-linkage: A groups with C if A~B and B~C, even when A and C fall just
under the threshold themselves. That is the right shape here, because a run
of reproductions of one painting forms a chain — a colour original, an
engraving after it, and a re-scan of the engraving — where the ends can be
further apart than either is from the middle.

Groups come back in the order their best member first appears, and each
group’s members are sorted best-first by `quality`. An image whose
signature could not be computed is never grouped, so a fetch failure loses a
duplicate rather than silently merging two different pictures.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`DuplicateGroup`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)]

### illustration.hamming_distance(a, b)

Number of differing bits between two perceptual hashes.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### illustration.index_video_frames(videos, \*, store=None, sampler=<function storyboard_sampler>, scorer=None, model=None, refresh=False, batch=64)

Embed every frame of `videos` into the corpus; return what happened.

A video already in the store is skipped unless `refresh=True` (for a
YouTube URL, without fetching anything), so indexing a channel again only
does the new videos. A video that cannot be read or embedded (no
storyboard, unavailable, a corrupt sheet, a scorer error) is recorded in
`failed` with the reason, nothing is written for it, and the others go
on. Frames are embedded `batch` at a time as they are read, so a long
video never sits in memory whole.

* **Returns:**
  [ids], “skipped”: [ids], “failed”: {url: why},
  “frames”: number of frames embedded}\`\`; a video’s id is its
  `video_id`, else its URL.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### illustration.inspect_candidate(query, result, `*`, mode='caption', describe=None, model=None, max_tokens=None)

Inspect one candidate: a cheap caption (default) or a full rubric judge.

`mode="caption"` (the *Correct*-grade path) produces a one-sentence
caption from the thumbnail; `mode="judge"` (the *Ambiguous* path) delegates
to [`judge_candidate()`](_autosummary/illustration.html.md#illustration.judge_candidate). `describe` defaults to a lazy
`aix.describe_image()` bound to `model` and capped at
`max_tokens` (default `DFLT_CAPTION_MAX_TOKENS`).

* **Return type:**
  [`InspectReport`](_autosummary/illustration.inspection.html.md#illustration.inspection.InspectReport)

### illustration.judge_candidate(query, result, `*`, describe=None, model=None, max_tokens=None)

Score one candidate against `query` with a pointwise VLM rubric.

Uses the full-resolution image for accuracy. `describe` defaults to a lazy
`aix.describe_image()` capped at `max_tokens` (default
`DFLT_JUDGE_MAX_TOKENS`). The reply is parsed into a
[`RubricScore`](_autosummary/illustration.html.md#illustration.RubricScore) (`overall` = mean of the six dimensions); an
unparseable reply yields a neutral score flagged `parsed=False` so the loop
can treat it as ambiguous rather than wrongly accept or reject.

* **Return type:**
  [`InspectReport`](_autosummary/illustration.inspection.html.md#illustration.inspection.InspectReport)

### illustration.license_allowlist(results, `*`, allow=None)

Keep only results whose license is on the allowlist (R3’s license gate).

The mandatory per-file license-verification gate for commercial-adjacent
use: aggregators disclaim license accuracy, so callers should gate on a
known-good set. Both sides are run through
[`illustration.licensing.normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) first, so a provider’s own
spelling (`cc-by-sa-4.0` from Commons, `Pixabay License`) matches the
canonical code without the allowlist having to enumerate every dialect —
and without ever dropping an `nc`/`nd` restriction. Results with no
`license` are dropped (unknown == not allowed).

```pycon
>>> a = ImageResult(provider="p", id="1", url="u", license="cc0")
>>> b = ImageResult(provider="p", id="2", url="u", license="by-nc")
>>> c = ImageResult(provider="p", id="3", url="u", license=None)
>>> [r.id for r in license_allowlist([a, b, c])]
['1']
>>> [r.id for r in license_allowlist([a, b, c], allow={"by-nc"})]
['2']
```

Provider dialects pass the same gate:

```pycon
>>> w = ImageResult(provider="wikimedia", id="4", url="u", license="cc-by-sa-4.0")
>>> p = ImageResult(provider="pixabay", id="5", url="u", license="Pixabay License")
>>> nd = ImageResult(provider="wikimedia", id="6", url="u", license="cc-by-nd-4.0")
>>> [r.id for r in license_allowlist([w, p, nd])]
['4', '5']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]

### illustration.list_sources()

Sorted names of all registered sources.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.local_signature(tier=<function default_signature>, \*\*kwargs)

A signature that reads its pixels off the filesystem instead of the network.

The one seam the local-file entry points need. `tier` is the signature
factory to wire up — [`default_signature()`](_autosummary/illustration.html.md#illustration.default_signature) (strongest installed),
or name one to pin it (`local_signature(phash_signature)` for the
always-available raster tier, no model download).

Wiring rather than a new tier, because the *comparison* is identical for a
local file and a fetched one; only the byte source differs. That is already
a parameter — `field="url"` points the loader at the path we stored, and
`fetch=local_image` opens it — so there is no second code path to keep in
step, and no way for one image in a batch to be fetched over HTTP.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.make_param_translator(param_map, `*`, on_unsupported='ignore', source_name='')

Build a translator from a `param_map` (see module docstring).

`on_unsupported` governs what happens when a canonical param has no native
equivalent: `'ignore'` (drop silently, the graceful default), `'warn'`
(drop + [`warnings.warn()`](https://docs.python.org/3/library/warnings.html#warnings.warn)), or `'raise'` (raise `ValueError`).
Parameters whose value is `None` are skipped entirely (an unset filter).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

### illustration.make_phash_hasher(`*`, field='thumbnail_url', fetch=None)

A pHash hasher that fetches each result’s image once (cached for the pass).

Returns `result -> int | None` (None when the image can’t be fetched or
Pillow/NumPy aren’t installed), suitable as [`select_sequence()`](_autosummary/illustration.html.md#illustration.select_sequence)’s
`hasher` seam. The fetch is content-deduped within the pass.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)], [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### illustration.make_siglip_scorer(`*`, model='google/siglip2-base-patch16-224', cache=None, device=None, image_field='thumbnail_url')

Build a SigLIP `SiglipScorer` (raises if the extra is missing).

* **Return type:**
  [`SiglipScorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.SiglipScorer)

### illustration.normalize_license(value)

Fold a provider’s licence spelling onto one canonical, comparable code.

Lower-cases, unifies separators to `-`, strips a trailing version and a
leading `cc-`, then applies `LICENSE_ALIASES`. Returns `None` for
`None`/blank — an absent licence is never a code.

```pycon
>>> normalize_license("by-sa"), normalize_license("cc0"), normalize_license("CC0 1.0")
('by-sa', 'cc0', 'cc0')
>>> normalize_license("Pexels License"), normalize_license("  BY  ")
('pexels-license', 'by')
>>> normalize_license("public domain"), normalize_license("cc-by-3.0")
('pdm', 'by')
>>> normalize_license("cc-0")  # the version strip would otherwise eat "-0"
'cc0'
>>> normalize_license("")  is None
True
>>> normalize_license("http://creativecommons.org/licenses/by-sa/4.0/")
'by-sa'
>>> normalize_license("http://rightsstatements.org/vocab/InC/1.0/")  # never an open code
'rs-inc'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.nsfw_check(`*`, max_prob=0.5, classifier=None)

Hard-drop unsafe images (R2: NSFW is a non-negotiable drop).

`classifier` is `image -> nsfw_probability`; it defaults to the
Apache-2.0 `Falconsai/nsfw_image_detection` ViT (torch/transformers — the
`[rerank]` extra). Fails **closed**: a candidate whose image can’t be
fetched or classified is dropped, never passed.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.package_version()

The installed package version, or `'0+unknown'` if not installed.

```pycon
>>> isinstance(package_version(), str)
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### illustration.parse_media_result(obj)

Validate a dict (or pass through a model) into the right result type.

```pycon
>>> parse_media_result({"provider": "p", "id": "1", "url": "u"}).media_type
'image'
>>> parse_media_result({"provider": "p", "id": "1", "url": "u", "media_type": "video"}).media_type
'video'
```

* **Return type:**
  [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) | [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult)

### illustration.persist_sequence(result, `*`, store=None, actor='agent:illustration-curate', activity='infer', at_time=None)

Persist a [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult) as lacing annotations.

One `selections`-tier annotation per beat (machine choices), keyed on the
ordinal beat timeline. Returns the store (a fresh `lacing.MemoryStore` when
`store` is None). `at_time` (a `lacing.RationalTime`) overrides the
provenance timestamp — pass it for deterministic ordering in tests; defaults
to wall-clock `RationalTime.now()`.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.phash(image, `*`, hash_size=8, highfreq_factor=4)

A DCT perceptual hash of a PIL image, as a `hash_size**2`-bit integer.

The standard pHash: resize to grayscale, take the low-frequency DCT block,
threshold against its median (excluding the DC term), pack into bits.
Implemented with a NumPy DCT matrix so it needs only Pillow + NumPy.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### illustration.phash_signature(`*`, field='thumbnail_url', fetch=None)

Perceptual hash as ±1 bits — the always-available tier.

**Not subject-level.** It finds the same raster re-encoded, rescaled or
lightly cropped, and will not group two engravings after the same painting.
The threshold is the cosine image of `sequence.DFLT_PHASH_THRESHOLD`.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.prefilter(results, `*`, checks=None, field='thumbnail_url', fetch=None)

Run `checks` over `results`, keeping only candidates that pass all.

Checks run cheapest-first and **short-circuit** on the first failure, so a
candidate dropped on its (free) metadata never triggers an image fetch.
Images are fetched at most once per URL (in-memory, for this call only);
`fetch` overrides the fetch function (a test double avoids the network).
`checks` defaults to `default_checks()` (core CV + NSFW where its deps
are available).

Returns a [`PrefilterResult`](_autosummary/illustration.html.md#illustration.PrefilterResult) with the surviving `passed` results and
a [`PrefilterReport`](_autosummary/illustration.html.md#illustration.PrefilterReport) per input candidate.

* **Return type:**
  [`PrefilterResult`](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterResult)

### illustration.record_override(store, beat_index, chosen, `*`, beat=None, actor='user:director', reason=None, at_time=None)

Append a director override for `beat_index` (a new, superseding annotation).

Never mutates the machine’s annotation — the override is a fresh annotation on
the same beat, with `provenance.was_derived_from` pointing at the most-recent
prior selection (STAM-style append-only layering). Returns the new annotation.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.refine_query(beat, critique, `*`, refiner=None, model=None)

Refine a query for `beat` given a short `critique` of the last round.

`refiner` defaults to an `aix.prompt_func()`-backed refiner (lazy);
inject a `(beat, critique) -> query` callable to override or test offline.
Falls back to the verbatim beat if the refiner errors or returns nothing.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### illustration.register_source(source, `*`, name=None)

Register a source instance under `name` (default `source.name`).

Returns the source, so it can be used as `SRC = register_source(MySource())`.

* **Return type:**
  [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

### illustration.render_sequence_video(selections, `*`, saveas, durations=4.0, narration_audio=None, fps=30, style='push', output_aspect=None, image_loader=None, render=None)

Render chosen images into a single Ken-Burns film via `burns`.

`selections` may be a [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult), a
[`SequenceSelection`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceSelection), or a plain list of
[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult). Each image gets an auto motion
path (`burns.ken_burns_path`, alternating push/pull for rhythm) and its
`durations` slice; `narration_audio` (a pre-built track) is muxed in.
Beats with no chosen image are skipped.

Seams: `image_loader` fetches an image to a PIL image (default: the shared
cached fetch — `burns` decodes PIL, not URLs); `render` is the renderer
(default: `burns.ken_burns_film`) — inject a stub to test without ffmpeg.
Returns whatever `render` returns (the output path for the default).

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.require_image(obj, `*`, where='this function', strict=True)

Return `obj` if it is an [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult), else raise `TypeError`.

`strict=False` refuses only other [`MediaResult`](_autosummary/illustration.html.md#illustration.MediaResult) kinds (a video) and
lets a duck-typed stand-in through, for call sites that always took those.

The guard for image-only code paths. A [`VideoResult`](_autosummary/illustration.html.md#illustration.VideoResult) is not an
[`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) by design, but duck-typed code that reads `.url` would
take one without complaint and fetch a movie as a picture; this makes that
loud.

```pycon
>>> require_image(VideoResult(provider="p", id="1", url="u"), where="render")
Traceback (most recent call last):
...
TypeError: render expects an ImageResult, got VideoResult
```

* **Return type:**
  [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)

### illustration.requires_credentials(provider)

Decorator separating credential-checking from a function’s business logic.

Runs [`check_requirements()`](_autosummary/illustration.html.md#illustration.check_requirements) for `provider` before the wrapped function
body, so the function never inlines key handling. (The built-in sources call
[`check_requirements()`](_autosummary/illustration.html.md#illustration.check_requirements) directly; this decorator is the functional-style
equivalent for Layer-2 helpers.)

```pycon
>>> @requires_credentials("pexels")
... def fetch(): return "ok"
>>> with using_credentials(pexels="k"):
...     fetch()
'ok'
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)

### illustration.rerank(query, results, `*`, scorer=None, descending=True)

Re-score `results` against `query` and return them sorted by score.

Each returned [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) is a copy with `.score` populated.
`scorer` defaults to the SigLIP scorer (needs the `[rerank]` extra);
inject any `(query, results) -> scores` callable to use a different model
or a test double. An empty `results` returns `[]` without loading a model.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]

### illustration.resolve(result, `*`, source=None)

Complete a shortlisted `result` through its source’s `resolve` hook.

For what a second call provides (renditions, duration, a fresh signed URL):
ask it for the items a caller shortlisted or chose, not for every hit. The
source is `source`, else the one named `result.provider`. A source with
nothing to add returns the result as it is.

* **Return type:**
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

### illustration.resolve_api_key(provider, `*`, api_key=None)

Resolve the API key for `provider` by precedence, or `None` if absent.

Does not raise — callers that *require* a key use [`check_requirements()`](_autosummary/illustration.html.md#illustration.check_requirements).
Reads are non-interactive (never prompts).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.resolve_selection(store, beat_index)

The *active* selection body for a beat — the latest annotation wins.

Resolves machine choice vs. director override by provenance timestamp, so a
later override supersedes the machine’s choice without deleting it.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.resolved_selections(store)

The active selection body per beat index (resolved over all overrides).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### illustration.score_grade(results, selection)

The default, model-free grader — scale-robust via `ir.select` structure.

Maps the conservative selection’s *shape* (not an absolute score) onto CRAG’s
grade: nothing/abstained → Incorrect; a single dominant pick → Correct;
several comparable picks → Ambiguous. Because it reads relative structure, it
works regardless of the reranker’s score magnitude — the absolute quality bar
lives in the rubric (0-1), applied only on the Ambiguous path.

* **Return type:**
  [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade)

### illustration.search(query, `*`, n=10, source=None, orientation=None, size=None, safe=True, license_type=None, color=None, content_type=None, media='image', min_duration=None, max_duration=None, license_allow=False, license_refuse=(), rerank=False, dedupe='auto', provider_params=None, api_key=None, cache=True, refresh=False, \*\*provider_kwargs)

Search for up to `n` images (or videos) matching `query` from one or more sources.

* **Parameters:**
  * **query** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The free-text query (first positional; required).
  * **n** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of results wanted **per source** (default `DFLT_N`).
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A source name, list of names, or `None` for the default set
    of `media`. A named source must serve `media`.
  * **orientation** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `landscape` | `portrait` | `square`.
  * **size** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `large` | `medium` | `small` (minimum-size filter).
  * **safe** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Exclude mature content where the provider supports it (default True).
  * **license_type** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `commercial` | `all-cc` | `modification` | `all`
    (honored by providers with license filtering, e.g. Openverse).
  * **color** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A named color or `#hex` (Pexels, Pixabay).
  * **content_type** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `photo` | `illustration` | `vector` (Openverse,
    Pixabay; providers map/skip values they don’t support).
  * **media** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"image"` (default: `search("x")` is unchanged) or `"video"`.
    `"video"` with `source=None` queries the default video sources
    (`DFLT_VIDEO_SOURCES`: the keyless ones; name a keyed one, e.g.
    `source="pexels_video"`) and returns
    [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult)s. With none registered the
    result is `[]` and a [`NoSourcesWarning`](_autosummary/illustration.errors.html.md#illustration.errors.NoSourcesWarning)
    says why. The built-in `rerank=True` and `dedupe` are image-only and refused for video.
  * **min_duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Seconds, `media="video"` only. Applied by the
    façade to the assembled results, so the bound holds whatever the
    provider filters natively; a hit with no recorded duration is dropped
    (it cannot be shown to meet the bound). Not part of the cache identity.
    There is no over-fetch: with bounds, a search can return fewer than `n`.
  * **max_duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Seconds, `media="video"` only. Applied by the
    façade to the assembled results, so the bound holds whatever the
    provider filters natively; a hit with no recorded duration is dropped
    (it cannot be shown to meet the bound). Not part of the cache identity.
    There is no over-fetch: with bounds, a search can return fewer than `n`.
  * **license_allow** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – License gate (R3). `False` (default) = no gate; `True`
    = keep only commercial-safe licenses (CC0/PD/BY/BY-SA + Pexels);
    an iterable of license codes = keep only those. Aggregators disclaim
    license accuracy, so gate when commercial use matters.
  * **license_refuse** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Conditions you cannot meet, as codes of
    [`LICENSE_CONDITIONS`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_CONDITIONS) (e.g.
    `{"no-standalone-resale"}` to sell prints). Drops the hits whose
    licence sets one, and those whose conditions are not known. See
    [`without_conditions()`](_autosummary/illustration.schema.html.md#illustration.schema.without_conditions). Default: none. A code
    that does not exist is refused before anything is fetched.
  * **dedupe** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – Collapse same-subject duplicates (R4), keeping the best image
    of each subject. `"auto"` (default) dedupes only when the call
    already fetches images — i.e. when `rerank` is on — so a bare
    metadata search stays offline. `True` forces it and accepts a
    thumbnail fetch per result; `False` switches it off; a strategy
    name (`"best"` | `"all"` | `"first"`) or a
    `DuplicateGroup -> [ImageResult]` callable chooses what to keep.
    See [`illustration.duplicates`](_autosummary/illustration.duplicates.html.md#module-illustration.duplicates).
  * **rerank** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – Local cross-modal precision rerank (R1). `False` (default) =
    off; `True` = SigLIP-2 (needs the `illustration[rerank]` extra);
    a `(query, results) -> scores` callable = a custom scorer. Applied
    to the assembled results, which it re-scores (populating `.score`)
    and sorts. Use the recall→rerank pattern: `search(q, n=50,
    rerank=True)[:10]`.
  * **provider_params** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]]) – Per-source native params, e.g.
    `{"pexels": {"color": "blue"}}` — used when fanning out to multiple
    sources so each gets the right native overrides.
  * **api_key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – An explicit API key. **Single-source only** — raises if combined
    with multiple sources; use
    [`using_credentials()`](_autosummary/illustration.credentials.html.md#illustration.credentials.using_credentials) for keyed fan-out.
  * **cache** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`SearchCache`](_autosummary/illustration.caching.html.md#illustration.caching.SearchCache)) – `True` to use the default cache, `False` to bypass, or a
    [`SearchCache`](_autosummary/illustration.caching.html.md#illustration.caching.SearchCache) instance to inject one.
  * **refresh** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, ignore any cached entry and re-fetch (then re-store).
  * **\*\*provider_kwargs** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – Flat native params (escape-hatch rung 3a). \*\*Single-
    source only\*\* — raises if combined with multiple sources; use
    `provider_params={source: {...}}` for fan-out.
* **Returns:**
  for multiple
  sources the per-source lists are concatenated (up to `n × len(sources)`)
  and Layer-2 adds rank fusion via `ir`.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)] | [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]

```pycon
>>> isinstance(search.__doc__, str)
True
```

### illustration.search_cache_key(source, query, params)

Content-addressed SHA-256 key for `(source, query, params)`.

`params` should be the *normalized* request parameters (the canonical args
actually sent, including `n`), so two calls that differ only cosmetically
share a key.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### illustration.search_frames(text, `*`, store=None, scorer=None, model=None, k=10, per_video=3, min_gap_s=12.0, videos=None, index=None)

The `k` frames that best match `text`, best first.

Diversified, because the next frame of a match is usually a match too: at
most `per_video` hits per video, and two hits closer than `min_gap_s`
in one video are one scene (the better one is kept). `videos` limits the
search to those video ids (or URLs, for a video that has no id). Videos
indexed with another embedding model are skipped, with a warning. Pass
`index=FrameIndex.from_store(store)` to search a prebuilt stacked matrix
instead of reading the store (`store` is then not read).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FrameHit`](_autosummary/illustration.frames.html.md#illustration.frames.FrameHit)]

### illustration.select_sequence(per_beat_candidates, `*`, relevance=None, embed=None, hasher=None, shortlist=None, alpha=0.3, beta=0.5, phash_threshold=6, signature=None)

Choose one image per beat optimizing relevance + coherence − redundancy.

A greedy left-to-right pass: at each beat, pick the candidate maximizing
`rel + α·coherence(prev) − β·max_redundancy(chosen)`, excluding any
near-duplicate (pHash Hamming < `phash_threshold`) of an already-chosen
image. If *every* candidate for a beat is a near-duplicate, the constraint is
relaxed for that beat and the choice is flagged `forced_duplicate`.

Seams (all default to the lean in-house / M2b path, injectable for tests or
upgrades): `relevance` (default: candidate `.score` or 0), `embed`
(default: cached SigLIP embeddings via `[rerank]`; coherence/redundancy are
skipped when unavailable), `hasher` (default: in-house DCT pHash; dedup is
skipped when Pillow/NumPy are unavailable), `shortlist` (optional per-beat
pre-filter, e.g. an `apricot` submodular representative set).

`signature` upgrades the duplicate constraint from *same raster* to \*same
subject\* ([`illustration.duplicates`](_autosummary/illustration.duplicates.html.md#module-illustration.duplicates)). pHash cannot tell that four
nineteenth-century engravings after one portrait are one picture, and a
sequence that spends four beats on them is the failure this guards. When
given, it replaces the pHash test entirely — it strictly subsumes it.

* **Return type:**
  [`SequenceSelection`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceSelection)

### illustration.siglip_signature(model=None)

SigLIP image embeddings, reusing the reranker’s on-disk embedding cache.

Free if the pass already reranked — the vectors are the same ones. Looser
than DINOv2 for this job: a caption-aligned space puts “portrait of a woman
in eighteenth-century dress” close together whether or not it is the same
woman, so the threshold is set higher to compensate.

Network-only: the embeddings come from the reranker’s URL-keyed cache, so
unlike the other two tiers there is no `fetch` seam and this cannot read a
local file. That is why [`default_signature()`](_autosummary/illustration.html.md#illustration.default_signature) never returns it.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.to_search_hit(result)

Map an [`ImageResult`](_autosummary/illustration.html.md#illustration.ImageResult) to an `ir.SearchHit` for Layer-2 fusion.

The bridge into the `ir` retrieval substrate so the agentic layer can
`ir.fuse_hits` across providers. `ir` is imported here, not at module
top, to keep the base façade dependency-light. Identity follows ir’s
`(source, artifact_id)` keying: `source` is the provider and
`artifact_id` is the provider-native id. The image URL is placed under the
`path` metadata key so `SearchHit.pointer` (which scans
`ir.base.POINTER_KEYS`) resolves to it; the full normalized result rides
along in `metadata` too.

`score` is `0.0` for any hit not yet reranked (Layer 1 leaves
`ImageResult.score` as `None`) — rely on *rank*, not magnitude, until a
Layer-2 reranker populates it; `ir.fuse_hits` (RRF) is rank-based, so this
is correct for fusion.

### illustration.to_walkthru_document(selections, `*`, narration=None, durations=4.0, doc_id='illustration-storyboard', title=None)

Build a `walkthru.DemoDocument` from the selections (pure data, no render).

Emits one b-roll beat per chosen image (`poster` = the image URL,
`timing` from `durations`) and, if `narration` is given (one string per
beat), a narration track anchored to each beat. The consumer then runs
`walkthru.realize_narration` / `pace_steps_to_narration` / its renderer.
Beats with no chosen image are skipped. Needs the `[video]` extra.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.unregister_source(name)

Remove a source from the registry (no error if absent).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.using_credentials(\*\*provider_keys)

Bind per-request provider API keys for the duration of the `with` block.

Falsy values are ignored (so an optional request header passes straight
through). Bindings nest: an inner block overlays the outer.

```pycon
>>> with using_credentials(pexels="k1"):
...     with using_credentials(pexels="k2"):
...         inner = resolve_api_key("pexels")
...     outer = resolve_api_key("pexels")
>>> inner, outer
('k2', 'k1')
```

### illustration.without_conditions(results, refuse)

Drop the results whose licence sets a condition you cannot meet.

The second half of the licence gate: [`license_allowlist()`](_autosummary/illustration.html.md#illustration.license_allowlist) asks which licences are
acceptable, this asks what you plan to do. Selling prints? Refuse
`"no-standalone-resale"`. `refuse` takes [`LICENSE_CONDITIONS`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_CONDITIONS)
codes. A result whose conditions are not known is dropped too (unknown == not allowed),
and a code that does not exist is an error: it would refuse nothing, silently.

```pycon
>>> hits = [ImageResult(provider="p", id=i, url="u", license=i)
...         for i in ("cc0", "by", "pixabay-license", "rs-inc")]
>>> [r.id for r in without_conditions(hits, ["no-standalone-resale"])]
['cc0', 'by']
>>> [r.id for r in without_conditions(hits, [])]
['cc0', 'by', 'pixabay-license', 'rs-inc']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]

### Modules

| [`base`](_autosummary/illustration.base.html.md#module-illustration.base)                         | The provider plugin contract: [`RetrievalSource`](_autosummary/illustration.html.md#illustration.RetrievalSource).                   |
|--------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| [`caching`](_autosummary/illustration.caching.html.md#module-illustration.caching)                   | SHA-256 content-addressed caching of search results (the `falaw` recipe).                                         |
| [`cascade`](_autosummary/illustration.cascade.html.md#module-illustration.cascade)                   | Cheap-first relevance cascade: spend the expensive scorer only on what the cheap ones leave (#85, part of #37).   |
| [`cli`](_autosummary/illustration.cli.html.md#module-illustration.cli)                           | Command-line surface (thin `cw` wrappers over the library functions).                                             |
| [`config`](_autosummary/illustration.config.html.md#module-illustration.config)                     | Configuration: XDG directories and package-wide defaults (the SSOT).                                              |
| [`credentials`](_autosummary/illustration.credentials.html.md#module-illustration.credentials)           | API-key resolution (the `aix` credentials idiom + `falaw` BYO-key seam).                                          |
| [`curation`](_autosummary/illustration.curation.html.md#module-illustration.curation)                 | The bounded corrective-retrieval (CRAG) loop — Layer 2's heart (R2 §1).                                           |
| [`duplicates`](_autosummary/illustration.duplicates.html.md#module-illustration.duplicates)             | Group images that are the same **subject**, and keep the best one of each group.                                  |
| [`errors`](_autosummary/illustration.errors.html.md#module-illustration.errors)                     | The package exception hierarchy.                                                                                  |
| [`expansion`](_autosummary/illustration.expansion.html.md#module-illustration.expansion)               | Query expansion & refinement — the first node of the curation loop (R2 §1).                                       |
| [`facade`](_autosummary/illustration.facade.html.md#module-illustration.facade)                     | The façade: [`search()`](_autosummary/illustration.html.md#illustration.search) — one call over any registered provider(s). |
| [`frames`](_autosummary/illustration.frames.html.md#module-illustration.frames)                     | Text-to-frame search over a video corpus: find *where* in a set of videos something is.                           |
| [`frames_sources`](_autosummary/illustration.frames_sources.html.md#module-illustration.frames_sources)     | More ways into the frame corpus: frames from a local file, and a video's captions (#59).                          |
| [`inspection`](_autosummary/illustration.inspection.html.md#module-illustration.inspection)             | Candidate inspection — classical-CV pre-filters + VLM caption/judge (R2 §2-3).                                    |
| [`keyframes`](_autosummary/illustration.keyframes.html.md#module-illustration.keyframes)               | A few frames of a video hit, without downloading the video (#85, part of #37).                                    |
| [`licensing`](_autosummary/illustration.licensing.html.md#module-illustration.licensing)               | Licence-code normalisation — one vocabulary for four provider vocabularies.                                       |
| [`moments`](_autosummary/illustration.moments.html.md#module-illustration.moments)                   | Moment retrieval in long footage: which span of a video answers a narration beat (#86, part of #37).              |
| [`persistence`](_autosummary/illustration.persistence.html.md#module-illustration.persistence)           | Persist curation/selection decisions as `lacing` standoff annotations (R2 §6).                                    |
| [`providers`](_autosummary/illustration.providers.html.md#module-illustration.providers)               | Built-in provider sources, registered on import.                                                                  |
| [`registry`](_autosummary/illustration.registry.html.md#module-illustration.registry)                 | The open-closed source registry and the `sources` view.                                                           |
| [`reranking`](_autosummary/illustration.reranking.html.md#module-illustration.reranking)               | Local cross-modal rerank — the precision stage (research report R1 §3).                                           |
| [`schema`](_autosummary/illustration.schema.html.md#module-illustration.schema)                     | The normalized result schema — the single source of truth (Pydantic v2).                                          |
| [`schema_export`](_autosummary/illustration.schema_export.html.md#module-illustration.schema_export)       | Export the Python SSOT as committed JSON for the TypeScript twin (`ts/`).                                         |
| [`sequence`](_autosummary/illustration.sequence.html.md#module-illustration.sequence)                 | Sequence-level selection — the M4 domain core (research report R2 §5).                                            |
| [`shots`](_autosummary/illustration.shots.html.md#module-illustration.shots)                       | Cut a video into shots: the first step of moment retrieval (#84, part of #37).                                    |
| [`text`](_autosummary/illustration.text.html.md#module-illustration.text)                         | Small text helpers shared by the video-retrieval modules (words of a text, overlap with a query).                 |
| [`translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)           | Canonical → native parameter translation (the `denote` `param_map` idiom).                                        |
| [`video`](_autosummary/illustration.video.html.md#module-illustration.video)                       | Narration → Ken-Burns video hook — the M4 integration seam.                                                       |
| [`video_duplicates`](_autosummary/illustration.video_duplicates.html.md#module-illustration.video_duplicates) | Tell when two video hits are the same film, and where a clip sits in a longer one (#87, part of #37).             |


# _autosummary/illustration.base.html.md

# illustration.base

The provider plugin contract: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource).

Each image-search provider is a small subclass implementing a few hooks; the
base class supplies the uniform behaviour (canonical→native translation,
pagination to satisfy `n`, HTTP with a descriptive User-Agent, credential
checking, per-item normalization that never lets one bad item fail the search).
Adding a provider touches only a new subclass + one registration — never the
façade (open-closed).

A subclass declares class attributes (`name`, `endpoint`, `query_param`,
`page_param`, `per_page_param`, `max_per_page`, `min_per_page`,
`param_map`, `info`)
and implements three hooks: `_items()`, `_normalize()`, and
(if the provider needs a key) `_auth_headers()`.

See `illustration/providers/openverse.py` for the canonical example.

### Classes

| [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)(\*[, session])       | Abstract base for a pure image-search provider.                          |
|---------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`SourceInfo`](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)(name[, description, ...]) | Static, human-facing metadata about a source (for discovery + the gate). |

### *class* illustration.base.RetrievalSource(`*`, session=None)

Bases: [`ABC`](https://docs.python.org/3/library/abc.html#abc.ABC)

Abstract base for a pure image-search provider.

Subclasses set the class attributes below and implement `_items()` and
`_normalize()` (and `_auth_headers()` if the provider needs a key).
[`search()`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource.search) and [`raw_search()`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource.raw_search) are \*\*template methods — do not
override them\*\*: they enforce credential checks, canonical→native
translation, pagination (capped by `MAX_PAGES`), and per-item normalization
that skips rather than fails on a malformed item. Override a hook, not the
template, so a provider can never silently lose those guarantees.

#### api_user_agent *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= False*

Whether this API asks for (and its CORS preflight accepts) an
`Api-User-Agent` header. A browser cannot set `User-Agent`, and an
extra non-simple header makes it preflight, which a source that does not
list the header refuses; so the TS twin sends it to flagged sources only.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= ''*

Search endpoint URL. Required.

#### extra_hosts *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)* *= frozenset({})*

Other hosts of the SAME API this source may call through `_get(url=...)` (a
lookup that lives on a sibling host, e.g. an asset store). Empty by default: a
request goes only to [`endpoint`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource.endpoint)’s host, because the key rides on it. Set
it only for a source that sends no key (or whose key is valid on those hosts).

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= mappingproxy({})*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='', description='', requires_key=False, homepage=None, default_cacheable=True, license_note='', rate_limit='', tags=(), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 20*

Hard cap on results per page this provider allows.

#### min_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 1*

Floor on results per page this provider allows. Default 1 (no floor);
raise it for a provider that *rejects* a small page (Pixabay’s documented
minimum is 3), so `search(q, n=1)` asks for a page the API accepts and
the extra rows are trimmed by the `n` slice rather than 400-ing.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= ''*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= mappingproxy({})*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page_size'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

#### raw_search(`*`, api_key=None, \*\*native_params)

Hit the endpoint with zero translation — the deepest escape hatch.

`native_params` are passed through verbatim as the provider’s own
query parameters; the raw decoded JSON response is returned.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### resolve(result)

Complete a shortlisted `result` with what needs a second call.

The default is a no-op: the hit already carries everything. A provider
overrides it when renditions or a duration take another request (an asset
manifest, a metadata record) or when a signed rendition URL has expired.
It is called for the items a caller shortlists or chooses
([`illustration.resolve()`](_autosummary/illustration.html.md#illustration.resolve)), never per search hit. Never mutates
`result`; returns it as it is, or a completed copy.

* **Return type:**
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

#### search(query, `*`, n=10, api_key=None, native_params=None, \*\*canonical)

Search `query` and return up to `n` normalized `ImageResult`.

`canonical` are façade-canonical filters (see the façade `search` and
the design doc §2); each is translated to the provider’s native param via
`param_map`, degrading gracefully where unsupported. `native_params`
are raw provider-native params (the escape hatch) merged last, overriding
translated ones.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]

### *class* illustration.base.SourceInfo(name, description='', requires_key=False, homepage=None, default_cacheable=True, license_note='', rate_limit='', tags=tuple(), media_type='image')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Static, human-facing metadata about a source (for discovery + the gate).

#### media_type *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'image'*

`"image"` or `"video"` (one of
[`illustration.schema.MEDIA_TYPES`](_autosummary/illustration.schema.html.md#illustration.schema.MEDIA_TYPES)). A provider that serves both from
different endpoints is two sources, e.g. `pexels` and `pexels_video`,
so each subclass stays single-endpoint.

* **Type:**
  What the source returns


# _autosummary/illustration.caching.html.md

# illustration.caching

SHA-256 content-addressed caching of search results (the `falaw` recipe).

The cache key is a SHA-256 over the canonicalized JSON of
`(source, query, params, schema-version)`. Canonicalization
(`sort_keys=True`, `default=str`) makes the key invariant to dict order and
value types, so logically identical queries collapse to one entry. The
schema-version token ([`SEARCH_CACHE_SCHEMA`](_autosummary/illustration.config.html.md#illustration.config.SEARCH_CACHE_SCHEMA)) makes
invalidation *structural* — bump it and every old key is simply never hit again.

The store is an injectable `MutableMapping` (a `dol` store), defaulting to a
`JsonFiles` directory under the cache dir; swap it for S3/Redis/Mongo without
touching call sites.

```pycon
>>> store = {}                              # any MutableMapping works
>>> cache = SearchCache(store)
>>> k1 = search_cache_key("openverse", "dusk harbour", {"size": "large", "n": 10})
>>> k2 = search_cache_key("openverse", "dusk harbour", {"n": 10, "size": "large"})
>>> k1 == k2                                # dict order does not matter
True
>>> from illustration.schema import ImageResult
>>> _ = cache.put("openverse", "dusk harbour", {"n": 10},
...               [ImageResult(provider="openverse", id="1", url="u")])
>>> [r.id for r in cache.get("openverse", "dusk harbour", {"n": 10})]
['1']
>>> cache.get("openverse", "other", {"n": 10}) is None
True
```

### Functions

| [`search_cache_key`](_autosummary/illustration.caching.html.md#illustration.caching.search_cache_key)(source, query, params)   | Content-addressed SHA-256 key for `(source, query, params)`.        |
|--------------------------------------------------------------------------------------------|---------------------------------------------------------------------|
| [`default_search_store`](_autosummary/illustration.caching.html.md#illustration.caching.default_search_store)()                    | A `JsonFiles` store under `<cache_dir>/search` (created on demand). |

### Classes

| [`SearchCache`](_autosummary/illustration.caching.html.md#illustration.caching.SearchCache)([store])   | A thin read/write facade over an injectable `MutableMapping` store.   |
|-------------------------------------------------------------------------|-----------------------------------------------------------------------|

### *class* illustration.caching.SearchCache(store=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A thin read/write facade over an injectable `MutableMapping` store.

Values are stored as a small JSON envelope
`{schema, source, query, stored_at, results: [ImageResult.model_dump(), ...]}`.

#### get(source, query, params)

Return cached results for the key, or `None` on a miss.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### put(source, query, params, results)

Store `results` under the key; return the key.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### illustration.caching.default_search_store()

A `JsonFiles` store under `<cache_dir>/search` (created on demand).

* **Return type:**
  [`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### illustration.caching.search_cache_key(source, query, params)

Content-addressed SHA-256 key for `(source, query, params)`.

`params` should be the *normalized* request parameters (the canonical args
actually sent, including `n`), so two calls that differ only cosmetically
share a key.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/illustration.cascade.html.md

# illustration.cascade

Cheap-first relevance cascade: spend the expensive scorer only on what the cheap ones leave (#85, part of #37).

Whole-reel archives return many candidates, and the best judges (a vision model on keyframes, a VLM
reading a span) cost more per candidate than the search itself. A cascade runs the scorers
**cheapest first**, and each stage sees only the survivors of the one before:

1. **metadata text** ([`metadata_stage()`](_autosummary/illustration.cascade.html.md#illustration.cascade.metadata_stage)): the query’s words against the title, description and
   tags the provider returned: free;
2. **poster frame** ([`poster_stage()`](_autosummary/illustration.cascade.html.md#illustration.cascade.poster_stage)): the SigLIP reranker’s scorer on `poster_url`: one image
   (default: the package’s own scorer, the `[rerank]` extra, built on first use);
3. **keyframes** ([`keyframe_stage()`](_autosummary/illustration.cascade.html.md#illustration.cascade.keyframe_stage)): a few frames per candidate, max-pooled (“any part matches”).
   By default [`illustration.keyframes.keyframes_of()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.keyframes_of) finds them (the provider’s previews, a
   storyboard, or a few seeks into the smallest rendition) and SigLIP scores them; both are seams;
4. **judge** ([`judge_stage()`](_autosummary/illustration.cascade.html.md#illustration.cascade.judge_stage)): a VLM on the top-k only; the judge is the caller’s.

Every stage is a [`Stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.Stage): a scorer with the package’s `(query, items) -> scores` shape, a
`keep` (how many go on), an optional `min_score` floor and a `cost` per item. Each paid one is an
injectable seam, so tests run offline and a missing one is simply a stage that is not there.
[`run_cascade()`](_autosummary/illustration.cascade.html.md#illustration.cascade.run_cascade) stops before a stage the `budget` cannot pay for, and says so; a stage that
raises ends the run with the survivors so far (`on_error="stop"`, the package’s fail-soft rule) or
raises (`on_error="raise"`). Only outages are swallowed: a `TypeError`, `AttributeError`,
`NameError` or `ImportError` always raises, as does a scorer that returns the wrong number of scores.

**Which error costs more.** A relevant clip dropped by an early stage is gone for good; an irrelevant one
kept costs a later stage’s price for one more item. So the early stages are generous (a low floor, a wide
`keep`) and the narrow cut is left to the last, most accurate stage. The defaults in [`DFLT_KEEP`](_autosummary/illustration.cascade.html.md#illustration.cascade.DFLT_KEEP)
lean that way; they are starting points, not benchmarked.

```pycon
>>> from illustration.schema import VideoResult
>>> clips = [VideoResult(id=str(i), provider="p", url="https://e.org/v.webm", title=t)
...          for i, t in enumerate(["a red kite", "a blue whale", "kite festival"])]
>>> out = run_cascade("red kite", clips, [metadata_stage(keep=2)])
>>> [(c.item.id, c.scores["metadata"]) for c in out.ranked]
[('0', 1.0), ('2', 0.5)]
```

### Module Attributes

| [`DFLT_KEEP`](_autosummary/illustration.cascade.html.md#illustration.cascade.DFLT_KEEP)         | wide early, narrow late (see the module docstring for why).                   |
|--------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`SIGLIP_UNSCORABLE`](_autosummary/illustration.cascade.html.md#illustration.cascade.SIGLIP_UNSCORABLE) | What the package's SigLIP scorer gives an image it could not fetch or decode. |

### Functions

| [`judge_stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.judge_stage)(judge, \*[, keep, min_score, cost])    | A paid judge (a VLM reading the top windows) over the few that are left.                       |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------|
| [`keyframe_stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.keyframe_stage)([frames_of, scorer, keep, ...])     | The best of a few keyframes per result (max-pool: "any part matches").                         |
| [`metadata_stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.metadata_stage)(\*[, keep, min_score, text_scorer]) | The query's words against a result's title, description and tags: free, and the widest cut.    |
| [`poster_stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.poster_stage)([scorer, keep, min_score, ...])       | `scorer` (the SigLIP reranker's `(query, results) -> scores`) over each result's poster frame. |
| [`run_cascade`](_autosummary/illustration.cascade.html.md#illustration.cascade.run_cascade)(query, items, stages, \*[, ...])       | Run `stages` in order over `items`; each scores only what the previous kept.                   |

### Classes

| [`CascadeResult`](_autosummary/illustration.cascade.html.md#illustration.cascade.CascadeResult)(ranked, spent, counts[, ...])   | The survivors best first, what the stages did, and why the run ended.                    |
|------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`Cascaded`](_autosummary/illustration.cascade.html.md#illustration.cascade.Cascaded)(item, scores, last_stage)            | A surviving item, with the score each stage gave it and the last stage it was scored in. |
| [`Stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.Stage)(name, score[, keep, min_score, cost])   | One scorer of the cascade.                                                               |

### Exceptions

| [`StageContractError`](_autosummary/illustration.cascade.html.md#illustration.cascade.StageContractError)   | A stage broke its contract (the wrong number of scores): a bug in the stage, never swallowed.   |
|-----------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|

### *class* illustration.cascade.CascadeResult`T`(ranked, spent, counts, stopped_by=None, error=None, ran=())

Bases: [`Generic`](https://docs.python.org/3/library/typing.html#typing.Generic)[`T`]

The survivors best first, what the stages did, and why the run ended.

### *class* illustration.cascade.Cascaded`T`(item, scores, last_stage)

Bases: [`Generic`](https://docs.python.org/3/library/typing.html#typing.Generic)[`T`]

A surviving item, with the score each stage gave it and the last stage it was scored in.

### illustration.cascade.DFLT_KEEP *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [int](https://docs.python.org/3/builtins/functions.html#int)]* *= {'judge': 5, 'keyframes': 20, 'metadata': 200, 'poster': 60}*

wide early, narrow late (see the
module docstring for why).

* **Type:**
  How many candidates each stage lets through, by stage name

### illustration.cascade.SIGLIP_UNSCORABLE *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= -1.0*

What the package’s SigLIP scorer gives an image it could not fetch or decode.

### *class* illustration.cascade.Stage(name, score, keep=None, min_score=None, cost=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One scorer of the cascade.

### *exception* illustration.cascade.StageContractError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A stage broke its contract (the wrong number of scores): a bug in the stage, never swallowed.

### illustration.cascade.judge_stage(judge, `*`, keep=5, min_score=None, cost=20.0)

A paid judge (a VLM reading the top windows) over the few that are left.

* **Return type:**
  [`Stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.Stage)

### illustration.cascade.keyframe_stage(frames_of=None, scorer=None, `*`, keep=20, min_score=None, cost=5.0, workers=None)

The best of a few keyframes per result (max-pool: “any part matches”).

`frames_of(result)`: the images to look at, as objects `scorer` reads (for instance copies of
the result whose `thumbnail_url` is a frame); a result with none (or whose `frames_of` fails) scores
`None` and drops, and the failures are warned of, once, with how many and the first one. All
frames of all results go to `scorer` in one call (the query is embedded once).

Without them, the frames are [`illustration.keyframes.keyframes_of()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.keyframes_of)’s and the scorer
[`illustration.keyframes.frame_scorer()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.frame_scorer), which reads those (and is checked to be installed before
a frame is fetched): pass your own scorer with your own `frames_of`. `workers` results are looked
at at once: by default one for your `frames_of`, which may not be thread-safe, and
`illustration.keyframes.WORKERS` for the package’s (more than one runs them in threads, each
with the caller’s context, so bound credentials hold). An `ImportError` in your `frames_of` ends
the run; for the package’s, a missing package or program does so only when no result had a frame:
otherwise it is warned of, and costs the results that needed it. (A `partial` of
`keyframes_of`, to change its `n` or `sources`, counts as yours: give it its `workers`.)

* **Return type:**
  [`Stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.Stage)

### illustration.cascade.metadata_stage(\*, keep=200, min_score=None, text_scorer=<function word_overlap>)

The query’s words against a result’s title, description and tags: free, and the widest cut.

* **Return type:**
  [`Stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.Stage)

### illustration.cascade.poster_stage(scorer=None, `*`, keep=60, min_score=None, cost=1.0, unscorable=-1.0)

`scorer` (the SigLIP reranker’s `(query, results) -> scores`) over each result’s poster frame.

`scorer=None` is the package’s own ([`illustration.reranking.default_scorer()`](_autosummary/illustration.reranking.html.md#illustration.reranking.default_scorer), the `[rerank]`
extra), built on first use. A result is shown to the scorer with its poster as the image it reads
(`thumbnail_url`); one with no poster and no thumbnail is not shown at all and scores `None`
(the scorer would otherwise fall back to the video file’s own URL). A score equal to
`unscorable` (what SigLIP gives an image it could not fetch) also counts as `None`.

* **Return type:**
  [`Stage`](_autosummary/illustration.cascade.html.md#illustration.cascade.Stage)

### illustration.cascade.run_cascade(query, items, stages, `*`, budget=None, on_error='stop')

Run `stages` in order over `items`; each scores only what the previous kept.

The survivors come back in the order of the last stage that ran (best first, ties in the order the
stage before gave). A stage whose cost for its survivors would take the run past `budget` is not
run, nor any after it: the survivors of the stage before are returned and `stopped_by` names it. A
stage that keeps nothing ends the run (`"empty:<stage>"`). A stage that raises ends it too
(`"error:<stage>"`, with the message in `error`) unless `on_error="raise"`.

* **Return type:**
  [`CascadeResult`](_autosummary/illustration.cascade.html.md#illustration.cascade.CascadeResult)[`T`]


# _autosummary/illustration.cli.html.md

# illustration.cli

Command-line surface (thin `cw` wrappers over the library functions).

Business logic lives in the library; these functions only adapt it to the shell
and format output — the dispatch-to-interface pattern. Examples:

```default
illustration search "a stormy harbour at dusk" --n 10
illustration search "rusty bicycle" --source openverse --size large --json
illustration sources
illustration info openverse
```

### Functions

| [`search`](_autosummary/illustration.cli.html.md#illustration.cli.search)(query, \*[, n, source, orientation, ...])   | Search for images and print the results (one per line, or `--json`).     |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`curate`](_autosummary/illustration.cli.html.md#illustration.cli.curate)(beat, \*[, source, n, max_iter, ...])       | Curate the best image for a narration BEAT via the bounded CRAG loop.    |
| [`curate_sequence`](_autosummary/illustration.cli.html.md#illustration.cli.curate_sequence)(\*beats[, source, n, json])        | Choose the best image per narration BEAT across a sequence (cross-shot). |
| [`sources`](_autosummary/illustration.cli.html.md#illustration.cli.sources)()                                          | List the registered image sources.                                       |
| [`info`](_autosummary/illustration.cli.html.md#illustration.cli.info)(name)                                         | Show metadata for one source.                                            |
| [`export_schema`](_autosummary/illustration.cli.html.md#illustration.cli.export_schema)(\*[, out_dir])                       | Write the JSON contract the TypeScript twin (`ts/`) is generated from.   |

### illustration.cli.curate(beat, `*`, source=None, n=12, max_iter=3, model=None, json=False)

Curate the best image for a narration BEAT via the bounded CRAG loop.

Needs the optional `[curate]` extra (aix + ir) and provider/LLM API keys;
see the agentic-curation docs. Prints the accepted candidate (or the
best-so-far) and a one-line spend summary, or the full result with `--json`.

### illustration.cli.curate_sequence(\*beats, source=None, n=12, json=False)

Choose the best image per narration BEAT across a sequence (cross-shot).

Pass one quoted beat per argument. Optimizes relevance + cross-shot coherence
− redundancy with near-duplicate suppression (the M4 selection layer); needs
the [curate]/[rerank] extras for the full signal. Prints the chosen image per
beat, or the full result with –json.

### illustration.cli.export_schema(`*`, out_dir=None)

Write the JSON contract the TypeScript twin (`ts/`) is generated from.

Re-run after changing [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), a provider’s
declared vocabulary, the licence tables or a canned payload; commit the
result. `tests/test_schema_export.py` fails until you do. `out_dir`
defaults to this checkout’s `schema/`; outside a checkout it refuses.

### illustration.cli.info(name)

Show metadata for one source.

### illustration.cli.search(query, `*`, n=10, source=None, orientation=None, size=None, safe=True, license_type=None, json=False)

Search for images and print the results (one per line, or `--json`).

### illustration.cli.sources()

List the registered image sources.


# _autosummary/illustration.config.html.md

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

| [`PROJECT_URL`](_autosummary/illustration.config.html.md#illustration.config.PROJECT_URL)            | Where this project lives; the contact URL in the default User-Agent.                                                                           |
|-------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| [`CONTACT_ENV_VAR`](_autosummary/illustration.config.html.md#illustration.config.CONTACT_ENV_VAR)        | Environment variable holding an operator's own contact (an email or URL) for the User-Agent.                                                   |
| [`WIKIMEDIA_FETCH_WIDTH`](_autosummary/illustration.config.html.md#illustration.config.WIKIMEDIA_FETCH_WIDTH)  | Width (px) of the Wikimedia thumbnail bucket used when fetching bytes for real work.                                                           |
| [`DFLT_N`](_autosummary/illustration.config.html.md#illustration.config.DFLT_N)                 | Default number of results requested *per source*.                                                                                              |
| [`DFLT_DEDUPE`](_autosummary/illustration.config.html.md#illustration.config.DFLT_DEDUPE)            | Collapse same-subject duplicates in `search()`.                                                                                                |
| [`DFLT_DEDUPE_STRATEGY`](_autosummary/illustration.config.html.md#illustration.config.DFLT_DEDUPE_STRATEGY)   | the largest reproduction.                                                                                                                      |
| [`DFLT_SOURCES`](_autosummary/illustration.config.html.md#illustration.config.DFLT_SOURCES)           | Default source set used when `search(..., source=None)`.                                                                                       |
| [`DFLT_VIDEO_SOURCES`](_autosummary/illustration.config.html.md#illustration.config.DFLT_VIDEO_SOURCES)     | the keyless one, so a bare video search works out of the box and never fails for a missing key.                                                |
| [`DFLT_LICENSE_ALLOWLIST`](_autosummary/illustration.config.html.md#illustration.config.DFLT_LICENSE_ALLOWLIST) | Conservative default license allowlist for the (opt-in) license gate.                                                                          |
| [`HTTP_TIMEOUT`](_autosummary/illustration.config.html.md#illustration.config.HTTP_TIMEOUT)           | HTTP request timeout, seconds.                                                                                                                 |
| [`MAX_PAGES`](_autosummary/illustration.config.html.md#illustration.config.MAX_PAGES)              | Hard safety cap on how many pages a single `search` will fetch, so an unbounded `n` (or a misbehaving provider) can never loop forever.        |
| [`SEARCH_CACHE_SCHEMA`](_autosummary/illustration.config.html.md#illustration.config.SEARCH_CACHE_SCHEMA)    | Version token folded into every cache key, so a result-schema change invalidates the cache *structurally* (a new key) rather than by deletion. |

### Functions

| [`config_dir`](_autosummary/illustration.config.html.md#illustration.config.config_dir)(\*[, ensure])   | Directory for durable configuration (e.g. registered sources).           |
|-----------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`data_dir`](_autosummary/illustration.config.html.md#illustration.config.data_dir)(\*[, ensure])     | Directory for durable data.                                              |
| [`cache_dir`](_autosummary/illustration.config.html.md#illustration.config.cache_dir)(\*[, ensure])    | Directory for regenerable caches (the default search-result store).      |
| [`package_version`](_autosummary/illustration.config.html.md#illustration.config.package_version)()          | The installed package version, or `'0+unknown'` if not installed.        |
| [`user_agent`](_autosummary/illustration.config.html.md#illustration.config.user_agent)(\*[, contact])  | A policy-compliant User-Agent: `name/version (contact) library/version`. |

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
Entries are compared *after* [`illustration.licensing.normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license)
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
[`CONTACT_ENV_VAR`](_autosummary/illustration.config.html.md#illustration.config.CONTACT_ENV_VAR) environment variable (an operator’s own email or
URL), else the project URL.

```pycon
>>> user_agent().startswith('illustration/')
True
>>> user_agent(contact='ops@example.org')
'illustration/... (https://github.com/reeleehq/illustration; ops@example.org) ...'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/illustration.credentials.html.md

# illustration.credentials

API-key resolution (the `aix` credentials idiom + `falaw` BYO-key seam).

A source that needs a key (e.g. Pexels) resolves it with this precedence:

1. an explicit `api_key=` argument,
2. a per-request binding via [`using_credentials()`](_autosummary/illustration.credentials.html.md#illustration.credentials.using_credentials) (a `ContextVar` — the
   “bring-your-own-key” seam a web backend uses without threading a credential
   argument through every call),
3. the provider’s environment variable (see [`PROVIDER_ENV_VARS`](_autosummary/illustration.credentials.html.md#illustration.credentials.PROVIDER_ENV_VARS)),
4. a `config2py` config store keyed by the env-var name.

Missing keys raise an informative [`MissingCredentialError`](_autosummary/illustration.errors.html.md#illustration.errors.MissingCredentialError)
(naming *which* key, *how* to set it, *where* to get one) — values are never logged.

```pycon
>>> with using_credentials(pexels="secret-123"):
...     resolve_api_key("pexels")
'secret-123'
>>> resolve_api_key("openverse") is None      # no key needed; none configured
True
```

### Module Attributes

| [`PROVIDER_ENV_VARS`](_autosummary/illustration.credentials.html.md#illustration.credentials.PROVIDER_ENV_VARS)         | Provider name -> the environment variable that holds its API key.             |
|----------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`PROVIDER_CONSOLE_URLS`](_autosummary/illustration.credentials.html.md#illustration.credentials.PROVIDER_CONSOLE_URLS)     | Provider name -> where a user obtains a key (shown in the missing-key error). |
| [`PROVIDER_CREDENTIAL_ALIAS`](_autosummary/illustration.credentials.html.md#illustration.credentials.PROVIDER_CREDENTIAL_ALIAS) | its name -> the name its key is bound, stored and looked up under.            |

### Functions

| [`credential_name`](_autosummary/illustration.credentials.html.md#illustration.credentials.credential_name)(provider)                   | The name `provider`'s API key lives under (itself, unless it shares one).                                           |
|----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------|
| [`resolve_api_key`](_autosummary/illustration.credentials.html.md#illustration.credentials.resolve_api_key)(provider, \*[, api_key])    | Resolve the API key for `provider` by precedence, or `None` if absent.                                              |
| [`check_requirements`](_autosummary/illustration.credentials.html.md#illustration.credentials.check_requirements)(provider, \*[, api_key]) | Return the key for `provider`, raising if a *required* key is missing.                                              |
| [`requires_credentials`](_autosummary/illustration.credentials.html.md#illustration.credentials.requires_credentials)(provider)              | Decorator separating credential-checking from a function's business logic.                                          |
| [`using_credentials`](_autosummary/illustration.credentials.html.md#illustration.credentials.using_credentials)(\*\*provider_keys)        | Bind per-request provider API keys for the duration of the `with` block.                                            |
| [`current_credentials`](_autosummary/illustration.credentials.html.md#illustration.credentials.current_credentials)()                       | The provider keys currently bound by [`using_credentials()`](_autosummary/illustration.credentials.html.md#illustration.credentials.using_credentials) (a copy). |

### illustration.credentials.PROVIDER_CONSOLE_URLS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'europeana_video': 'https://pro.europeana.eu/page/get-api', 'pexels': 'https://www.pexels.com/api/new/', 'pixabay': 'https://pixabay.com/api/docs/'}*

Provider name -> where a user obtains a key (shown in the missing-key error).

### illustration.credentials.PROVIDER_CREDENTIAL_ALIAS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'pexels_video': 'pexels', 'pixabay_video': 'pixabay'}*

its
name -> the name its key is bound, stored and looked up under. The one place
that says so: key resolution, the missing-key error and the schema export all
read it through [`credential_name()`](_autosummary/illustration.credentials.html.md#illustration.credentials.credential_name).

* **Type:**
  A source that shares another source’s credential (one account, one key)

### illustration.credentials.PROVIDER_ENV_VARS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'europeana_video': 'EUROPEANA_API_KEY', 'pexels': 'PEXELS_API_KEY', 'pixabay': 'PIXABAY_API_KEY'}*

Provider name -> the environment variable that holds its API key.
Appendable: add a row when a new keyed provider is registered.

### illustration.credentials.check_requirements(provider, `*`, api_key=None)

Return the key for `provider`, raising if a *required* key is missing.

A provider with no entry in [`PROVIDER_ENV_VARS`](_autosummary/illustration.credentials.html.md#illustration.credentials.PROVIDER_ENV_VARS) needs no key and
returns `None`. Otherwise a missing key raises
[`MissingCredentialError`](_autosummary/illustration.errors.html.md#illustration.errors.MissingCredentialError).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.credentials.credential_name(provider)

The name `provider`’s API key lives under (itself, unless it shares one).

```pycon
>>> credential_name("pexels_video"), credential_name("pixabay_video")
('pexels', 'pixabay')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### illustration.credentials.current_credentials()

The provider keys currently bound by [`using_credentials()`](_autosummary/illustration.credentials.html.md#illustration.credentials.using_credentials) (a copy).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### illustration.credentials.requires_credentials(provider)

Decorator separating credential-checking from a function’s business logic.

Runs [`check_requirements()`](_autosummary/illustration.credentials.html.md#illustration.credentials.check_requirements) for `provider` before the wrapped function
body, so the function never inlines key handling. (The built-in sources call
[`check_requirements()`](_autosummary/illustration.credentials.html.md#illustration.credentials.check_requirements) directly; this decorator is the functional-style
equivalent for Layer-2 helpers.)

```pycon
>>> @requires_credentials("pexels")
... def fetch(): return "ok"
>>> with using_credentials(pexels="k"):
...     fetch()
'ok'
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)

### illustration.credentials.resolve_api_key(provider, `*`, api_key=None)

Resolve the API key for `provider` by precedence, or `None` if absent.

Does not raise — callers that *require* a key use [`check_requirements()`](_autosummary/illustration.credentials.html.md#illustration.credentials.check_requirements).
Reads are non-interactive (never prompts).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.credentials.using_credentials(\*\*provider_keys)

Bind per-request provider API keys for the duration of the `with` block.

Falsy values are ignored (so an optional request header passes straight
through). Bindings nest: an inner block overlays the outer.

```pycon
>>> with using_credentials(pexels="k1"):
...     with using_credentials(pexels="k2"):
...         inner = resolve_api_key("pexels")
...     outer = resolve_api_key("pexels")
>>> inner, outer
('k2', 'k1')
```


# _autosummary/illustration.curation.html.md

# illustration.curation

The bounded corrective-retrieval (CRAG) loop — Layer 2’s heart (R2 §1).

Turns a high-recall provider search into a single vetted candidate for one
narration beat, self-correcting across a *hard-bounded* number of rounds. The
shape is CRAG [Yan et al. 2024]: retrieve → grade → conditionally re-query —
wrapped in a controller whose stop conditions are enforced \*\*in code, not
prompts\*\*. That distinction is the whole point: the cautionary tale R2 cites is a
multi-agent loop that ran 11 days and cost $47k because it had cost *alerts* but
no cost *enforcement*. Here, [`Budget`](_autosummary/illustration.curation.html.md#illustration.curation.Budget) caps (max iterations, per-call-type
ceilings, accept threshold, optional cost ceiling) are checked before every paid
call.

The pipeline per iteration:

```default
expand → search (fan-out) → ir.fuse_hits (provider merge/dedup, rank-based)
       → prefilter (classical CV) → rerank (SigLIP) → ir.select
       → grade {Correct | Ambiguous | Incorrect}
       → Correct: caption + accept · Ambiguous: VLM judge · Incorrect: refine
```

Cost discipline (R2, in impact order): the classical-CV prefilter gates before
any VLM token is spent; *Correct* uses a cheap caption and *Ambiguous* escalates
to the rubric judge only when the cheap signal is unsure; everything is bounded.

Every expensive seam is injectable — `search_fn`, `expander`/`refiner`,
`scorer` (SigLIP), `describe` (the VLM), `grader`, `checks` — so the loop
runs end-to-end **offline** with stubs and never spends on a paid API in a test.

```pycon
>>> # offline: stub search + scorer + a generous-enough budget -> one round
>>> from illustration.schema import ImageResult
>>> cands = [ImageResult(provider="p", id=str(i), url=f"u{i}", width=900, height=600)
...          for i in range(3)]
>>> res = curate(
...     "a stormy harbour at dusk",
...     expander=lambda beat: [],                       # no expansion
...     search_fn=lambda q, **kw: cands,                # canned recall
...     checks=[],                                      # skip CV (no fetch)
...     scorer=lambda beat, rs: [0.9, 0.4, 0.2],        # canned relevance
...     describe=lambda image, prompt: "a harbour",     # canned VLM (no API)
... )
>>> res.accepted, res.best.result.id, res.grade
(True, '0', 'correct')
```

The example is `+SKIP`-ed under `--doctest-modules` because it exercises the
`ir` fan-in, which ships in the optional `[curate]` extra (absent in the
base / CI install). `tests/test_curation.py` covers this path in full under
`importorskip("ir")`.

### Module Attributes

| [`DFLT_CURATE_N`](_autosummary/illustration.curation.html.md#illustration.curation.DFLT_CURATE_N)   | Default candidates requested *per source* for the recall stage.                                             |
|------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------|
| [`Grader`](_autosummary/illustration.curation.html.md#illustration.curation.Grader)          | A grader maps (reranked results, ir.Selection) -> a [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade). |

### Functions

| [`curate`](_autosummary/illustration.curation.html.md#illustration.curation.curate)(beat, \*[, sources, n, budget, ...])   | Curate the single best image for a narration `beat` via the CRAG loop.   |
|------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`score_grade`](_autosummary/illustration.curation.html.md#illustration.curation.score_grade)(results, selection)               | The default, model-free grader — scale-robust via `ir.select` structure. |

### Classes

| [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade)(\*values)                               | CRAG's three-way retrieval grade (R2 §1).                              |
|------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| [`Budget`](_autosummary/illustration.curation.html.md#illustration.curation.Budget)([max_iter, max_search_calls, ...])     | Hard loop bounds — the safety net, enforced in controller code (R2).   |
| [`Candidate`](_autosummary/illustration.curation.html.md#illustration.curation.Candidate)(\*, result[, score, caption, ...])  | One scored (and optionally inspected) candidate.                       |
| [`IterationRecord`](_autosummary/illustration.curation.html.md#illustration.curation.IterationRecord)(\*, iteration, queries, ...)  | One iteration of the loop — the run-log R2 requires for observability. |
| [`CurationResult`](_autosummary/illustration.curation.html.md#illustration.curation.CurationResult)(\*, beat, best, accepted, ...) | The outcome of curating one beat.                                      |

### *class* illustration.curation.Budget(max_iter=3, max_search_calls=8, max_caption_calls=12, max_judge_calls=8, accept_threshold=0.62, correct_min_score=None, select_max_k=3, select_rel=0.9, min_score=None, max_cost=None, cost_estimator=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Hard loop bounds — the safety net, enforced in controller code (R2).

Counts and iterations are the deterministic, provider-independent caps. The
optional `cost_estimator` / `max_cost` overlay lets a caller add a money
ceiling on top; with no estimator the call/iteration caps alone bound spend.

#### accept_threshold *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.62*

Rubric `overall` (0-1) at/above which a judged candidate is accepted.

#### correct_min_score *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Optional absolute relevance floor below which a *Correct*-graded dominant
candidate is escalated to the VLM judge instead of auto-accepted. `None`
(default) keeps the cheap fast-path; set it (on the reranker’s score scale)
when a dominant-but-weak top must still be rubric-verified.

#### cost_estimator *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[Callable](https://docs.python.org/3/library/typing.html#typing.Callable)[[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)], [float](https://docs.python.org/3/builtins/functions.html#float)]]* *= None*

`(call_type, info) -> cost` estimate; `call_type` in
{“search”, “caption”, “judge”}.

#### max_cost *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Optional money ceiling overlay. The count/iteration caps above are the
strict hard bound; `max_cost` is a *soft* ceiling — the run halts once
accrued `est_cost` reaches it, so the one call already decided upon may
push the total slightly past `max_cost` (effective bound ≈ `max_cost` +
one call’s estimate).

#### max_search_calls *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 8*

Cap on individual `(query, source)` search requests across the whole run.

#### min_score *: [float](https://docs.python.org/3/builtins/functions.html#float) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

Optional absolute relevance floor for `ir.select` abstention. `None` =
relative-only (the loop’s quality bar lives in the rubric, which is 0-1).

#### select_max_k *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 3*

`ir.select` tuning for the grade (conservative selector).

### *class* illustration.curation.Candidate(`*`, result, score=None, caption=None, rubric=None, rationale=None)

Bases: `BaseModel`

One scored (and optionally inspected) candidate.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### *property* quality *: [float](https://docs.python.org/3/builtins/functions.html#float)*

the rubric overall if judged, else 0.

* **Type:**
  A 0-1 comparable quality

### *class* illustration.curation.CurationResult(\*, beat, best, accepted, grade, reason, candidates=<factory>, trace=<factory>, spend=<factory>)

Bases: `BaseModel`

The outcome of curating one beat.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.curation.DFLT_CURATE_N *= 12*

Default candidates requested *per source* for the recall stage.

### *class* illustration.curation.Grade(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

CRAG’s three-way retrieval grade (R2 §1).

### illustration.curation.Grader

A grader maps (reranked results, ir.Selection) -> a [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade).

alias of `Callable`[[[`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade)]

### *class* illustration.curation.IterationRecord(`*`, iteration, queries, n_candidates, n_passed, grade, action, best_score=None, search_calls=0, caption_calls=0, judge_calls=0, notes='')

Bases: `BaseModel`

One iteration of the loop — the run-log R2 requires for observability.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.curation.curate(beat, `*`, sources=None, n=12, budget=None, expander=None, refiner=None, grader=None, describe=None, scorer=None, checks=None, model=None, search_fn=None, fetch=None)

Curate the single best image for a narration `beat` via the CRAG loop.

* **Parameters:**
  * **beat** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The narration beat / scene description to illustrate.
  * **sources** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Source name(s) to search, or `None` for the default set.
  * **n** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Candidates requested per source per query (recall width).
  * **budget** ([`Budget`](_autosummary/illustration.curation.html.md#illustration.curation.Budget) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Hard loop bounds (defaults to [`Budget`](_autosummary/illustration.curation.html.md#illustration.curation.Budget)).
  * **refiner** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Query generation / refinement seams (default: `aix`).
  * **grader** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)], [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade)]]) – `(results, selection) -> Grade` (default [`score_grade()`](_autosummary/illustration.curation.html.md#illustration.curation.score_grade)).
  * **describe** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – VLM `(image, prompt) -> text` seam (default: `aix`).
  * **scorer** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – SigLIP-style `(beat, results) -> scores` reranker. `None` uses
    the local SigLIP scorer when its deps are present, else falls back to
    the rank-fused order.
  * **checks** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]]]) – Classical-CV pre-filter checks (default: dependency-aware set).
  * **model** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – LLM model id passed to the default expander / refiner / describe.
  * **search_fn** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – `(query, *, source, n, ...) -> [ImageResult]` (default:
    [`illustration.search()`](_autosummary/illustration.html.md#illustration.search)). Inject a stub to test offline.
  * **fetch** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – Image fetch override for the pre-filters (test double).
* **Return type:**
  [`CurationResult`](_autosummary/illustration.curation.html.md#illustration.curation.CurationResult)
* **Returns:**
  A [`CurationResult`](_autosummary/illustration.curation.html.md#illustration.curation.CurationResult) — the accepted (or best-so-far) candidate, the
  full candidate set, the per-iteration trace, and the spend accounting.

### illustration.curation.score_grade(results, selection)

The default, model-free grader — scale-robust via `ir.select` structure.

Maps the conservative selection’s *shape* (not an absolute score) onto CRAG’s
grade: nothing/abstained → Incorrect; a single dominant pick → Correct;
several comparable picks → Ambiguous. Because it reads relative structure, it
works regardless of the reranker’s score magnitude — the absolute quality bar
lives in the rubric (0-1), applied only on the Ambiguous path.

* **Return type:**
  [`Grade`](_autosummary/illustration.curation.html.md#illustration.curation.Grade)


# _autosummary/illustration.duplicates.html.md

# illustration.duplicates

Group images that are the same **subject**, and keep the best one of each group.

The failure this exists for: a search for “Elizabeth Schuyler Hamilton” returns
five different files — a colour painting, three nineteenth-century engravings
after it, and a library’s re-scan of one of the engravings. Five distinct ids,
five distinct byte-streams, five distinct pixel layouts. To a viewer they are
*the same picture of the same woman*, and a film that uses four of them looks
like it ran out of pictures. Exactly that shipped in a real episode.

`sequence` already suppresses near-duplicates with a DCT perceptual hash, and
that is the right tool for a different job: pHash catches a re-encode, a rescale,
a re-crop — images that are the same *raster*. It does not catch two engravings
made by different hands after the same sitting, because those genuinely differ
pixel by pixel. Telling those apart needs a model that has learned what a picture
is *of*.

## Three signature tiers, strongest first

[`default_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.default_signature) picks the strongest *automatic* one whose dependencies
are actually installed — DINOv2, else pHash — so the behaviour degrades rather
than breaking. Only the first two are `subject_level`; a caller that needs the
real thing can check `Signature.subject_level` and say so rather than
silently getting less. SigLIP is opt-in by name: it needs the same wheels as
DINOv2 and is weaker here, so it is worth asking for only when the reranker has
already paid for its embeddings — and it reads network URLs only.

Self-supervised descriptors beat text-aligned ones here — DINOv2 is trained to
be invariant to crop and perturbation and is consistently better at fine-grained
instance retrieval than CLIP-family encoders, which are optimised to match
*captions* and therefore pull “any portrait of a woman in period dress” close
together. That is why DINOv2 is the preferred tier and SigLIP only a fallback
for a caller who already has its vectors.

## One similarity measure

Every signature produces an L2-normalised vector and everything is compared by
**cosine**, including the perceptual hash — its bits become ±1, for which cosine
is an exact affine image of Hamming distance (`cos = 1 - 2·d/bits`). So one
threshold semantic covers all three tiers, and each [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature) carries
the threshold that is right for *it* rather than leaving the caller to guess.

## Search results or files on disk

The same question gets asked of a folder — “here are 200 stills, which of them
are the same picture?” — so the path pair mirrors the result pair exactly, and
the only difference is where the pixels are read from. That difference is a
parameter, not a code path: [`local_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.local_signature) points the chosen tier’s
loader at the file instead of at a URL, so a local dedupe touches no network.

Usage:

```default
from illustration.duplicates import dedupe, group_duplicates
from illustration.duplicates import dedupe_paths, group_duplicate_paths

keep = dedupe(results)                  # best of each group, order preserved
groups = group_duplicates(results)      # or inspect the grouping yourself

keep = dedupe_paths(folder.glob("*.jpg"))       # -> the surviving Paths
groups = group_duplicate_paths(folder.glob("*.jpg"))
```

### Module Attributes

| [`DFLT_STRATEGY`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DFLT_STRATEGY)        | What to do with a group by default.                            |
|-----------------------------------------------------------------------|----------------------------------------------------------------|
| [`DUPLICATE_STRATEGIES`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DUPLICATE_STRATEGIES) | Named reductions of a group to the images a consumer receives. |

### Functions

| [`dedupe`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.dedupe)(results, \*[, strategy, signature, ...])    | `results` with same-subject duplicates collapsed, original order kept.                              |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| [`dedupe_paths`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.dedupe_paths)(paths, \*[, strategy, ...])           | The paths in `paths` with same-subject duplicates collapsed, order kept.                            |
| [`default_signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.default_signature)(\*\*kwargs)                      | The strongest signature whose dependencies are installed.                                           |
| [`shared_signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.shared_signature)()                                 | [`default_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.default_signature), constructed once per process. |
| [`dinov2_signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.dinov2_signature)([model, field, fetch])            | DINOv2 embeddings — the preferred tier for "is this the same thing?".                               |
| [`group_duplicates`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.group_duplicates)(results, \*[, signature, ...])    | Partition `results` into groups of the same subject.                                                |
| [`group_duplicate_paths`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.group_duplicate_paths)(paths, \*[, signature, ...]) | Partition image files on disk into groups of the same subject.                                      |
| [`local_signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.local_signature)([tier])                            | A signature that reads its pixels off the filesystem instead of the network.                        |
| [`phash_signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.phash_signature)(\*[, field, fetch])                | Perceptual hash as ±1 bits — the always-available tier.                                             |
| [`quality_key`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.quality_key)(result)                                | Sort key for "best of the group", descending.                                                       |
| [`siglip_signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.siglip_signature)([model])                          | SigLIP image embeddings, reusing the reranker's on-disk embedding cache.                            |

### Classes

| [`DuplicateGroup`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)(members[, signature])     | Images judged to be the same subject, best first.                             |
|-------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)(name, embed, threshold[, ...]) | A way of turning images into comparable vectors, and when to call it a match. |

### illustration.duplicates.DFLT_STRATEGY *= 'best'*

What to do with a group by default.

### illustration.duplicates.DUPLICATE_STRATEGIES *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Callable](https://docs.python.org/3/library/typing.html#typing.Callable)[[[DuplicateGroup](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)], [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[ImageResult](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]]]* *= {'all': <function \_strategy_all>, 'best': <function \_strategy_best>, 'first': <function \_strategy_first>}*

Named reductions of a group to the images a consumer receives. Add to this
mapping to register another, or pass a callable directly to [`dedupe()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.dedupe).

### *class* illustration.duplicates.DuplicateGroup(members, signature='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Images judged to be the same subject, best first.

#### *property* best *: [ImageResult](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)*

The member a consumer should get — highest quality of the group.

### *class* illustration.duplicates.Signature(name, embed, threshold, subject_level=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A way of turning images into comparable vectors, and when to call it a match.

`threshold` is cosine similarity at or above which two images are the same
subject. It belongs to the signature rather than to the caller because the
right value is a property of the embedding space, not of the task.

`subject_level` is the honest capability flag: `False` means this
signature can only find the same raster, so a caller relying on subject
grouping should treat it as unavailable rather than as a weak yes.

### illustration.duplicates.dedupe(results, \*, strategy='best', signature=None, threshold=None, quality=<function quality_key>)

`results` with same-subject duplicates collapsed, original order kept.

`strategy` is `"best"` (default — one image per subject, the largest),
`"all"` (group but keep everything, so a caller can choose), `"first"`
(keep the provider’s own pick), or any callable taking a
[`DuplicateGroup`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup).

Order is the order of first appearance, so the top hit stays the top hit
even when a lower-ranked member of its group is the one kept.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]

### illustration.duplicates.dedupe_paths(paths, \*, strategy='best', signature=None, threshold=None, quality=<function quality_key>)

The paths in `paths` with same-subject duplicates collapsed, order kept.

[`dedupe()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.dedupe) for a folder: same `strategy` vocabulary (`"best"`,
`"all"`, `"first"`, or a callable), same first-appearance ordering, and
the same no-fetch default as [`group_duplicate_paths()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.group_duplicate_paths). `"best"` keeps
the largest reproduction of each subject, which for a pool of stills is the
one a pan-and-zoom render can actually use.

Returns [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) objects, not `ImageResult` wrappers —
a caller who handed in paths wants paths back, and the wrapper carries no
information the file does not.

```pycon
>>> import pathlib, tempfile
>>> from PIL import Image
>>> tmp = pathlib.Path(tempfile.mkdtemp())
>>> picture = Image.linear_gradient("L").convert("RGB")
>>> picture.save(tmp / "small.png")
>>> picture.resize((512, 512)).save(tmp / "big.png")  # same picture, rescaled
>>> kept = dedupe_paths(
...     sorted(tmp.glob("*.png")), signature=local_signature(phash_signature)
... )
>>> [p.name for p in kept]
['big.png']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### illustration.duplicates.default_signature(\*\*kwargs)

The strongest signature whose dependencies are installed.

DINOv2 when `[dedupe]` is installed, pHash otherwise. pHash is always
available, so this never raises; check `Signature.subject_level` if
you need to know whether you got subject-level grouping or only raster
matching. `kwargs` (`field`, `fetch`) reach whichever tier is chosen,
so a caller can redirect *where the pixels come from* without knowing which
tier they got — see [`local_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.local_signature).

[`siglip_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.siglip_signature) is deliberately not in this chain. It needs the
same torch wheels as DINOv2 and is weaker at this job, so it can only ever
be chosen for a reason this function cannot see (the reranker has already
paid for its embeddings). It also has no `fetch` seam — it reads network
URLs only — so auto-selecting it would silently put [`local_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.local_signature)
back on the network and drop the `kwargs` on the floor. Ask for it by name.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.duplicates.dinov2_signature(model='facebook/dinov2-small', `*`, field='thumbnail_url', fetch=None)

DINOv2 embeddings — the preferred tier for “is this the same thing?”.

Self-supervised, trained for invariance to crop and perturbation, and
stronger than caption-aligned encoders at fine-grained instance retrieval.
Uses the pooled CLS embedding and compares by cosine.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.duplicates.group_duplicate_paths(paths, \*, signature=None, threshold=None, quality=<function quality_key>)

Partition image files on disk into groups of the same subject.

[`group_duplicates()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.group_duplicates) for a folder rather than a search — “here are 200
stills, which of them are the same picture?”. The motivating case is a
Ken Burns still pool assembled from several searches, where the same image
arrives twice under two provider ids and the film shows it twice.

The default `signature` is [`local_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.local_signature), so \*\*nothing is
fetched\*\*: the strongest installed tier is wired to open the files directly.
That is a correctness property, not an optimisation — the generic path would
treat each `url` as an address and hand every image back as `None`,
which grouping reads as “unembeddable”, so a silently-networked default
would report *no duplicates at all* rather than failing.

Groups come back in first-appearance order, members best-first. Each member
is an `ImageResult` whose `url` is the path it came from
(`Path(member.url)`); use [`dedupe_paths()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.dedupe_paths) if you only want the
survivors.

Two copies of one picture and one different picture:

```pycon
>>> import pathlib, tempfile
>>> from PIL import Image
>>> tmp = pathlib.Path(tempfile.mkdtemp())
>>> stripes = Image.linear_gradient("L").convert("RGB")
>>> rings = Image.radial_gradient("L").convert("RGB")
>>> for name, image in [("a.png", stripes), ("a_copy.png", stripes),
...                     ("b.png", rings)]:
...     image.save(tmp / name)
>>> paths = sorted(tmp.glob("*.png"))
```

Pinning the pHash tier keeps this example offline and torch-free; drop the
`signature=` argument to get the strongest tier you have installed.

```pycon
>>> groups = group_duplicate_paths(
...     paths, signature=local_signature(phash_signature)
... )
>>> [sorted(pathlib.Path(m.url).name for m in g.members) for g in groups]
[['a.png', 'a_copy.png'], ['b.png']]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`DuplicateGroup`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)]

### illustration.duplicates.group_duplicates(results, \*, signature=None, threshold=None, quality=<function quality_key>)

Partition `results` into groups of the same subject.

Single-linkage: A groups with C if A~B and B~C, even when A and C fall just
under the threshold themselves. That is the right shape here, because a run
of reproductions of one painting forms a chain — a colour original, an
engraving after it, and a re-scan of the engraving — where the ends can be
further apart than either is from the middle.

Groups come back in the order their best member first appears, and each
group’s members are sorted best-first by `quality`. An image whose
signature could not be computed is never grouped, so a fetch failure loses a
duplicate rather than silently merging two different pictures.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`DuplicateGroup`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)]

### illustration.duplicates.local_signature(tier=<function default_signature>, \*\*kwargs)

A signature that reads its pixels off the filesystem instead of the network.

The one seam the local-file entry points need. `tier` is the signature
factory to wire up — [`default_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.default_signature) (strongest installed),
or name one to pin it (`local_signature(phash_signature)` for the
always-available raster tier, no model download).

Wiring rather than a new tier, because the *comparison* is identical for a
local file and a fetched one; only the byte source differs. That is already
a parameter — `field="url"` points the loader at the path we stored, and
`fetch=local_image` opens it — so there is no second code path to keep in
step, and no way for one image in a batch to be fetched over HTTP.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.duplicates.phash_signature(`*`, field='thumbnail_url', fetch=None)

Perceptual hash as ±1 bits — the always-available tier.

**Not subject-level.** It finds the same raster re-encoded, rescaled or
lightly cropped, and will not group two engravings after the same painting.
The threshold is the cosine image of `sequence.DFLT_PHASH_THRESHOLD`.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.duplicates.quality_key(result)

Sort key for “best of the group”, descending.

Pixel area first, because for the same subject a bigger reproduction is
strictly more useful to a renderer that will crop and pan over it. Then
licence permissiveness, then whether an author is even recorded — a file
with provenance is a safer thing to publish than an equivalent one without.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### illustration.duplicates.shared_signature()

[`default_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.default_signature), constructed once per process.

This is what the façade uses, so repeated searches share one loaded model
and one image cache. Call [`default_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.default_signature) directly for an
independent one (a test, or a different field/fetch).

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)

### illustration.duplicates.siglip_signature(model=None)

SigLIP image embeddings, reusing the reranker’s on-disk embedding cache.

Free if the pass already reranked — the vectors are the same ones. Looser
than DINOv2 for this job: a caption-aligned space puts “portrait of a woman
in eighteenth-century dress” close together whether or not it is the same
woman, so the threshold is set higher to compensate.

Network-only: the embeddings come from the reranker’s URL-keyed cache, so
unlike the other two tiers there is no `fetch` seam and this cannot read a
local file. That is why [`default_signature()`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.default_signature) never returns it.

* **Return type:**
  [`Signature`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.Signature)


# _autosummary/illustration.errors.html.md

# illustration.errors

The package exception hierarchy.

Errors are informative by design: a [`MissingCredentialError`](_autosummary/illustration.errors.html.md#illustration.errors.MissingCredentialError) names *which*
key is missing, *how* to provide it, and *where* to obtain it — and never logs
the key value itself.

```pycon
>>> raise MissingCredentialError("pexels", env_var="PEXELS_API_KEY",
...     console_url="https://www.pexels.com/api/new/")
Traceback (most recent call last):
illustration.errors.MissingCredentialError: ...
```

### Exceptions

| [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError)                                | Base class for every error raised by [`illustration`](_autosummary/illustration.html.md#module-illustration).       |
|---------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------|
| [`UnknownSourceError`](_autosummary/illustration.errors.html.md#illustration.errors.UnknownSourceError)(name[, known])                | A source name was requested that is not in the registry.                                                                      |
| [`MissingCredentialError`](_autosummary/illustration.errors.html.md#illustration.errors.MissingCredentialError)(provider, \*[, ...])      | A source needs an API key that could not be resolved.                                                                         |
| [`ProviderError`](_autosummary/illustration.errors.html.md#illustration.errors.ProviderError)(provider, message, \*[, status])   | A provider's HTTP API returned an error or an unusable response.                                                              |
| [`NoSourcesWarning`](_autosummary/illustration.errors.html.md#illustration.errors.NoSourcesWarning)                                 | A search had no source to ask (e.g. `media="video"` with no video source registered): the result is empty, and this says why. |
| [`RateLimitError`](_autosummary/illustration.errors.html.md#illustration.errors.RateLimitError)(provider, message, \*[, status])  | A provider returned HTTP 429 (rate limit exceeded).                                                                           |
| [`RerankDependencyError`](_autosummary/illustration.errors.html.md#illustration.errors.RerankDependencyError)([missing])                 | The optional local-rerank dependencies are not installed.                                                                     |
| [`CurateDependencyError`](_autosummary/illustration.errors.html.md#illustration.errors.CurateDependencyError)([missing, extra, purpose]) | An optional Layer-2 (agentic curation) dependency is not installed.                                                           |

### *exception* illustration.errors.CurateDependencyError(missing=None, `*`, extra='curate', purpose='agentic curation')

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError), [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

An optional Layer-2 (agentic curation) dependency is not installed.

The message names the missing packages and the extra that provides them,
so the failure is actionable (e.g. `pip install 'illustration[curate]'`).

### *exception* illustration.errors.IllustrationError

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Base class for every error raised by [`illustration`](_autosummary/illustration.html.md#module-illustration).

### *exception* illustration.errors.MissingCredentialError(provider, `*`, env_var=None, console_url=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError)

A source needs an API key that could not be resolved.

The message tells the user exactly what to do; key values are never logged.

### *exception* illustration.errors.NoSourcesWarning

Bases: [`UserWarning`](https://docs.python.org/3/builtins/exceptions.html#UserWarning)

A search had no source to ask (e.g. `media="video"` with no video source
registered): the result is empty, and this says why.

### *exception* illustration.errors.ProviderError(provider, message, `*`, status=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError)

A provider’s HTTP API returned an error or an unusable response.

### *exception* illustration.errors.RateLimitError(provider, message, `*`, status=None)

Bases: [`ProviderError`](_autosummary/illustration.errors.html.md#illustration.errors.ProviderError)

A provider returned HTTP 429 (rate limit exceeded).

### *exception* illustration.errors.RerankDependencyError(missing=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError), [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

The optional local-rerank dependencies are not installed.

The message names the missing packages and the extra that provides them.

### *exception* illustration.errors.UnknownSourceError(name, known=None)

Bases: [`IllustrationError`](_autosummary/illustration.errors.html.md#illustration.errors.IllustrationError), [`KeyError`](https://docs.python.org/3/builtins/exceptions.html#KeyError)

A source name was requested that is not in the registry.


# _autosummary/illustration.expansion.html.md

# illustration.expansion

Query expansion & refinement — the first node of the curation loop (R2 §1).

A narration *beat* (“a stormy harbour at dusk, fishermen hauling nets”) is not a
good stock-image query verbatim. This module turns a beat into a small set of
concrete, visual search queries, and — when a search round comes back empty or
off — refines a query given a short critique. These are the `generate_query`
and `refine_query` steps of the bounded CRAG loop.

The default generator is built on `aix.prompt_func()` (the multi-provider
LLM facade) and is imported **lazily**, so `import illustration` never requires
`aix`. Every entry point takes an injectable seam (a plain
`beat -> queries` / `(beat, critique) -> query` callable) so the loop is
fully testable offline with a stub — the same string-or-callable + lazy-LLM
idiom `ir` uses for its formulators.

```pycon
>>> # offline: inject a stub expander (no LLM, no network)
>>> expand_query("a stormy harbour", expander=lambda beat: ["harbour storm", "rough sea"])
['a stormy harbour', 'harbour storm', 'rough sea']
>>> refine_query("a stormy harbour", "too generic", refiner=lambda b, c: "harbour at dusk in a gale")
'harbour at dusk in a gale'
```

### Module Attributes

| [`Expander`](_autosummary/illustration.expansion.html.md#illustration.expansion.Expander)          | An expander maps a beat to a list of candidate image-search queries.   |
|--------------------------------------------------------------------|------------------------------------------------------------------------|
| [`Refiner`](_autosummary/illustration.expansion.html.md#illustration.expansion.Refiner)           | A refiner maps (beat, critique) to one improved query.                 |
| [`DFLT_N_EXPANSIONS`](_autosummary/illustration.expansion.html.md#illustration.expansion.DFLT_N_EXPANSIONS) | Default number of expansions the LLM generator is asked for.           |

### Functions

| [`expand_query`](_autosummary/illustration.expansion.html.md#illustration.expansion.expand_query)(beat, \*[, n, expander, model, ...])   | Expand a narration `beat` into a deduped list of image-search queries.   |
|------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`refine_query`](_autosummary/illustration.expansion.html.md#illustration.expansion.refine_query)(beat, critique, \*[, refiner, model])  | Refine a query for `beat` given a short `critique` of the last round.    |
| [`make_query_expander`](_autosummary/illustration.expansion.html.md#illustration.expansion.make_query_expander)(\*[, n, prompt, model])         | Build the default LLM expander on `aix` (lazy import on first call).     |
| [`make_query_refiner`](_autosummary/illustration.expansion.html.md#illustration.expansion.make_query_refiner)(\*[, prompt, model])             | Build the default LLM refiner on `aix` (lazy import on first call).      |

### illustration.expansion.DFLT_N_EXPANSIONS *= 3*

Default number of expansions the LLM generator is asked for.

### illustration.expansion.Expander

An expander maps a beat to a list of candidate image-search queries.

alias of `Callable`[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### illustration.expansion.Refiner

A refiner maps (beat, critique) to one improved query.

alias of `Callable`[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.expansion.expand_query(beat, `*`, n=3, expander=None, model=None, include_verbatim=True)

Expand a narration `beat` into a deduped list of image-search queries.

The verbatim beat is included first by default (so the literal phrasing is
never lost), followed by the expander’s suggestions. `expander` defaults to
an `aix.prompt_func()`-backed generator (built lazily); inject a
`beat -> [query, ...]` callable to override it or to test offline.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.expansion.make_query_expander(`*`, n=3, prompt='You turn a narration beat into concrete, visual stock-image search queries.\\nBeat: {beat}\\n\\nWrite {n} short queries (3-7 words each), one per line, no numbering. Each must name concrete, depictable subjects/scenes/lighting a photographer could shoot — not abstract narration. Vary the angle (subject, setting, mood) across the lines.', model=None)

Build the default LLM expander on `aix` (lazy import on first call).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### illustration.expansion.make_query_refiner(`*`, prompt='A stock-image search for a narration beat did not return good matches.\\nBeat: {beat}\\nWhat went wrong: {critique}\\n\\nWrite ONE improved search query (3-7 words) that is more concrete and more likely to match real photographs. Output only the query, nothing else.', model=None)

Build the default LLM refiner on `aix` (lazy import on first call).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.expansion.refine_query(beat, critique, `*`, refiner=None, model=None)

Refine a query for `beat` given a short `critique` of the last round.

`refiner` defaults to an `aix.prompt_func()`-backed refiner (lazy);
inject a `(beat, critique) -> query` callable to override or test offline.
Falls back to the verbatim beat if the refiner errors or returns nothing.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/illustration.facade.html.md

# illustration.facade

The façade: [`search()`](_autosummary/illustration.facade.html.md#illustration.facade.search) — one call over any registered provider(s).

`search` is the package’s front door. The first argument is the query string;
everything else is keyword. It resolves which source(s) to query, translates the
canonical filters to each provider’s native params, consults the SHA-256 cache,
fetches on a miss, normalizes, and returns [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)
objects.

The escape hatch is the four-rung ladder from the design doc:

1. `source=` selects the provider(s);
2. canonical kwargs (`orientation`/`size`/`safe`/`license_type`) are
   translated per-provider;
3. `provider_params={"pexels": {...}}` (namespaced) and flat `**provider_kwargs`
   pass native params straight through;
4. `illustration.sources["pexels"]` / `ImageResult.raw` reach the raw layer.

```pycon
>>> # offline doctest: a stub source implementing the real hooks (no network)
>>> from illustration.base import RetrievalSource
>>> from illustration.schema import ImageResult
>>> from illustration import registry
>>> class _Resp:
...     status_code = 200
...     def __init__(self, payload): self._payload = payload
...     def json(self): return self._payload
>>> class _Sess:  # a minimal stand-in for requests.Session
...     def get(self, url, params=None, headers=None, timeout=None):
...         return _Resp({"items": [{"id": i} for i in range(params["pp"])]})
>>> class _Stub(RetrievalSource):
...     name = "stub"
...     per_page_param = "pp"
...     max_per_page = 10
...     def _items(self, response): return response["items"]
...     def _normalize(self, item, *, query):
...         return ImageResult(provider="stub", id=str(item["id"]),
...                            url=f"u{item['id']}", query=query)
>>> _ = registry.register_source(_Stub(session=_Sess()))
>>> [h.id for h in search("a stormy harbour at dusk", n=3, source="stub", cache=False)]
['0', '1', '2']
>>> registry.unregister_source("stub")
```

### Functions

| [`search`](_autosummary/illustration.facade.html.md#illustration.facade.search)(query, \*[, n, source, orientation, ...])   | Search for up to `n` images (or videos) matching `query` from one or more sources.   |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`resolve`](_autosummary/illustration.facade.html.md#illustration.facade.resolve)(result, \*[, source])                      | Complete a shortlisted `result` through its source's `resolve` hook.                 |

### illustration.facade.resolve(result, `*`, source=None)

Complete a shortlisted `result` through its source’s `resolve` hook.

For what a second call provides (renditions, duration, a fresh signed URL):
ask it for the items a caller shortlisted or chose, not for every hit. The
source is `source`, else the one named `result.provider`. A source with
nothing to add returns the result as it is.

* **Return type:**
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

### illustration.facade.search(query, `*`, n=10, source=None, orientation=None, size=None, safe=True, license_type=None, color=None, content_type=None, media='image', min_duration=None, max_duration=None, license_allow=False, license_refuse=(), rerank=False, dedupe='auto', provider_params=None, api_key=None, cache=True, refresh=False, \*\*provider_kwargs)

Search for up to `n` images (or videos) matching `query` from one or more sources.

* **Parameters:**
  * **query** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The free-text query (first positional; required).
  * **n** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of results wanted **per source** (default `DFLT_N`).
  * **source** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A source name, list of names, or `None` for the default set
    of `media`. A named source must serve `media`.
  * **orientation** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `landscape` | `portrait` | `square`.
  * **size** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `large` | `medium` | `small` (minimum-size filter).
  * **safe** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Exclude mature content where the provider supports it (default True).
  * **license_type** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `commercial` | `all-cc` | `modification` | `all`
    (honored by providers with license filtering, e.g. Openverse).
  * **color** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – A named color or `#hex` (Pexels, Pixabay).
  * **content_type** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `photo` | `illustration` | `vector` (Openverse,
    Pixabay; providers map/skip values they don’t support).
  * **media** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"image"` (default: `search("x")` is unchanged) or `"video"`.
    `"video"` with `source=None` queries the default video sources
    (`DFLT_VIDEO_SOURCES`: the keyless ones; name a keyed one, e.g.
    `source="pexels_video"`) and returns
    [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult)s. With none registered the
    result is `[]` and a [`NoSourcesWarning`](_autosummary/illustration.errors.html.md#illustration.errors.NoSourcesWarning)
    says why. The built-in `rerank=True` and `dedupe` are image-only and refused for video.
  * **min_duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Seconds, `media="video"` only. Applied by the
    façade to the assembled results, so the bound holds whatever the
    provider filters natively; a hit with no recorded duration is dropped
    (it cannot be shown to meet the bound). Not part of the cache identity.
    There is no over-fetch: with bounds, a search can return fewer than `n`.
  * **max_duration** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Seconds, `media="video"` only. Applied by the
    façade to the assembled results, so the bound holds whatever the
    provider filters natively; a hit with no recorded duration is dropped
    (it cannot be shown to meet the bound). Not part of the cache identity.
    There is no over-fetch: with bounds, a search can return fewer than `n`.
  * **license_allow** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – License gate (R3). `False` (default) = no gate; `True`
    = keep only commercial-safe licenses (CC0/PD/BY/BY-SA + Pexels);
    an iterable of license codes = keep only those. Aggregators disclaim
    license accuracy, so gate when commercial use matters.
  * **license_refuse** ([`Iterable`](https://docs.python.org/3/library/typing.html#typing.Iterable)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Conditions you cannot meet, as codes of
    [`LICENSE_CONDITIONS`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_CONDITIONS) (e.g.
    `{"no-standalone-resale"}` to sell prints). Drops the hits whose
    licence sets one, and those whose conditions are not known. See
    [`without_conditions()`](_autosummary/illustration.schema.html.md#illustration.schema.without_conditions). Default: none. A code
    that does not exist is refused before anything is fetched.
  * **dedupe** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – Collapse same-subject duplicates (R4), keeping the best image
    of each subject. `"auto"` (default) dedupes only when the call
    already fetches images — i.e. when `rerank` is on — so a bare
    metadata search stays offline. `True` forces it and accepts a
    thumbnail fetch per result; `False` switches it off; a strategy
    name (`"best"` | `"all"` | `"first"`) or a
    `DuplicateGroup -> [ImageResult]` callable chooses what to keep.
    See [`illustration.duplicates`](_autosummary/illustration.duplicates.html.md#module-illustration.duplicates).
  * **rerank** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)]) – Local cross-modal precision rerank (R1). `False` (default) =
    off; `True` = SigLIP-2 (needs the `illustration[rerank]` extra);
    a `(query, results) -> scores` callable = a custom scorer. Applied
    to the assembled results, which it re-scores (populating `.score`)
    and sorts. Use the recall→rerank pattern: `search(q, n=50,
    rerank=True)[:10]`.
  * **provider_params** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]]) – Per-source native params, e.g.
    `{"pexels": {"color": "blue"}}` — used when fanning out to multiple
    sources so each gets the right native overrides.
  * **api_key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – An explicit API key. **Single-source only** — raises if combined
    with multiple sources; use
    [`using_credentials()`](_autosummary/illustration.credentials.html.md#illustration.credentials.using_credentials) for keyed fan-out.
  * **cache** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`SearchCache`](_autosummary/illustration.caching.html.md#illustration.caching.SearchCache)) – `True` to use the default cache, `False` to bypass, or a
    [`SearchCache`](_autosummary/illustration.caching.html.md#illustration.caching.SearchCache) instance to inject one.
  * **refresh** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, ignore any cached entry and re-fetch (then re-store).
  * **\*\*provider_kwargs** ([`Any`](https://docs.python.org/3/library/typing.html#typing.Any)) – Flat native params (escape-hatch rung 3a). \*\*Single-
    source only\*\* — raises if combined with multiple sources; use
    `provider_params={source: {...}}` for fan-out.
* **Returns:**
  for multiple
  sources the per-source lists are concatenated (up to `n × len(sources)`)
  and Layer-2 adds rank fusion via `ir`.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)] | [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]

```pycon
>>> isinstance(search.__doc__, str)
True
```


# _autosummary/illustration.frames.html.md

# illustration.frames

Text-to-frame search over a video corpus: find *where* in a set of videos something is.

“A cartoon wall clock”, “a bedroom at night”, “Tokyo Tower”: instead of
scrubbing, index the videos’ frames once with SigLIP, then ask in words. One
more illustration source, where an “image” is `(video, t)` (#46).

```pycon
>>> from illustration.frames import index_video_frames, search_frames
>>> index_video_frames(["https://youtu.be/<id>", ...])
>>> for hit in search_frames("a cartoon wall clock", k=12):
...     print(hit.watch_url, round(hit.score, 3), hit.license)
```

**Three seams, with working defaults.**

- `sampler`: a video URL to its frames. The default,
  [`storyboard_sampler()`](_autosummary/illustration.frames.html.md#illustration.frames.storyboard_sampler), reads YouTube’s storyboard (the seek-bar
  > thumbnails, 320x180, one every few seconds) through
  > `yb.download.youtube_storyboard`: no video download, and it works where
  > video downloads hit a bot wall. Anything returning an object with
  > `video_id`, `url`, `title`, `duration`, `license` and `frames()`
  > (`(t, PIL image)` pairs) fits, e.g. frames sampled from a local file.
- `scorer`: what embeds the frames and the query. The default is the
  package’s SigLIP 2 scorer ([`illustration.reranking.SiglipScorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.SiglipScorer),
  the `[rerank]` extra); anything with `embed_text(text)` and
  `embed_pil_images(images, *, batch)` fits (an ONNX text encoder on a
  machine without torch, for instance), and its `model_id` (if it has one)
  is recorded with the corpus: a search with another model skips those videos
  and warns, since their vectors are not comparable.
- `store`: where the corpus lives, one entry per video (its times, its
  vectors, its title and licence). Default: JSON files under the cache dir, per
  model, since a corpus is regenerable.

**Limits to know.** A storyboard frame stands for a few seconds and can lag
the moment it shows by about a second, so cut the real frame from a few
candidate times around a hit (`yb.download`’s `start`/`end`). At 320x180
it finds scenes, not small props; a caption track can find what the picture
cannot (search both).

**Licence.** A hit carries the package’s full rights record
([`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)): the licence as the canonical
code of [`illustration.licensing.normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) (YouTube’s Creative
Commons licence is `by`; its standard licence, which is all rights reserved,
is `youtube-standard-license`; `None` when the sampler did not say), the
licence URL, an attribution line, the author and their page, the source page
(the video at that moment), and `cacheable=False` (the frames are never
stored, only their embeddings). Fine to find and study; republishing follows
the licence.

### Module Attributes

| [`DFLT_PER_VIDEO`](_autosummary/illustration.frames.html.md#illustration.frames.DFLT_PER_VIDEO)   | At most this many hits from one video, so one long video cannot fill the list.   |
|-------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`DFLT_MIN_GAP_S`](_autosummary/illustration.frames.html.md#illustration.frames.DFLT_MIN_GAP_S)   | keep the best.                                                                   |

### Functions

| [`index_video_frames`](_autosummary/illustration.frames.html.md#illustration.frames.index_video_frames)(videos, \*[, store, ...])   | Embed every frame of `videos` into the corpus; return what happened.                                                                                                                                         |
|-------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`search_frames`](_autosummary/illustration.frames.html.md#illustration.frames.search_frames)(text, \*[, store, scorer, ...])  | The `k` frames that best match `text`, best first.                                                                                                                                                           |
| [`storyboard_sampler`](_autosummary/illustration.frames.html.md#illustration.frames.storyboard_sampler)(url, \*\*kwargs)            | A video's YouTube storyboard (`yb.download.youtube_storyboard`).                                                                                                                                             |
| [`default_frame_store`](_autosummary/illustration.frames.html.md#illustration.frames.default_frame_store)(model)                     | JSON files under the cache dir, one per video, per embedding model.                                                                                                                                          |
| [`frame_license`](_autosummary/illustration.frames.html.md#illustration.frames.frame_license)(raw)                             | A video licence as the package's canonical code ([`illustration.licensing.normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license)); `None` when unknown. |
| [`youtube_video_id`](_autosummary/illustration.frames.html.md#illustration.frames.youtube_video_id)(url)                          | The video id in a YouTube URL, or `None`: lets indexing skip a video it already has without fetching anything.                                                                                               |

### Classes

| [`FrameHit`](_autosummary/illustration.frames.html.md#illustration.frames.FrameHit)(video_id, video_url, t, score[, ...])   | One frame that matches a query: which video, when, how well, and the rights record ([`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)) of that video.   |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`FrameIndex`](_autosummary/illustration.frames.html.md#illustration.frames.FrameIndex)(entries, matrix, rows, model, ...)    | The corpus as one stacked float32 matrix, so a query is one matrix product.                                                                                                                                                |

### illustration.frames.DFLT_MIN_GAP_S *= 12.0*

keep the best.

* **Type:**
  Two hits in one video closer than this (seconds) are one scene

### illustration.frames.DFLT_PER_VIDEO *= 3*

At most this many hits from one video, so one long video cannot fill the list.

### *class* illustration.frames.FrameHit(video_id, video_url, t, score, title=None, license=None, license_raw=None, license_url=None, attribution=None, author=None, author_url=None, cacheable=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One frame that matches a query: which video, when, how well, and the
rights record ([`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)) of that video.

#### *property* license_conditions *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)] | [None](https://docs.python.org/3/builtins/constants.html#None)*

What the licence asks beyond its name ([`illustration.licensing.license_conditions()`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_conditions)).

What a source marks on one file (a Commons `Restrictions`) is not in the index.

#### *property* rights *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

The rights record, by [`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)’ names.

#### *property* source_page_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

the video at this moment ([`watch_url`](_autosummary/illustration.frames.html.md#illustration.frames.FrameHit.watch_url)).

* **Type:**
  The page the frame is on

#### *property* watch_url *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The video URL opening at this frame (whole seconds).

```pycon
>>> FrameHit("v", "https://www.youtube.com/watch?v=v", 75.4, 0.2).watch_url
'https://www.youtube.com/watch?v=v&t=75s'
>>> FrameHit("v", "https://youtu.be/v", 9.0, 0.2).watch_url
'https://youtu.be/v?t=9s'
```

### *class* illustration.frames.FrameIndex(entries, matrix, rows, model, other_model)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The corpus as one stacked float32 matrix, so a query is one matrix product.

[`search_frames()`](_autosummary/illustration.frames.html.md#illustration.frames.search_frames) over a store reads and parses every video’s entry per
query, so latency grows with the corpus. Build a `FrameIndex` once and
pass it as `index=`: the queries then cost one `(frames x dim) @ (dim,)`
product and the per-hit work only for the few that are kept. Rebuild it
(`FrameIndex.from_store` again) after indexing more videos. Videos indexed
with another model than `model` are left out and listed in `other_model`.

```pycon
>>> FrameIndex.from_store({}, model="m").frames
0
```

#### candidates(query, wanted=None)

`(score, t, entry)` for every frame, as [`search_frames()`](_autosummary/illustration.frames.html.md#illustration.frames.search_frames) ranks them.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### illustration.frames.default_frame_store(model)

JSON files under the cache dir, one per video, per embedding model.

* **Return type:**
  [`MutableMapping`](https://docs.python.org/3/library/typing.html#typing.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### illustration.frames.frame_license(raw)

A video licence as the package’s canonical code
([`illustration.licensing.normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license)); `None` when unknown.

```pycon
>>> frame_license("Creative Commons Attribution license (reuse allowed)")
'by'
>>> frame_license(YOUTUBE_STANDARD_LICENSE), frame_license(None)
('youtube-standard-license', None)
>>> frame_license("CC BY-NC 4.0")  # a custom sampler's licence keeps its NC
'by-nc'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.frames.index_video_frames(videos, \*, store=None, sampler=<function storyboard_sampler>, scorer=None, model=None, refresh=False, batch=64)

Embed every frame of `videos` into the corpus; return what happened.

A video already in the store is skipped unless `refresh=True` (for a
YouTube URL, without fetching anything), so indexing a channel again only
does the new videos. A video that cannot be read or embedded (no
storyboard, unavailable, a corrupt sheet, a scorer error) is recorded in
`failed` with the reason, nothing is written for it, and the others go
on. Frames are embedded `batch` at a time as they are read, so a long
video never sits in memory whole.

* **Returns:**
  [ids], “skipped”: [ids], “failed”: {url: why},
  “frames”: number of frames embedded}\`\`; a video’s id is its
  `video_id`, else its URL.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### illustration.frames.search_frames(text, `*`, store=None, scorer=None, model=None, k=10, per_video=3, min_gap_s=12.0, videos=None, index=None)

The `k` frames that best match `text`, best first.

Diversified, because the next frame of a match is usually a match too: at
most `per_video` hits per video, and two hits closer than `min_gap_s`
in one video are one scene (the better one is kept). `videos` limits the
search to those video ids (or URLs, for a video that has no id). Videos
indexed with another embedding model are skipped, with a warning. Pass
`index=FrameIndex.from_store(store)` to search a prebuilt stacked matrix
instead of reading the store (`store` is then not read).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FrameHit`](_autosummary/illustration.frames.html.md#illustration.frames.FrameHit)]

### illustration.frames.storyboard_sampler(url, \*\*kwargs)

A video’s YouTube storyboard (`yb.download.youtube_storyboard`).

A YouTube video with no licence reported is under YouTube’s standard
licence, so that is what it records (`YOUTUBE_STANDARD_LICENSE`).

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.frames.youtube_video_id(url)

The video id in a YouTube URL, or `None`: lets indexing skip a video it
already has without fetching anything.

```pycon
>>> youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3")
'dQw4w9WgXcQ'
>>> youtube_video_id("https://youtu.be/a-b_cdefghi"), youtube_video_id("/films/a.mp4")
('a-b_cdefghi', None)
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/illustration.frames_sources.html.md

# illustration.frames_sources

More ways into the frame corpus: frames from a local file, and a video’s captions (#59).

Both fit the seams [`illustration.frames`](_autosummary/illustration.frames.html.md#module-illustration.frames) already has, so nothing there changes.

- [`file_sampler()`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.file_sampler): an every-N-seconds sampler for a local video, a `sampler=`
  for [`illustration.frames.index_video_frames()`](_autosummary/illustration.frames.html.md#illustration.frames.index_video_frames). Its identity is the file’s
  absolute path (the same keying as any id-less video since #56). Needs `ffmpeg`
  on the `PATH` and the `[frames]` extra’s pillow.
- [`search_captions()`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.search_captions): search a video’s subtitle cues beside its frames and get
  back the same [`FrameHit`](_autosummary/illustration.frames.html.md#illustration.frames.FrameHit), whose `t` is the cue’s
  start. A caption finds what a 320x180 storyboard frame cannot (a held mug that
  is only mentioned). Scoring is lexical, on purpose: SigLIP embeds pictures and
  short captions, not a sentence of speech. The cue source is a seam
  (`loader=`), by default [`youtube_caption_loader()`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.youtube_caption_loader) (`yb`).
  ```pycon
  >>> parse_cues("WEBVTT\n\n00:00:01.000 --> 00:00:03.500\nhello <c>there</c>\n")
  [(1.0, 'hello there')]
  ```

### Module Attributes

| [`DFLT_EVERY_S`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.DFLT_EVERY_S)   | Seconds between sampled frames of a local video.   |
|-----------------------------------------------------------------|----------------------------------------------------|

### Functions

| [`file_sampler`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.file_sampler)(path, \*[, every_s, ffmpeg])        | A local video sampled every `every_s` seconds: `index_video_frames([...], sampler=file_sampler)`.   |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| [`parse_cues`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.parse_cues)(text)                                 | `(start seconds, text)` per cue of a WebVTT or SRT file, markup removed.                            |
| [`search_captions`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.search_captions)(text, videos, \*[, loader, ...]) | The `k` caption cues that best match `text`, best first, as `FrameHit`.                             |
| [`youtube_caption_loader`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.youtube_caption_loader)(url, \*[, langs])         | `(meta, cues)` for a YouTube video, through `yb.download.download_youtube_subtitles`.               |

### illustration.frames_sources.DFLT_EVERY_S *= 5.0*

Seconds between sampled frames of a local video.

### illustration.frames_sources.file_sampler(path, `*`, every_s=5.0, ffmpeg='ffmpeg')

A local video sampled every `every_s` seconds: `index_video_frames([...], sampler=file_sampler)`.

Use `functools.partial(file_sampler, every_s=2)` for another interval. Raises
`FileNotFoundError` for a missing file, so indexing reports it as a failure
and goes on.

* **Return type:**
  `FileVideo`

### illustration.frames_sources.parse_cues(text)

`(start seconds, text)` per cue of a WebVTT or SRT file, markup removed.

Auto-generated captions repeat each line as it grows; a cue whose text equals
the previous one is dropped.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### illustration.frames_sources.search_captions(text, videos, \*, loader=<function youtube_caption_loader>, k=10, per_video=3, min_gap_s=12.0)

The `k` caption cues that best match `text`, best first, as `FrameHit`.

A cue scores the fraction of the query’s words it contains, plus 0.5 when it
holds the whole phrase; cues with no query word are not hits. Diversified as
[`illustration.frames.search_frames()`](_autosummary/illustration.frames.html.md#illustration.frames.search_frames) is (`per_video`, `min_gap_s`).
`loader(url)` returns `(meta, cues)`: `meta` may carry `video_id`,
`title`, `license`, `author`, `author_url`; a video it cannot read is
skipped.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`FrameHit`](_autosummary/illustration.frames.html.md#illustration.frames.FrameHit)]

### illustration.frames_sources.youtube_caption_loader(url, `*`, langs=('en',))

`(meta, cues)` for a YouTube video, through `yb.download.download_youtube_subtitles`.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]]


# _autosummary/illustration.inspection.html.md

# illustration.inspection

Candidate inspection — classical-CV pre-filters + VLM caption/judge (R2 §2-3).

Two cost tiers, cheapest first:

1. **Classical-CV pre-filters** (R2 §3) — sub-10ms/image checks (aspect ratio,
   minimum size, brightness, blur, NSFW) that drop unusable candidates *before*
   any VLM token is spent. This is the single biggest cost lever in the loop.
   License-safe libraries only: Pillow (MIT-CMU) + NumPy for the core checks;
   the NSFW gate defaults to the Apache-2.0 `Falconsai/nsfw_image_detection`
   ViT (the torch stack the reranker already uses) and is fully injectable.
2. **VLM inspect** (R2 §2) — a cheap one-sentence caption for the *Correct* path,
   or a full pointwise rubric judgement for the *Ambiguous* path. Both go through
   the injectable `describe` seam, which defaults to `aix.describe_image()`
   (lazy import). Judgements are **pointwise** (one image at a time) rather than
   pairwise, mitigating the position bias that plagues comparative VLM judges
   (R2 §4); use a judge model from a *different* family than any generator to
   cut self-preference bias.

Every expensive step is an injectable seam, so the whole module is testable
offline with stubs (synthetic PIL images for the CV checks, canned strings for
`describe`) — no network, no paid API.

```pycon
>>> # offline: a metadata-only check needs no image fetch
>>> from illustration.schema import ImageResult
>>> r = ImageResult(provider="p", id="1", url="u", width=1200, height=800)
>>> out = aspect_ratio_check()(r, lambda: None)
>>> out.name, out.passed
('aspect_ratio', True)
```

### Module Attributes

| [`Check`](_autosummary/illustration.inspection.html.md#illustration.inspection.Check)                   | A check maps (result, get_image) -> CheckOutcome.                         |
|--------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`CORE_CHECKS`](_autosummary/illustration.inspection.html.md#illustration.inspection.CORE_CHECKS)             | Core checks — need only Pillow + NumPy (the `[curate]` extra), no model.  |
| [`DEFAULT_CHECKS`](_autosummary/illustration.inspection.html.md#illustration.inspection.DEFAULT_CHECKS)          | core CV + the NSFW gate.                                                  |
| [`Describe`](_autosummary/illustration.inspection.html.md#illustration.inspection.Describe)                | A describe seam maps (image_ref, prompt) -> text.                         |
| [`DFLT_CAPTION_MAX_TOKENS`](_autosummary/illustration.inspection.html.md#illustration.inspection.DFLT_CAPTION_MAX_TOKENS) | Token caps for the default VLM seam — a soft cost bound on the paid path. |

### Functions

| [`prefilter`](_autosummary/illustration.inspection.html.md#illustration.inspection.prefilter)(results, \*[, checks, field, fetch])    | Run `checks` over `results`, keeping only candidates that pass all.      |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`aspect_ratio_check`](_autosummary/illustration.inspection.html.md#illustration.inspection.aspect_ratio_check)(\*[, min_ratio, max_ratio])    | Reject degenerate aspect ratios (extreme slivers/panoramas).             |
| [`min_dimension_check`](_autosummary/illustration.inspection.html.md#illustration.inspection.min_dimension_check)(\*[, min_width, min_height])  | Reject tiny images.                                                      |
| [`brightness_check`](_autosummary/illustration.inspection.html.md#illustration.inspection.brightness_check)(\*[, min_brightness, ...])       | Reject near-black / blown-out images.                                    |
| [`blur_check`](_autosummary/illustration.inspection.html.md#illustration.inspection.blur_check)(\*[, min_variance])                    | Reject blurry images via variance of the Laplacian (R2 §3; OpenCV-free). |
| [`nsfw_check`](_autosummary/illustration.inspection.html.md#illustration.inspection.nsfw_check)(\*[, max_prob, classifier])            | Hard-drop unsafe images (R2: NSFW is a non-negotiable drop).             |
| [`default_checks`](_autosummary/illustration.inspection.html.md#illustration.inspection.default_checks)()                                  | The default check set, chosen by what's installed.                       |
| [`inspect_candidate`](_autosummary/illustration.inspection.html.md#illustration.inspection.inspect_candidate)(query, result, \*[, mode, ...]) | Inspect one candidate: a cheap caption (default) or a full rubric judge. |
| [`judge_candidate`](_autosummary/illustration.inspection.html.md#illustration.inspection.judge_candidate)(query, result, \*[, ...])         | Score one candidate against `query` with a pointwise VLM rubric.         |

### Classes

| [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)(name, passed[, value, reason])      | The result of one check on one candidate.                              |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| [`PrefilterReport`](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterReport)(\*, provider, id, passed[, ...]) | Per-candidate pre-filter verdict (the R2 PREFILTER stage record).      |
| [`PrefilterResult`](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterResult)(passed, reports)                 | The outcome of pre-filtering a candidate set.                          |
| [`RubricScore`](_autosummary/illustration.inspection.html.md#illustration.inspection.RubricScore)(\*[, subject, action, setting, ...]) | A pointwise VLM judgement of one candidate (R2 §4 rubric dimensions).  |
| [`InspectReport`](_autosummary/illustration.inspection.html.md#illustration.inspection.InspectReport)(\*, provider, id, mode[, ...])     | A VLM inspection of one candidate (caption or judge mode; R2 INSPECT). |

### Exceptions

| [`SafetyGateDisabledWarning`](_autosummary/illustration.inspection.html.md#illustration.inspection.SafetyGateDisabledWarning)   | Raised when the default pre-filter set runs without the NSFW safety gate.   |
|------------------------------------------------------------------------------|-----------------------------------------------------------------------------|

### illustration.inspection.CORE_CHECKS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)* *= (<function aspect_ratio_check.<locals>.check>, <function min_dimension_check.<locals>.check>, <function brightness_check.<locals>.check>, <function blur_check.<locals>.check>)*

Core checks — need only Pillow + NumPy (the `[curate]` extra), no model.

### illustration.inspection.Check

A check maps (result, get_image) -> CheckOutcome. `get_image` is a 0-arg
thunk returning the candidate’s PIL image (cached) or `None` if unfetchable;
metadata-only checks ignore it (so a metadata fail never triggers a fetch).

alias of `Callable`[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), `Callable[[], Any]`], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### *class* illustration.inspection.CheckOutcome(name, passed, value=None, reason=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The result of one check on one candidate.

### illustration.inspection.DEFAULT_CHECKS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)* *= (<function aspect_ratio_check.<locals>.check>, <function min_dimension_check.<locals>.check>, <function brightness_check.<locals>.check>, <function blur_check.<locals>.check>, <function nsfw_check.<locals>.check>)*

core CV + the NSFW gate. The NSFW check needs the
classifier deps (`[rerank]` extra); see [`default_checks()`](_autosummary/illustration.inspection.html.md#illustration.inspection.default_checks) for the
dependency-aware default actually used when `checks` is omitted.

* **Type:**
  The recommended set

### illustration.inspection.DFLT_CAPTION_MAX_TOKENS *= 80*

Token caps for the default VLM seam — a soft cost bound on the paid path. A
one-sentence caption and a compact JSON rubric both need very few tokens.

### illustration.inspection.Describe

A describe seam maps (image_ref, prompt) -> text. `image_ref` is anything
`aix.describe_image()` accepts (URL / path / bytes / PIL / data URI).

alias of `Callable`[[[`Any`](https://docs.python.org/3/library/typing.html#typing.Any), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *class* illustration.inspection.InspectReport(`*`, provider, id, mode, caption=None, rubric=None, rationale=None)

Bases: `BaseModel`

A VLM inspection of one candidate (caption or judge mode; R2 INSPECT).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.inspection.PrefilterReport(\*, provider, id, passed, reasons=<factory>, values=<factory>)

Bases: `BaseModel`

Per-candidate pre-filter verdict (the R2 PREFILTER stage record).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.inspection.PrefilterResult(passed, reports)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The outcome of pre-filtering a candidate set.

#### *property* dropped *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[PrefilterReport](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterReport)]*

Reports for the candidates that failed at least one check.

### *class* illustration.inspection.RubricScore(`*`, subject=0.0, action=0.0, setting=0.0, mood=0.0, style=0.0, quality=0.0, overall=0.0, rationale='', parsed=True)

Bases: `BaseModel`

A pointwise VLM judgement of one candidate (R2 §4 rubric dimensions).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### recompute_overall()

Set `overall` to the mean of the six rubric dimensions.

* **Return type:**
  [`RubricScore`](_autosummary/illustration.inspection.html.md#illustration.inspection.RubricScore)

### *exception* illustration.inspection.SafetyGateDisabledWarning

Bases: [`UserWarning`](https://docs.python.org/3/builtins/exceptions.html#UserWarning)

Raised when the default pre-filter set runs without the NSFW safety gate.

### illustration.inspection.aspect_ratio_check(`*`, min_ratio=0.2, max_ratio=5.0)

Reject degenerate aspect ratios (extreme slivers/panoramas). Metadata-only.

Uses the result’s `width`/`height`; passes when either is missing (can’t
assess). `ratio = width / height`.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.inspection.blur_check(`*`, min_variance=100.0)

Reject blurry images via variance of the Laplacian (R2 §3; OpenCV-free).

The 3x3 Laplacian is applied with NumPy (no OpenCV) on the grayscale image;
a low response variance means few sharp edges, i.e. blur.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.inspection.brightness_check(`*`, min_brightness=0.1, max_brightness=0.95)

Reject near-black / blown-out images. Mean luminance, normalized to [0, 1].

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.inspection.default_checks()

The default check set, chosen by what’s installed.

Returns [`DEFAULT_CHECKS`](_autosummary/illustration.inspection.html.md#illustration.inspection.DEFAULT_CHECKS) (core + NSFW) when the NSFW classifier deps
are importable, else [`CORE_CHECKS`](_autosummary/illustration.inspection.html.md#illustration.inspection.CORE_CHECKS) — and \*\*emits a
`SafetyGateDisabledWarning`** so the absence of the safety screen is
never silent (install ``illustration[rerank]`` to enable it). Passing
`checks=` to [`prefilter()`](_autosummary/illustration.inspection.html.md#illustration.inspection.prefilter) explicitly always overrides this.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### illustration.inspection.inspect_candidate(query, result, `*`, mode='caption', describe=None, model=None, max_tokens=None)

Inspect one candidate: a cheap caption (default) or a full rubric judge.

`mode="caption"` (the *Correct*-grade path) produces a one-sentence
caption from the thumbnail; `mode="judge"` (the *Ambiguous* path) delegates
to [`judge_candidate()`](_autosummary/illustration.inspection.html.md#illustration.inspection.judge_candidate). `describe` defaults to a lazy
`aix.describe_image()` bound to `model` and capped at
`max_tokens` (default [`DFLT_CAPTION_MAX_TOKENS`](_autosummary/illustration.inspection.html.md#illustration.inspection.DFLT_CAPTION_MAX_TOKENS)).

* **Return type:**
  [`InspectReport`](_autosummary/illustration.inspection.html.md#illustration.inspection.InspectReport)

### illustration.inspection.judge_candidate(query, result, `*`, describe=None, model=None, max_tokens=None)

Score one candidate against `query` with a pointwise VLM rubric.

Uses the full-resolution image for accuracy. `describe` defaults to a lazy
`aix.describe_image()` capped at `max_tokens` (default
`DFLT_JUDGE_MAX_TOKENS`). The reply is parsed into a
[`RubricScore`](_autosummary/illustration.inspection.html.md#illustration.inspection.RubricScore) (`overall` = mean of the six dimensions); an
unparseable reply yields a neutral score flagged `parsed=False` so the loop
can treat it as ambiguous rather than wrongly accept or reject.

* **Return type:**
  [`InspectReport`](_autosummary/illustration.inspection.html.md#illustration.inspection.InspectReport)

### illustration.inspection.min_dimension_check(`*`, min_width=200, min_height=200)

Reject tiny images. Metadata-only (passes when dimensions are unknown).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.inspection.nsfw_check(`*`, max_prob=0.5, classifier=None)

Hard-drop unsafe images (R2: NSFW is a non-negotiable drop).

`classifier` is `image -> nsfw_probability`; it defaults to the
Apache-2.0 `Falconsai/nsfw_image_detection` ViT (torch/transformers — the
`[rerank]` extra). Fails **closed**: a candidate whose image can’t be
fetched or classified is dropped, never passed.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`CheckOutcome`](_autosummary/illustration.inspection.html.md#illustration.inspection.CheckOutcome)]

### illustration.inspection.prefilter(results, `*`, checks=None, field='thumbnail_url', fetch=None)

Run `checks` over `results`, keeping only candidates that pass all.

Checks run cheapest-first and **short-circuit** on the first failure, so a
candidate dropped on its (free) metadata never triggers an image fetch.
Images are fetched at most once per URL (in-memory, for this call only);
`fetch` overrides the fetch function (a test double avoids the network).
`checks` defaults to [`default_checks()`](_autosummary/illustration.inspection.html.md#illustration.inspection.default_checks) (core CV + NSFW where its deps
are available).

Returns a [`PrefilterResult`](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterResult) with the surviving `passed` results and
a [`PrefilterReport`](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterReport) per input candidate.

* **Return type:**
  [`PrefilterResult`](_autosummary/illustration.inspection.html.md#illustration.inspection.PrefilterResult)


# _autosummary/illustration.keyframes.html.md

# illustration.keyframes

A few frames of a video hit, without downloading the video (#85, part of #37).

The keyframe stage of [`illustration.cascade`](_autosummary/illustration.cascade.html.md#module-illustration.cascade) needs pictures of what a clip shows. A search result
already says where some are, so [`keyframes_of()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.keyframes_of) takes the cheapest source that has any:

1. [`preview_images()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.preview_images): the preview pictures the provider returned (Pexels): a few small images;
2. [`storyboard_frames()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.storyboard_frames): YouTube’s seek-bar thumbnails ([`illustration.frames`](_autosummary/illustration.frames.html.md#module-illustration.frames), the
   `[frames]` extra);
3. [`rendition_frames()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.rendition_frames): `ffmpeg` seeks into the **smallest rendition** big enough to read. Over
   HTTP a seek asks for the bytes around one moment, so an hour-long reel costs a few of its seconds.
   A hit that is only a page (NASA, the Internet Archive) is completed first, with
   [`illustration.resolve()`](_autosummary/illustration.html.md#illustration.resolve): one or two more requests.

The frames sit in the middle of equal parts of the clip ([`frame_times()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.frame_times)), never on its first
picture, which is often black. A clip that carries a `moment` is
sampled inside that span (so not from its previews, which do not say when they are). [`frame_scorer()`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.frame_scorer) scores them against the query with the package’s SigLIP
embedder. Both are the defaults of [`illustration.cascade.keyframe_stage()`](_autosummary/illustration.cascade.html.md#illustration.cascade.keyframe_stage), so the cheap part of the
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

| [`DFLT_FRAMES`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.DFLT_FRAMES)   | Frames looked at per clip.              |
|----------------------------------------------------------------|-----------------------------------------|
| [`DFLT_SOURCES`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.DFLT_SOURCES)  | Where frames come from, cheapest first. |

### Functions

| [`ffmpeg_frame`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.ffmpeg_frame)(url, t, \*[, timeout])          | The picture `t` seconds into the video at `url`, or `None` when it ends before that.                    |
|-----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| [`frame_scorer`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.frame_scorer)([embedder])                     | `(query, keyframes) -> scores`: the cosine of the query and each picture.                               |
| [`frame_times`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.frame_times)(duration, n, \*[, start])        | The middles of `n` equal parts of `duration` seconds, counted from `start`.                             |
| [`keyframes_of`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.keyframes_of)(result, \*[, n, sources])       | At most `n` frames of `result`, from the first of `sources` that has any.                               |
| [`preview_images`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.preview_images)(result, n, \*[, fetch])       | The preview pictures the provider returned with the result (`preview_frames`), `n` at most.             |
| [`rendition_frames`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.rendition_frames)(result, n, \*[, grab, ...]) | `n` frames read out of the smallest rendition.                                                          |
| [`smallest_rendition`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.smallest_rendition)(result, \*[, min_side])   | The URL of the smallest encoding whose short side is at least `min_side`; `None` when there is no file. |
| [`storyboard_frames`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.storyboard_frames)(result, n, \*[, sampler])  | `n` frames of a YouTube video's storyboard; none for a video that is not on YouTube.                    |

### Classes

| [`Keyframe`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.Keyframe)(image[, t])   | One picture of a clip; `t` is its time in seconds, when the source says.   |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------|

### Exceptions

| [`KeyframeDependencyError`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.KeyframeDependencyError)   | `ffmpeg` is not installed.   |
|----------------------------------------------------------------------------|------------------------------|

### illustration.keyframes.DFLT_FRAMES *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 4*

Frames looked at per clip. Each is one more image to fetch and embed; too few miss a scene.

### illustration.keyframes.DFLT_SOURCES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[VideoResult](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult), [int](https://docs.python.org/3/builtins/functions.html#int)], [Sequence](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[Keyframe](_autosummary/illustration.keyframes.html.md#illustration.keyframes.Keyframe)]], ...]* *= (<function preview_images>, <function storyboard_frames>, <function rendition_frames>)*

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

`embedder` is what [`illustration.frames`](_autosummary/illustration.frames.html.md#module-illustration.frames) takes: `embed_text(text)` and
`embed_pil_images(images)`, unit vectors both. Default: the package’s SigLIP (the `[rerank]`
extra), built on first use.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`Keyframe`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.Keyframe)]], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]]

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.Keyframe)]

### illustration.keyframes.preview_images(result, n, `*`, fetch=None)

The preview pictures the provider returned with the result (`preview_frames`), `n` at most.

None for a clip with a `moment`: a preview does not say when it is.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.Keyframe)]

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.Keyframe)]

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
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Keyframe`](_autosummary/illustration.keyframes.html.md#illustration.keyframes.Keyframe)]


# _autosummary/illustration.licensing.html.md

# illustration.licensing

Licence-code normalisation — one vocabulary for four provider vocabularies.

Every provider spells the same licence differently: Openverse emits `by-sa`,
Wikimedia Commons emits `cc-by-sa-4.0` (and `CC BY-SA 4.0` as the short
name), Pixabay emits `Pixabay License`. [`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) folds those
spellings onto one canonical code so the licence gate
([`illustration.schema.license_allowlist()`](_autosummary/illustration.schema.html.md#illustration.schema.license_allowlist)) can compare like with like,
instead of silently returning `[]` for two of the four built-in sources.

\*\*The safety invariant, and it is the whole reason this module is small and
boring: normalisation may never drop a restriction token.\*\* `nc`
(non-commercial) and `nd` (no-derivatives) are exactly what an allowlist
exists to exclude, so the transform only ever removes things that carry no
permission meaning — a `cc`/`cc-` prefix and a trailing version number —
and every other spelling must be listed, by hand, in [`LICENSE_ALIASES`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_ALIASES).
A code that is not recognised stays as-is and therefore fails the allowlist:
**unknown is not allowed**, in both directions.

```pycon
>>> normalize_license("cc-by-sa-4.0")
'by-sa'
>>> normalize_license("CC BY-SA 4.0")
'by-sa'
>>> normalize_license("Pixabay License")
'pixabay-license'
>>> normalize_license("cc-by-nc-nd-4.0")          # restrictions survive intact
'by-nc-nd'
>>> normalize_license(None) is None
True
```

[`display_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.display_license) is the inverse-flavoured sibling, for *showing* a
licence rather than comparing it — see its own docstring for why it works on
the recorded spelling rather than the normalised code.

### Module Attributes

| [`LICENSE_ALIASES`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_ALIASES)    | Whole-code spellings that no mechanical rule can fold, mapped by hand.                             |
|---------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`RESTRICTION_TOKENS`](_autosummary/illustration.licensing.html.md#illustration.licensing.RESTRICTION_TOKENS) | Tokens that *restrict* use.                                                                        |
| [`CC_CODES`](_autosummary/illustration.licensing.html.md#illustration.licensing.CC_CODES)           | the only ones a result may be cached or downloaded under on a rights-statement source (Europeana). |
| [`LICENSE_CONDITIONS`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_CONDITIONS) | code -> the sentence to show beside a credit.                                                      |

### Functions

| [`license_from_url`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_from_url)(value)                     | The spelling (`cc-by-sa-4.0`) a licence or rights-statement URI names, or `None`.                                                                                              |
|----------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`license_jurisdiction`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_jurisdiction)(value)                 | The jurisdiction port of a ported Creative Commons licence URI, upper-cased, or `None`.                                                                                        |
| [`license_credit`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_credit)(value)                       | How a credit line names a licence: `CC BY 3.0` and, for a ported licence, its country, `CC BY 3.0 DE`; a rights statement by its label.                                        |
| [`attribution_names_license`](_autosummary/illustration.licensing.html.md#illustration.licensing.attribution_names_license)(attribution, ...) | Whether `attribution` identifies `license` well enough to render.                                                                                                              |
| [`normalize_license`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license)(value)                    | Fold a provider's licence spelling onto one canonical, comparable code.                                                                                                        |
| [`display_license`](_autosummary/illustration.licensing.html.md#illustration.licensing.display_license)(value)                      | The conventional human spelling of a licence, for on-screen credit.                                                                                                            |
| [`mentions_license`](_autosummary/illustration.licensing.html.md#illustration.licensing.mentions_license)(attribution)               | Whether `attribution` appears to name a licence or rights status.                                                                                                              |
| [`licenses_named`](_autosummary/illustration.licensing.html.md#illustration.licensing.licenses_named)(text)                        | The canonical codes (as [`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) spells them) of every Creative Commons / public-domain licence that `text` names. |
| [`license_conditions`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_conditions)(value)                   | The conditions a licence sets beyond what its code names, as [`LICENSE_CONDITIONS`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_CONDITIONS) codes; `None` when they are not known.        |

### illustration.licensing.CC_CODES *= frozenset({'by', 'by-nc', 'by-nc-nd', 'by-nc-sa', 'by-nd', 'by-sa', 'cc0', 'pdm'})*

the only
ones a result may be cached or downloaded under on a rights-statement source
(Europeana). Exported to the TS twin through `schema/constants.json`.

* **Type:**
  The canonical codes of an open Creative Commons / public-domain licence

### illustration.licensing.LICENSE_ALIASES *= {'cc-0': 'cc0', 'cc-pdm': 'pdm', 'cc-publicdomain': 'pdm', 'cc-zero': 'cc0', 'creative-commons-attribution-license-(reuse-allowed)': 'by', 'pd': 'pdm', 'pdm-owner': 'pdm', 'public-domain': 'pdm', 'public-domain-mark': 'pdm', 'publicdomain': 'pdm', 'zero': 'cc0'}*

Whole-code spellings that no mechanical rule can fold, mapped by hand. Kept
deliberately short: every entry is a judgement that two strings name the same
permissions, and a wrong entry silently widens the gate. Every key must stay
*reachable* — `"cc-0"` was dead for a release because the version strip ran
first and turned it into `"cc"`, so a CC0 image spelled that way was dropped
by the default gate; `test_every_alias_key_is_reachable` now pins that.

### illustration.licensing.LICENSE_CONDITIONS *= {'likeness-permission': 'Get permission from an identifiable person before a commercial use.', 'no-agency-staff-in-promotion': "Do not show the agency's current staff or astronauts, or name them, to promote a product or service.", 'no-implied-endorsement': 'Do not imply that its author, its source, or a person or brand in it endorses you.', 'no-misleading-or-offensive-use': 'Do not use it in a misleading, offensive or unlawful way, above all if it shows recognisable people.', 'no-official-insignia': "Do not use an agency's or a state's insignia, logotype or emblem without its permission.", 'no-standalone-distribution': 'Do not pass the unaltered file on, on its own, even for free.', 'no-standalone-resale': 'Do not sell it unaltered, on its own (a print, a poster), or put it on another stock site.', 'no-third-party-marks-on-goods': 'If it shows a recognisable trade mark or logo, do not use it commercially on goods or services.', 'no-trademark-use': 'Do not use it as part of a trade mark, a logo, or a trade, business or service name.'}*

code -> the sentence to show beside a
credit. Sources and reasons: `misc/docs/design/license_conditions.md`. A reading aid;
the text at the result’s `license_url` is what binds.

* **Type:**
  What a licence can ask beyond what its code names

### illustration.licensing.RESTRICTION_TOKENS *= frozenset({'nc', 'nd', 'sampling'})*

Tokens that *restrict* use. Present only so the guard test can assert that
normalisation never removes one; nothing in the transform consults it.

### illustration.licensing.attribution_names_license(attribution, license, `*`, license_url=None)

Whether `attribution` identifies `license` well enough to render.

The one rule, shared by [`illustration.schema.check_attributions()`](_autosummary/illustration.schema.html.md#illustration.schema.check_attributions)
(the audit) and the providers that compose credits (illustration#48), so
the two cannot disagree. For the CC BY family the credit must name *that*
licence ([`licenses_named()`](_autosummary/illustration.licensing.html.md#illustration.licensing.licenses_named)) or contain `license_url`: “© Jane Doe”,
“Public domain”, or a different CC code do not count. For any other
licence the looser [`mentions_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.mentions_license) signal is used.

```pycon
>>> attribution_names_license("Jane Doe / CC BY-SA 4.0", "cc-by-sa-4.0")
True
>>> attribution_names_license("© Jane Doe", "cc-by-sa-4.0")
False
>>> attribution_names_license("CC BY Jane", "cc-by-nc-4.0")  # drops NC
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### illustration.licensing.display_license(value)

The conventional human spelling of a licence, for on-screen credit.

Unlike [`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) (a canonical code for *comparison*, with
the version stripped by design), this is for *display* — a credit line, a
video description, an attribution card — and works on the **recorded**
spelling rather than the normalised one, because the version is
information a normalised code deliberately drops and a credit arguably
should keep: `cc-by-sa-4.0` and a hypothetical `cc-by-sa-3.0` compare
equal under [`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) but are not the same licence to name
on screen.

Recognised Creative Commons / public-domain codes (the same vocabulary
[`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) produces) get the conventional spelling —
`"by-sa"` → `"CC BY-SA"`, `"cc0"` → `"CC0"`, `"pdm"` →
`"Public Domain Mark"` — with the recorded version appended if the input
carried one. This is presentation only: an input that does not resolve to
a known permission code is returned as recorded (whitespace collapsed,
case and version kept), never reinterpreted — it must still fail [`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license)’s consumers
(e.g. [`illustration.schema.license_allowlist()`](_autosummary/illustration.schema.html.md#illustration.schema.license_allowlist)) exactly as before.

```pycon
>>> display_license("cc-by-sa-4.0")
'CC BY-SA 4.0'
>>> display_license("CC BY-SA 4.0")
'CC BY-SA 4.0'
>>> display_license("by-sa")           # no version in the recorded spelling
'CC BY-SA'
>>> display_license("cc0"), display_license("CC0 1.0")
('CC0', 'CC0 1.0')
>>> display_license("pd"), display_license("public domain")
('Public Domain Mark', 'Public Domain Mark')
>>> display_license("cc-by-nc-nd-4.0")  # restrictions survive, same as normalize_license
'CC BY-NC-ND 4.0'
>>> display_license("Pixabay License")  # not a CC/PD code -- shown, not invented
'Pixabay License'
>>> display_license("cc-0")  # whole-code alias: "-0" is not a version
'CC0'
>>> display_license("GFDL 1.3"), display_license("PD-US-expired")
('GFDL 1.3', 'PD-US-expired')
>>> display_license("http://creativecommons.org/licenses/by-sa/4.0/")
'CC BY-SA 4.0'
>>> display_license("http://rightsstatements.org/vocab/InC/1.0/")
'In Copyright'
>>> display_license(None) is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_conditions(value)

The conditions a licence sets beyond what its code names, as
[`LICENSE_CONDITIONS`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_CONDITIONS) codes; `None` when they are not known.

```pycon
>>> license_conditions("Pixabay License")[0], license_conditions("CC0 1.0")
('no-standalone-resale', [])
>>> license_conditions("rs-inc-1.0") is license_conditions(None) is None  # not known, not "none"
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_credit(value)

How a credit line names a licence: `CC BY 3.0` and, for a ported licence, its
country, `CC BY 3.0 DE`; a rights statement by its label.

```pycon
>>> license_credit("http://creativecommons.org/licenses/by/3.0/de/")
'CC BY 3.0 DE'
>>> license_credit("https://creativecommons.org/publicdomain/mark/1.0/")
'Public Domain Mark 1.0'
>>> license_credit(None) is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_from_url(value)

The spelling (`cc-by-sa-4.0`) a licence or rights-statement URI names, or `None`.

Creative Commons licence URLs (`creativecommons.org/licenses/by-sa/4.0/`, with
or without a jurisdiction, `deed` page or `www`), the public-domain tools
(`/publicdomain/mark/1.0/` -> `pdm-1.0`, `/publicdomain/zero/1.0/` ->
`cc0-1.0`) and rightsstatements.org URIs (`/vocab/InC/1.0/` ->
`rs-inc-1.0`). A licence element outside `by`/`nc`/`nd`/`sa`, or a URI
that is none of these, gives `None`: it is never guessed at.

```pycon
>>> license_from_url("http://creativecommons.org/licenses/by-nc-nd/4.0/")
'cc-by-nc-nd-4.0'
>>> license_from_url("https://creativecommons.org/publicdomain/zero/1.0/deed.en")
'cc0-1.0'
>>> license_from_url("http://rightsstatements.org/vocab/NoC-NC/1.0/")
'rs-noc-nc-1.0'
>>> license_from_url("http://creativecommons.org/licenses/by-xx/4.0/") is None
True
>>> license_from_url("Pixabay License") is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_jurisdiction(value)

The jurisdiction port of a ported Creative Commons licence URI, upper-cased, or `None`.

[`license_from_url()`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_from_url) drops it on purpose (a port is the same licence for a
permission check), but a credit names it: `CC BY 3.0 DE`.

```pycon
>>> license_jurisdiction("http://creativecommons.org/licenses/by/3.0/de/")
'DE'
>>> license_jurisdiction("https://creativecommons.org/licenses/by/3.0/")  # unported
>>> license_jurisdiction("http://creativecommons.org/licenses/by/2.0/en-gb/legalcode")
'EN-GB'
>>> license_jurisdiction("http://rightsstatements.org/vocab/InC/1.0/") is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.licenses_named(text)

The canonical codes (as [`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) spells them) of every
Creative Commons / public-domain licence that `text` names.

Unlike [`mentions_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.mentions_license) (“does this text talk about rights at
all?”), this says *which* licence a credit line identifies, so an audit can
tell “names CC BY-SA” from “names some other licence” or “just says ©”.
Long forms are folded first (“Creative Commons Attribution-ShareAlike” ->
`by-sa`); versions are ignored, as in [`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license).

```pycon
>>> sorted(licenses_named("Alice / CC BY-SA 4.0, via Wikimedia Commons"))
['by-sa']
>>> sorted(licenses_named("Creative Commons Attribution-NonCommercial 4.0"))
['by-nc']
>>> sorted(licenses_named("Rembrandt / Public domain; CC0 1.0"))
['cc0', 'pdm']
>>> licenses_named("© Jane Doe"), licenses_named(None)
(set(), set())
```

* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.licensing.mentions_license(attribution)

Whether `attribution` appears to name a licence or rights status.

A soft, presentation-side audit signal for
[`illustration.schema.check_attributions()`](_autosummary/illustration.schema.html.md#illustration.schema.check_attributions) — CC BY / CC BY-SA require
the licence to be identified in the credit, and some providers’ raw
attribution text (notably Wikimedia Commons’ `extmetadata.Attribution`,
illustration#22) is sometimes just the author’s name with no licence
mentioned at all, even when the file’s `license`/`license_url` fields
are populated and correct. This never changes what a licence *is* — it
only flags text that does not visibly say what it is, for a caller to
review or fall back on `author`/`license`/`license_url` themselves.

```pycon
>>> mentions_license("Alice / CC BY-SA 4.0, via Wikimedia Commons")
True
>>> mentions_license("Public domain, via Wikimedia Commons")
True
>>> mentions_license("EliziR")            # illustration#22: bare author name
False
>>> mentions_license("Use freely, credit ACME")  # custom wording, no licence named
False
>>> mentions_license(None)
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### illustration.licensing.normalize_license(value)

Fold a provider’s licence spelling onto one canonical, comparable code.

Lower-cases, unifies separators to `-`, strips a trailing version and a
leading `cc-`, then applies [`LICENSE_ALIASES`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_ALIASES). Returns `None` for
`None`/blank — an absent licence is never a code.

```pycon
>>> normalize_license("by-sa"), normalize_license("cc0"), normalize_license("CC0 1.0")
('by-sa', 'cc0', 'cc0')
>>> normalize_license("Pexels License"), normalize_license("  BY  ")
('pexels-license', 'by')
>>> normalize_license("public domain"), normalize_license("cc-by-3.0")
('pdm', 'by')
>>> normalize_license("cc-0")  # the version strip would otherwise eat "-0"
'cc0'
>>> normalize_license("")  is None
True
>>> normalize_license("http://creativecommons.org/licenses/by-sa/4.0/")
'by-sa'
>>> normalize_license("http://rightsstatements.org/vocab/InC/1.0/")  # never an open code
'rs-inc'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/illustration.moments.html.md

# illustration.moments

Moment retrieval in long footage: which span of a video answers a narration beat (#86, part of #37).

A reel of an hour is not a clip. Once it is cut into shots
([`illustration.shots.detect_shots()`](_autosummary/illustration.shots.html.md#illustration.shots.detect_shots)), a beat of narration (a query and a
duration) is answered in three steps, each a small function with a seam:

1. **Score each shot** by what is known of it, from several signals that never share a scale:
   [`frame_shot_scores()`](_autosummary/illustration.moments.html.md#illustration.moments.frame_shot_scores) max-pools the frame scores (the SigLIP scores of
   [`illustration.frames`](_autosummary/illustration.frames.html.md#module-illustration.frames)) that fall inside a shot, “any part matches”, and
   [`transcript_shot_scores()`](_autosummary/illustration.moments.html.md#illustration.moments.transcript_shot_scores) scores the words said in it against the query
   > (`text_scorer=` swaps the plain word-overlap for anything better).
2. **Fuse the rankings** ([`rank_shots()`](_autosummary/illustration.moments.html.md#illustration.moments.rank_shots)): rank-based reciprocal rank fusion, as the package
   does across providers, so a frame score and a transcript score are never added. Equal scores
   share a rank (`ir.fuse_hits` numbers them in list order, which here would let time decide a
   tie), and ties across signals go to the earlier shot. A signal that is absent is left out; with
   one signal the ranking is that signal’s.
3. **Choose the span** ([`best_moment()`](_autosummary/illustration.moments.html.md#illustration.moments.best_moment)): around the best shot, as long as the beat, no
   more than the footage, on a shot boundary when it can be: a shot longer than the beat is
   cut around the best frame, a shorter one takes its better neighbour until it is long enough.

**Which error costs more.** A span a little *too short* loses the end of the answer; one \*too
long\* spends the beat’s time on other footage. The beat’s length is the editor’s ask, so the span
is as long as the beat (never longer) and contains the best shot, or the best part of it, whenever
the beat is at least as long as that shot; footage shorter than the beat is returned whole, shorter
than asked, rather than padded with nothing.

[`find_moment()`](_autosummary/illustration.moments.html.md#illustration.moments.find_moment) is the three in one call; [`with_moment()`](_autosummary/illustration.moments.html.md#illustration.moments.with_moment) puts the result on a
[`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult) (`moment`).

```pycon
>>> from illustration.schema import TimeSpan
>>> shots = [TimeSpan(start=0, end=4), TimeSpan(start=4, end=10), TimeSpan(start=10, end=12)]
>>> m = find_moment(shots, "red kite", frame_scores=[(1, .1), (6, .9), (11, .2)], target_s=3)
>>> (m.start, m.end)
(4.5, 7.5)
```

### Module Attributes

| [`DFLT_RRF_K`](_autosummary/illustration.moments.html.md#illustration.moments.DFLT_RRF_K)   | The reciprocal-rank-fusion constant (`ir.fuse_hits`'s own default).   |
|---------------------------------------------------------------|-----------------------------------------------------------------------|

### Functions

| [`best_moment`](_autosummary/illustration.moments.html.md#illustration.moments.best_moment)(shots, ranked, \*, target_s[, ...])    | The span of about `target_s` seconds around the best of `ranked` (see the module docstring).             |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| [`find_moment`](_autosummary/illustration.moments.html.md#illustration.moments.find_moment)(shots, query, \*, target_s[, ...])     | The span of `shots` that best answers `query` in `target_s` seconds: score, fuse, choose.                |
| [`frame_shot_scores`](_autosummary/illustration.moments.html.md#illustration.moments.frame_shot_scores)(shots, frame_scores)             | Per shot, the best score of the frames inside it (max-pool), `None` where it has no frame.               |
| [`rank_shots`](_autosummary/illustration.moments.html.md#illustration.moments.rank_shots)(shots, signals, \*[, weights, rrf_k])   | The shots, best first, fused by rank across the `signals` (name -> a score per shot, `None` = unscored). |
| [`transcript_shot_scores`](_autosummary/illustration.moments.html.md#illustration.moments.transcript_shot_scores)(shots, segments, query, \*) | Per shot, the best `text_scorer(query, words)` over the segments that overlap it.                        |
| [`with_moment`](_autosummary/illustration.moments.html.md#illustration.moments.with_moment)(result, moment)                        | `result` with its `moment` set (a copy; the span that matched the query).                                |
| [`word_overlap`](_autosummary/illustration.moments.html.md#illustration.moments.word_overlap)(query, text)                          | The share of the query's words that `text` has, 0 to 1.                                                  |

### Classes

| [`ScoredShot`](_autosummary/illustration.moments.html.md#illustration.moments.ScoredShot)(index, span, score, signals)   | A shot and what the signals said of it; `score` is the fused (ordinal) score.   |
|--------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|

### illustration.moments.DFLT_RRF_K *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 60*

The reciprocal-rank-fusion constant (`ir.fuse_hits`’s own default).

### *class* illustration.moments.ScoredShot(index, span, score, signals)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A shot and what the signals said of it; `score` is the fused (ordinal) score.

### illustration.moments.best_moment(shots, ranked, `*`, target_s, anchor_t=None)

The span of about `target_s` seconds around the best of `ranked` (see the module docstring).

A best shot longer than `target_s` is cut to it, centred on `anchor_t` (the best frame’s
time) when that is inside the shot, else on the shot’s middle, and kept inside the shot. A shorter
one grows through its better-ranked neighbour, one shot at a time, until it is long enough; the
span is then cut to `target_s` and always keeps the best shot whole. Footage shorter than
`target_s` is returned whole. `shots` must be in time order and touch.

* **Return type:**
  [`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan)

### illustration.moments.find_moment(shots, query, \*, target_s, frame_scores=None, segments=None, text_scorer=<function word_overlap>, min_text_score=0.0, weights=None, rrf_k=60)

The span of `shots` that best answers `query` in `target_s` seconds: score, fuse, choose.

Give `frame_scores` (`(t, score)`), `segments` (`(start, end, words)`) or both.
`weights` may name `"frames"` and `"transcript"`; one for a signal not given is ignored.
Raises when no signal scored any shot. A signal whose scores are all equal (a failed model’s
zeros) still ranks, by time; check the scores are informative before trusting the span.

* **Return type:**
  [`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan)

### illustration.moments.frame_shot_scores(shots, frame_scores)

Per shot, the best score of the frames inside it (max-pool), `None` where it has no frame.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### illustration.moments.rank_shots(shots, signals, `*`, weights=None, rrf_k=60)

The shots, best first, fused by rank across the `signals` (name -> a score per shot, `None` = unscored).

Each shot’s `score` is the sum over the signals that ranked it of `weight / (rrf_k + rank)`
(ranks from 1; equal scores share a rank), also with a single signal, so the score is always
ordinal. A shot a signal has no score for is absent from that signal’s ranking, not worst in it;
a non-finite score counts as none. Equal fused scores go to the earlier shot. Shots no signal
scored come last, in time order, with score 0. `weights` (finite, above 0) may name only
the given signals.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ScoredShot`](_autosummary/illustration.moments.html.md#illustration.moments.ScoredShot)]

### illustration.moments.transcript_shot_scores(shots, segments, query, \*, text_scorer=<function word_overlap>, min_text_score=0.0)

Per shot, the best `text_scorer(query, words)` over the segments that overlap it.

`None` where no segment overlaps the shot or none scores above `min_text_score`: speech that
shares no word with the query is no evidence, and zeros must not rank the shots among themselves.
A scorer whose scale goes below 0 (a log-probability) sets `min_text_score` lower, or `None`
to let every finite score count.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### illustration.moments.with_moment(result, moment)

`result` with its `moment` set (a copy; the span that matched the query).

* **Return type:**
  [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult)

### illustration.moments.word_overlap(query, text)

The share of the query’s words that `text` has, 0 to 1.

```pycon
>>> word_overlap("red kite flying", "A red kite over the hill"), word_overlap("", "x")
(0.6666666666666666, 0.0)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)


# _autosummary/illustration.persistence.html.md

# illustration.persistence

Persist curation/selection decisions as `lacing` standoff annotations (R2 §6).

Per R2 §6, a director’s curation decisions should be **standoff annotations**, not
destructive edits: a beat → its chosen image, layered so a human override is a
*new* annotation that supersedes (never overwrites) the machine’s choice, with
full provenance. The ecosystem already has exactly this — `lacing` (the
standoff annotation system: typed `Annotation` envelope, W3C PROV-O provenance,
append-only, OTIO export). This module is the thin adapter that maps an
illustration [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult) onto lacing — it does
**not** reinvent an annotation store.

A stored selection carries the **rights record** — `license`, `license_url`,
`attribution`, `source_page_url`, `author`, `author_url`, `cacheable`
([`illustration.schema.RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)) — alongside the candidate’s identity,
under the same field names [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) uses. The
annotation is the durable artifact; a URL alone stops being able to answer “may
we ship this, and whom must we credit?” the moment the link rots or the
aggregator re-tags the file, and that is the one field set no later step can
reconstruct.

One deliberate modeling choice: a “best image for beat *i*” selection is a *graph*
relation (beat → candidate), not inherently time-keyed — but `lacing` is
interval-keyed, and at selection time the storyboard has no rendered timeline
yet. So selections are keyed on an **ordinal beat-index timeline**
(`RationalTime(i, rate=1)` = “beat *i*”), which is honest (a storyboard *is* an
ordered sequence) and lets the real render timeline stay a separate concern. If a
general “selection track” facade proves worth sharing, it belongs upstream in
`lacing`; this stays a domain-specific adapter.

Behind the optional `[persist]` extra (`lacing`); imported lazily so base
`illustration` never requires it.

```pycon
>>> # offline doctest needs lacing; skipped if the extra isn't installed
>>> import importlib.util
>>> if importlib.util.find_spec("lacing"):
...     from illustration.sequence import SequenceResult, SequenceSelection, BeatSelection
...     from illustration.schema import ImageResult
...     r = SequenceResult(beats=["dawn harbour"], selection=SequenceSelection(
...         selections=[BeatSelection(beat_index=0,
...             chosen=ImageResult(provider="p", id="x", url="u", score=0.9))]))
...     store = persist_sequence(r)
...     resolve_selection(store, 0)["selected"]["id"]
```

### Module Attributes

| [`SELECTION_SCHEMA_URI`](_autosummary/illustration.persistence.html.md#illustration.persistence.SELECTION_SCHEMA_URI)   | The lacing body-schema URI for an illustration selection annotation.   |
|-------------------------------------------------------------------------|------------------------------------------------------------------------|
| [`SELECTIONS_TIER`](_autosummary/illustration.persistence.html.md#illustration.persistence.SELECTIONS_TIER)        | The lacing tier selections live on.                                    |

### Functions

| [`persist_sequence`](_autosummary/illustration.persistence.html.md#illustration.persistence.persist_sequence)(result, \*[, store, actor, ...])   | Persist a [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult) as lacing annotations.   |
|------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`record_override`](_autosummary/illustration.persistence.html.md#illustration.persistence.record_override)(store, beat_index, chosen, \*)      | Append a director override for `beat_index` (a new, superseding annotation).                                                            |
| [`resolve_selection`](_autosummary/illustration.persistence.html.md#illustration.persistence.resolve_selection)(store, beat_index)                | The *active* selection body for a beat — the latest annotation wins.                                                                    |
| [`resolved_selections`](_autosummary/illustration.persistence.html.md#illustration.persistence.resolved_selections)(store)                          | The active selection body per beat index (resolved over all overrides).                                                                 |
| [`export_otio`](_autosummary/illustration.persistence.html.md#illustration.persistence.export_otio)(store[, target])                        | Export the annotation store to OpenTimelineIO (needs `lacing[otio]`).                                                                   |

### Classes

| [`SelectionBody`](_autosummary/illustration.persistence.html.md#illustration.persistence.SelectionBody)(\*, beat, beat_index, source[, ...])   | The typed body of an illustration selection annotation (lacing body schema).   |
|-------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|

### illustration.persistence.SELECTIONS_TIER *= 'selections'*

The lacing tier selections live on.

### illustration.persistence.SELECTION_SCHEMA_URI *= 'annot://schema/illustration-selection/v1'*

The lacing body-schema URI for an illustration selection annotation.

### *class* illustration.persistence.SelectionBody(\*, beat, beat_index, source, selected=None, candidates=<factory>, forced_duplicate=False, reason=None)

Bases: `BaseModel`

The typed body of an illustration selection annotation (lacing body schema).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {'extra': 'forbid'}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.persistence.export_otio(store, target=None)

Export the annotation store to OpenTimelineIO (needs `lacing[otio]`).

Thin passthrough to lacing’s OTIO adapter, so selections can flow into video
tools. Returns the bytes when `target` is None, else writes the file.

* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.persistence.persist_sequence(result, `*`, store=None, actor='agent:illustration-curate', activity='infer', at_time=None)

Persist a [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult) as lacing annotations.

One `selections`-tier annotation per beat (machine choices), keyed on the
ordinal beat timeline. Returns the store (a fresh `lacing.MemoryStore` when
`store` is None). `at_time` (a `lacing.RationalTime`) overrides the
provenance timestamp — pass it for deterministic ordering in tests; defaults
to wall-clock `RationalTime.now()`.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.persistence.record_override(store, beat_index, chosen, `*`, beat=None, actor='user:director', reason=None, at_time=None)

Append a director override for `beat_index` (a new, superseding annotation).

Never mutates the machine’s annotation — the override is a fresh annotation on
the same beat, with `provenance.was_derived_from` pointing at the most-recent
prior selection (STAM-style append-only layering). Returns the new annotation.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.persistence.resolve_selection(store, beat_index)

The *active* selection body for a beat — the latest annotation wins.

Resolves machine choice vs. director override by provenance timestamp, so a
later override supersedes the machine’s choice without deleting it.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.persistence.resolved_selections(store)

The active selection body per beat index (resolved over all overrides).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]


# _autosummary/illustration.providers.html.md

# illustration.providers

Built-in provider sources, registered on import.

Importing [`illustration`](_autosummary/illustration.html.md#module-illustration) imports this package, which instantiates and
registers each built-in [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource). A
third-party provider registers itself the same way:
`illustration.register_source(MySource())`.

(This subpackage is named `providers` rather than `sources` so it does not
shadow the public `illustration.sources` registry view.)

### Classes

| [`EuropeanaVideoSource`](_autosummary/illustration.providers.html.md#illustration.providers.EuropeanaVideoSource)(\*[, session])            | Pure-search adapter for Europeana's video records (`europeana_video`).                                                                         |
|-------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| [`InternetArchiveVideoSource`](_autosummary/illustration.providers.html.md#illustration.providers.InternetArchiveVideoSource)(\*[, session, ...]) | Search adapter for the Internet Archive's licensed movies (`internet_archive_video`).                                                          |
| [`LocVideoSource`](_autosummary/illustration.providers.html.md#illustration.providers.LocVideoSource)(\*[, session])                  | Search adapter for the National Screening Room (`loc_video`).                                                                                  |
| [`NasaVideoSource`](_autosummary/illustration.providers.html.md#illustration.providers.NasaVideoSource)(\*[, session])                 | Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).                                                               |
| [`OpenverseSource`](_autosummary/illustration.providers.html.md#illustration.providers.OpenverseSource)(\*[, session])                 | Pure-search adapter for the Openverse image API (anonymous tier).                                                                              |
| [`PexelsSource`](_autosummary/illustration.providers.html.md#illustration.providers.PexelsSource)(\*[, session])                    | Pure-search adapter for the Pexels photo API.                                                                                                  |
| [`PexelsVideoSource`](_autosummary/illustration.providers.html.md#illustration.providers.PexelsVideoSource)(\*[, session])               | Pure-search adapter for the Pexels video API (`pexels_video`).                                                                                 |
| [`PixabaySource`](_autosummary/illustration.providers.html.md#illustration.providers.PixabaySource)(\*[, session])                   | Pure-search adapter for the Pixabay image API.                                                                                                 |
| [`PixabayVideoSource`](_autosummary/illustration.providers.html.md#illustration.providers.PixabayVideoSource)(\*[, session])              | Pure-search adapter for the Pixabay video API (`pixabay_video`).                                                                               |
| [`WikimediaSource`](_autosummary/illustration.providers.html.md#illustration.providers.WikimediaSource)(\*[, session])                 | Pure-search adapter for Wikimedia Commons (MediaWiki Action API).                                                                              |
| [`WikimediaVideoSource`](_autosummary/illustration.providers.html.md#illustration.providers.WikimediaVideoSource)(\*[, session])            | Wikimedia Commons **video** (`wikimedia_video`): the image source's search restricted to `filetype:video`, asking for `videoinfo` derivatives. |

### *class* illustration.providers.EuropeanaVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for Europeana’s video records (`europeana_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.europeana.eu/record/v2/search.json'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'media': 'true', 'profile': 'standard', 'qf': ['TYPE:VIDEO'], 'reusability': 'open'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='europeana_video', description='European archival and cultural video; per-record CC or rights-statement URIs.', requires_key=True, homepage='https://www.europeana.eu', default_cacheable=False, license_note='Per-record rights URI (CC / rightsstatements.org): gate with license_allow.', rate_limit='no throttling, but pauses between calls are requested', tags=('archival', 'heritage', 'editorial', 'keyed', 'rights-uris'), media_type='video')*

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
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

### *class* illustration.providers.InternetArchiveVideoSource(`*`, session=None, require_license=True)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the Internet Archive’s licensed movies (`internet_archive_video`).

`require_license` (default `True`) skips an item whose `licenseurl` is not one
accepted Creative Commons / public-domain URL; `False` keeps it with no licence.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://archive.org/advancedsearch.php'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'fl[]': ['identifier', 'title', 'description', 'creator', 'licenseurl', 'subject', 'date'], 'output': 'json'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='internet_archive_video', description='Internet Archive movies with a Creative Commons or public-domain licence URL.', requires_key=False, homepage='https://archive.org/details/movies', default_cacheable=True, license_note="Per-item licenseurl, the uploader's unverified claim: only CC licences and public-domain tools are kept. Terms speak of research use; read the item page.", rate_limit='undocumented (anonymous); heavy use may be throttled', tags=('archival', 'keyless', 'lazy-resolve', 'uploader-licensed'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'internet_archive_video'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': None, 'size': None}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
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
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

### *class* illustration.providers.LocVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the National Screening Room (`loc_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://www.loc.gov/collections/national-screening-room/'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'at': 'results,pagination', 'fo': 'json'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='loc_video', description='Library of Congress National Screening Room: historical film.', requires_key=False, homepage='https://www.loc.gov/collections/national-screening-room/', default_cacheable=False, license_note='No per-item licence: mostly free of known restrictions, but rights assessment is yours. Credit the Library of Congress.', rate_limit='20 requests/minute, one-hour block beyond it', tags=('archival', 'history', 'keyless'), media_type='video')*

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

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'c'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

### *class* illustration.providers.NasaVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://images-api.nasa.gov/search'*

Search endpoint URL. Required.

#### extra_hosts *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)* *= frozenset({'images-assets.nasa.gov'})*

Other hosts of the SAME API this source may call through `_get(url=...)` (a
lookup that lives on a sibling host, e.g. an asset store). Empty by default: a
request goes only to [`endpoint`](_autosummary/illustration.providers.html.md#illustration.providers.NasaVideoSource.endpoint)’s host, because the key rides on it. Set
it only for a source that sends no key (or whose key is valid on those hosts).

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'media_type': 'video'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='nasa_video', description="NASA's video library: space and aeronautics, public domain with conditions.", requires_key=False, homepage='https://images.nasa.gov', default_cacheable=True, license_note='US Government work (generally not copyrighted): acknowledge NASA, imply no endorsement, no NASA insignia, permission for identifiable people (commercial).', rate_limit='undocumented (anonymous); deep paging stops at 10,000 results', tags=('archival', 'space', 'public-domain', 'keyless', 'lazy-resolve'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'nasa_video'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': None, 'size': None}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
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
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

### *class* illustration.providers.OpenverseSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Openverse image API (anonymous tier).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.openverse.org/v1/images/'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='openverse', description='800M+ CC / public-domain images aggregated from 50+ sources.', requires_key=False, homepage='https://openverse.org', default_cacheable=True, license_note='Per-result CC/PD license; preserve attribution for BY-family.', rate_limit='anonymous: 20/min, 200/day', tags=('open', 'cc', 'public-domain', 'breadth'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 20*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'openverse'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': {'choices': {'illustration', 'photo'}, 'coerce': <function OpenverseSource.<lambda>>, 'name': 'category'}, 'license_type': 'license_type', 'orientation': {'coerce': <function OpenverseSource.<lambda>>, 'name': 'aspect_ratio'}, 'safe': {'coerce': <function OpenverseSource.<lambda>>, 'name': 'mature'}, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page_size'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

### *class* illustration.providers.PexelsSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Pexels photo API.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.pexels.com/v1/search'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pexels', description='Curated high-quality stock photos under the Pexels License.', requires_key=True, homepage='https://www.pexels.com', default_cacheable=True, license_note='Single Pexels License (commercial OK); credit photographer + backlink.', rate_limit='200/hour, 20,000/month', tags=('stock', 'photos', 'keyed'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 80*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pexels'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': 'color', 'content_type': None, 'license_type': None, 'orientation': {'choices': {'landscape', 'portrait', 'square'}, 'name': 'orientation'}, 'safe': None, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'per_page'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'query'*

Native name of the free-text query parameter.

### *class* illustration.providers.PexelsVideoSource(`*`, session=None)

Bases: [`PexelsSource`](_autosummary/illustration.providers.pexels.html.md#illustration.providers.pexels.PexelsSource)

Pure-search adapter for the Pexels video API (`pexels_video`).

The photo source’s auth (raw `Authorization` key, the same `PEXELS_API_KEY`),
paging and licence; its own endpoint and result. There is no duration filter on
this endpoint (only on the popular one), so `min_duration` / `max_duration`
are the façade’s post-filter. `has_audio` is not in the API and stays `None`.
The file links are signed player URLs: each rendition records no expiry, and a
link is never an identity (the video’s `id` is).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.pexels.com/v1/videos/search'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pexels_video', description='Curated stock video under the Pexels License.', requires_key=True, homepage='https://www.pexels.com/videos/', default_cacheable=True, license_note='Single Pexels License (commercial OK); credit the videographer + backlink.', rate_limit='200/hour, 20,000/month', tags=('stock', 'video', 'keyed'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pexels_video'*

Registry key, e.g. `"openverse"`. Required.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': {'choices': {'landscape', 'portrait', 'square'}, 'name': 'orientation'}, 'safe': None, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

### *class* illustration.providers.PixabaySource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Pixabay image API.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://pixabay.com/api/'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pixabay', description='Free commercial-use images; license permits caching + self-hosting.', requires_key=True, homepage='https://pixabay.com', default_cacheable=True, license_note='Single Pixabay Content License; download-to-own-server (no hotlink).', rate_limit='100/60s (raisable); responses must be cached 24h', tags=('stock', 'free-commercial', 'keyed', 'cacheable'), media_type='image')*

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

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'per_page'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

### *class* illustration.providers.PixabayVideoSource(`*`, session=None)

Bases: [`PixabaySource`](_autosummary/illustration.providers.pixabay.html.md#illustration.providers.pixabay.PixabaySource)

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

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pixabay_video', description='Free commercial-use stock video under the Pixabay Content License.', requires_key=True, homepage='https://pixabay.com/videos/', default_cacheable=True, license_note='Single Pixabay Content License (commercial OK, no attribution required); show the source.', rate_limit='100/60s (raisable); responses must be cached 24h', tags=('stock', 'video', 'free-commercial', 'keyed', 'cacheable'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pixabay_video'*

Registry key, e.g. `"openverse"`. Required.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': {'coerce': <function PixabayVideoSource.<lambda>>, 'name': 'safesearch'}, 'size': {'choices': {'large', 'medium', 'small'}, 'coerce': <function PixabayVideoSource.<lambda>>, 'name': 'min_width'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

### *class* illustration.providers.WikimediaSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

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

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='wikimedia', description='140M+ free media files with deep per-file metadata; no key.', requires_key=False, homepage='https://commons.wikimedia.org', default_cacheable=True, license_note='Per-file license varies (CC/PD; some share-alike) — gate for commercial use.', rate_limit='etiquette-bound (descriptive User-Agent required)', tags=('open', 'historical', 'editorial', 'breadth', 'no-key'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 50*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'wikimedia'*

Registry key, e.g. `"openverse"`. Required.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'gsrsearch'*

Native name of the free-text query parameter.

### *class* illustration.providers.WikimediaVideoSource(`*`, session=None)

Bases: [`WikimediaSource`](_autosummary/illustration.providers.wikimedia.html.md#illustration.providers.wikimedia.WikimediaSource)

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

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='wikimedia_video', description='Free video files from Wikimedia Commons (WebM/Ogg); no key.', requires_key=False, homepage='https://commons.wikimedia.org', default_cacheable=True, license_note='Per-file license varies (CC/PD; some share-alike) — gate for commercial use.', rate_limit='etiquette-bound (descriptive User-Agent required)', tags=('open', 'historical', 'editorial', 'archival', 'no-key'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 49*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'wikimedia_video'*

Registry key, e.g. `"openverse"`. Required.

### Modules

| [`europeana`](_autosummary/illustration.providers.europeana.html.md#module-illustration.providers.europeana)               | Europeana video source — archival and cultural footage, **API key required**.           |
|------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| [`internet_archive`](_autosummary/illustration.providers.internet_archive.html.md#module-illustration.providers.internet_archive) | Internet Archive source (`internet_archive_video`): keyless, licensed movies only.      |
| [`loc`](_autosummary/illustration.providers.loc.html.md#module-illustration.providers.loc)                           | Library of Congress National Screening Room source (`loc_video`): keyless film history. |
| [`nasa`](_autosummary/illustration.providers.nasa.html.md#module-illustration.providers.nasa)                         | NASA Image and Video Library source (`nasa_video`): keyless search, lazy renditions.    |
| [`openverse`](_autosummary/illustration.providers.openverse.html.md#module-illustration.providers.openverse)               | Openverse source — 800M+ openly-licensed / public-domain images, **no key**.            |
| [`pexels`](_autosummary/illustration.providers.pexels.html.md#module-illustration.providers.pexels)                     | Pexels source — high-quality stock photos, **API key required**.                        |
| [`pixabay`](_autosummary/illustration.providers.pixabay.html.md#module-illustration.providers.pixabay)                   | Pixabay source — free commercial-use images, **API key required (query param)**.        |
| [`wikimedia`](_autosummary/illustration.providers.wikimedia.html.md#module-illustration.providers.wikimedia)               | Wikimedia Commons source — 140M+ free media, **no key**, deep file metadata.            |


# _autosummary/illustration.providers.europeana.html.md

# illustration.providers.europeana

Europeana video source — archival and cultural footage, **API key required**.

Europeana (`https://api.europeana.eu/record/v2/search.json`) aggregates European
heritage collections (newsreels, broadcast archives; Open Beelden and EUscreen among
them) and is the free source with the cleanest machine-readable rights: every record
carries a `rights` **URI**, a Creative Commons licence or a rightsstatements.org
statement. [`illustration.licensing.license_from_url()`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_from_url) folds the first onto the
package’s one licence vocabulary; a rights statement (`InC`, `NoC-NC`, …) folds
to its own code, which never passes the allowlist.

The search asks for `TYPE:VIDEO` records that are playable (`media=true`) and open
(`reusability=open`). The key is a query parameter, `wskey`. A search hit carries no
duration: it comes from the record endpoint’s `webResources`, so `resolve()`
fetches it for the items a caller shortlists (and the façade’s `min_duration` /
`max_duration` apply to a hit that has one).

### Classes

| [`EuropeanaVideoSource`](_autosummary/illustration.providers.europeana.html.md#illustration.providers.europeana.EuropeanaVideoSource)(\*[, session])   | Pure-search adapter for Europeana's video records (`europeana_video`).   |
|----------------------------------------------------------------------------------------|--------------------------------------------------------------------------|

### *class* illustration.providers.europeana.EuropeanaVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for Europeana’s video records (`europeana_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.europeana.eu/record/v2/search.json'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'media': 'true', 'profile': 'standard', 'qf': ['TYPE:VIDEO'], 'reusability': 'open'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='europeana_video', description='European archival and cultural video; per-record CC or rights-statement URIs.', requires_key=True, homepage='https://www.europeana.eu', default_cacheable=False, license_note='Per-record rights URI (CC / rightsstatements.org): gate with license_allow.', rate_limit='no throttling, but pauses between calls are requested', tags=('archival', 'heritage', 'editorial', 'keyed', 'rights-uris'), media_type='video')*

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
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)


# _autosummary/illustration.providers.internet_archive.html.md

# illustration.providers.internet_archive

Internet Archive source (`internet_archive_video`): keyless, licensed movies only.

`GET https://archive.org/advancedsearch.php?q=...&output=json` needs no key. A search
hit carries the identifier, title, description, creator, subjects and the item’s
`licenseurl`, but **not** its files: those take one more call
(`/metadata/{identifier}`), so they live in
[`InternetArchiveVideoSource.resolve()`](_autosummary/illustration.providers.internet_archive.html.md#illustration.providers.internet_archive.InternetArchiveVideoSource.resolve), called only for a shortlisted result. A search
result’s `url` is therefore its details page (never a media link) until it is resolved.

**Licence: fails closed.** Rights sit per item in the `licenseurl` field, which most
items do not have. An item is kept only when that field is **one** Creative Commons
licence or public-domain tool URL that [`illustration.licensing.license_from_url()`](_autosummary/illustration.licensing.html.md#illustration.licensing.license_from_url)
reads (`/licenses/by-sa/4.0/`, `/publicdomain/mark/1.0/`, `/publicdomain/zero/1.0/`,
with or without `www`, `https`, a jurisdiction port or a trailing slash). It is
recorded under the code that URL names, `nc` and `nd` included, so the licence gate
does with it what it does with any other source’s (the default allowlist drops NC and ND).
No `licenseurl`, two different ones, a URL that is not a CC licence or tool (a
rights statement, a bare `/licenses/publicdomain/` with no version, any other page),
or rights in free text only: the item is skipped. `require_license=False` keeps such
items instead, with `license=None` and `cacheable=False`, so they fail the gate.

The search asks for `mediatype:movies AND licenseurl:*` to spare the skipped items, but
each item is still checked, and [`resolve()`](_autosummary/illustration.providers.internet_archive.html.md#illustration.providers.internet_archive.InternetArchiveVideoSource.resolve) re-reads the
licence from the item’s own metadata (the hit takes that one, or none).

`licenseurl` is the **uploader’s** claim, which the Archive does not verify: a 1940s
feature film marked with the Public Domain Mark may or may not be. The terms of use also
speak of scholarship and research use; both are why this is not a default video source
(name it, `source="internet_archive_video"`) and why a caller should read the item’s
page (`source_page_url`) before publishing a hit.

### Module Attributes

| [`IA_LICENSE_CODES`](_autosummary/illustration.providers.internet_archive.html.md#illustration.providers.internet_archive.IA_LICENSE_CODES)   | The canonical codes ([`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license)) an item may carry: the six Creative Commons licences and the two public-domain tools.   |
|---------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Classes

| [`InternetArchiveVideoSource`](_autosummary/illustration.providers.internet_archive.html.md#illustration.providers.internet_archive.InternetArchiveVideoSource)(\*[, session, ...])   | Search adapter for the Internet Archive's licensed movies (`internet_archive_video`).   |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|

### illustration.providers.internet_archive.IA_LICENSE_CODES *= frozenset({'by', 'by-nc', 'by-nc-nd', 'by-nc-sa', 'by-nd', 'by-sa', 'cc0', 'pdm'})*

The canonical codes ([`normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license)) an item may
carry: the six Creative Commons licences and the two public-domain tools.

### *class* illustration.providers.internet_archive.InternetArchiveVideoSource(`*`, session=None, require_license=True)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the Internet Archive’s licensed movies (`internet_archive_video`).

`require_license` (default `True`) skips an item whose `licenseurl` is not one
accepted Creative Commons / public-domain URL; `False` keeps it with no licence.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://archive.org/advancedsearch.php'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'fl[]': ['identifier', 'title', 'description', 'creator', 'licenseurl', 'subject', 'date'], 'output': 'json'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='internet_archive_video', description='Internet Archive movies with a Creative Commons or public-domain licence URL.', requires_key=False, homepage='https://archive.org/details/movies', default_cacheable=True, license_note="Per-item licenseurl, the uploader's unverified claim: only CC licences and public-domain tools are kept. Terms speak of research use; read the item page.", rate_limit='undocumented (anonymous); heavy use may be throttled', tags=('archival', 'keyless', 'lazy-resolve', 'uploader-licensed'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'internet_archive_video'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': None, 'size': None}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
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
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)


# _autosummary/illustration.providers.loc.html.md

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
(a [`ProviderError`](_autosummary/illustration.errors.html.md#illustration.errors.ProviderError) here). The response shape was checked
against a live call on 2026-12-08.

### Classes

| [`LocVideoSource`](_autosummary/illustration.providers.loc.html.md#illustration.providers.loc.LocVideoSource)(\*[, session])   | Search adapter for the National Screening Room (`loc_video`).   |
|----------------------------------------------------------------------------------|-----------------------------------------------------------------|

### *class* illustration.providers.loc.LocVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the National Screening Room (`loc_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://www.loc.gov/collections/national-screening-room/'*

Search endpoint URL. Required.

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'at': 'results,pagination', 'fo': 'json'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='loc_video', description='Library of Congress National Screening Room: historical film.', requires_key=False, homepage='https://www.loc.gov/collections/national-screening-room/', default_cacheable=False, license_note='No per-item licence: mostly free of known restrictions, but rights assessment is yours. Credit the Library of Congress.', rate_limit='20 requests/minute, one-hour block beyond it', tags=('archival', 'history', 'keyless'), media_type='video')*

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

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'c'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.


# _autosummary/illustration.providers.nasa.html.md

# illustration.providers.nasa

NASA Image and Video Library source (`nasa_video`): keyless search, lazy renditions.

`GET https://images-api.nasa.gov/search?q=...&media_type=video` needs no key. A search
hit carries the title, description, centre, keywords, photographer and preview images but
**not** the playable files or the duration: those take one more call per chosen item
(`/asset/{nasa_id}` for the file list, the `metadata.json` it lists for the length), so
they live in [`NasaVideoSource.resolve()`](_autosummary/illustration.providers.nasa.html.md#illustration.providers.nasa.NasaVideoSource.resolve), called only for a shortlisted result. A
search result’s `url` is therefore its page (never a media link) until it is resolved.

Licence. NASA material is generally not copyrighted, but there is no per-item licence
field. Every hit is recorded as [`NASA_LICENSE`](_autosummary/illustration.providers.nasa.html.md#illustration.providers.nasa.NASA_LICENSE) (`PD-USGov`, shown as a US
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

| [`NASA_LICENSE`](_autosummary/illustration.providers.nasa.html.md#illustration.providers.nasa.NASA_LICENSE)   | The licence code a NASA-made item is recorded under (see the module docstring).   |
|-----------------------------------------------------------------|-----------------------------------------------------------------------------------|

### Classes

| [`NasaVideoSource`](_autosummary/illustration.providers.nasa.html.md#illustration.providers.nasa.NasaVideoSource)(\*[, session])   | Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).   |
|-----------------------------------------------------------------------------------|------------------------------------------------------------------------------------|

### illustration.providers.nasa.NASA_LICENSE *= 'PD-USGov'*

The licence code a NASA-made item is recorded under (see the module docstring).

### *class* illustration.providers.nasa.NasaVideoSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Search adapter for the NASA Image and Video Library, videos only (`nasa_video`).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://images-api.nasa.gov/search'*

Search endpoint URL. Required.

#### extra_hosts *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)* *= frozenset({'images-assets.nasa.gov'})*

Other hosts of the SAME API this source may call through `_get(url=...)` (a
lookup that lives on a sibling host, e.g. an asset store). Empty by default: a
request goes only to [`endpoint`](_autosummary/illustration.providers.nasa.html.md#illustration.providers.nasa.NasaVideoSource.endpoint)’s host, because the key rides on it. Set
it only for a source that sends no key (or whose key is valid on those hosts).

#### fixed_params *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'media_type': 'video'}*

Constant native params sent on every request (e.g. an API mode/format).

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='nasa_video', description="NASA's video library: space and aeronautics, public domain with conditions.", requires_key=False, homepage='https://images.nasa.gov', default_cacheable=True, license_note='US Government work (generally not copyrighted): acknowledge NASA, imply no endorsement, no NASA insignia, permission for identifiable people (commercial).', rate_limit='undocumented (anonymous); deep paging stops at 10,000 results', tags=('archival', 'space', 'public-domain', 'keyless', 'lazy-resolve'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 100*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'nasa_video'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': None, 'size': None}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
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
  [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)


# _autosummary/illustration.providers.openverse.html.md

# illustration.providers.openverse

Openverse source — 800M+ openly-licensed / public-domain images, **no key**.

Openverse (`https://api.openverse.org/v1/images/`) aggregates Creative-Commons
and public-domain media from Flickr, Wikimedia, museums, and more. The anonymous
tier needs no credentials, which makes it the package’s out-of-the-box default
(`illustration.search("...")` works with zero setup). Every result carries a
license code, a canonical license URL (except CC0/PDM, where it is `None`), and
a ready-to-render attribution sentence — so licensing is populated from day one.

Quirks handled here (from the live-API survey): `tags` are *objects*
(`{"name": ...}`), `url` is the real image while `thumbnail` is an
Openverse proxy, and the anonymous tier caps `page_size` at 20.

### Classes

| [`OpenverseSource`](_autosummary/illustration.providers.openverse.html.md#illustration.providers.openverse.OpenverseSource)(\*[, session])   | Pure-search adapter for the Openverse image API (anonymous tier).   |
|-----------------------------------------------------------------------------------|---------------------------------------------------------------------|

### *class* illustration.providers.openverse.OpenverseSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Openverse image API (anonymous tier).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.openverse.org/v1/images/'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='openverse', description='800M+ CC / public-domain images aggregated from 50+ sources.', requires_key=False, homepage='https://openverse.org', default_cacheable=True, license_note='Per-result CC/PD license; preserve attribution for BY-family.', rate_limit='anonymous: 20/min, 200/day', tags=('open', 'cc', 'public-domain', 'breadth'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 20*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'openverse'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': {'choices': {'illustration', 'photo'}, 'coerce': <function OpenverseSource.<lambda>>, 'name': 'category'}, 'license_type': 'license_type', 'orientation': {'coerce': <function OpenverseSource.<lambda>>, 'name': 'aspect_ratio'}, 'safe': {'coerce': <function OpenverseSource.<lambda>>, 'name': 'mature'}, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page_size'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.


# _autosummary/illustration.providers.pexels.html.md

# illustration.providers.pexels

Pexels source — high-quality stock photos, **API key required**.

Pexels (`https://api.pexels.com/v1/search`) is the package’s reference *keyed*
provider: it proves the registry is a true drop-in and exercises the credentials
/ `check_requirements` path. The key is sent as the **raw** value of the
`Authorization` header (no `Bearer` prefix — a prefix yields 401).

Quirks handled here (from the live-API survey): `photos[].url` is the Pexels
web *page*, not the image (the image is under `photos[].src.*`); there are no
tags and no per-result license (all content is the single Pexels License).

### Classes

| [`PexelsSource`](_autosummary/illustration.providers.pexels.html.md#illustration.providers.pexels.PexelsSource)(\*[, session])      | Pure-search adapter for the Pexels photo API.                  |
|-----------------------------------------------------------------------------------|----------------------------------------------------------------|
| [`PexelsVideoSource`](_autosummary/illustration.providers.pexels.html.md#illustration.providers.pexels.PexelsVideoSource)(\*[, session]) | Pure-search adapter for the Pexels video API (`pexels_video`). |

### *class* illustration.providers.pexels.PexelsSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Pexels photo API.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.pexels.com/v1/search'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pexels', description='Curated high-quality stock photos under the Pexels License.', requires_key=True, homepage='https://www.pexels.com', default_cacheable=True, license_note='Single Pexels License (commercial OK); credit photographer + backlink.', rate_limit='200/hour, 20,000/month', tags=('stock', 'photos', 'keyed'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 80*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pexels'*

Registry key, e.g. `"openverse"`. Required.

#### page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'page'*

Native name of the page-number parameter.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': 'color', 'content_type': None, 'license_type': None, 'orientation': {'choices': {'landscape', 'portrait', 'square'}, 'name': 'orientation'}, 'safe': None, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'per_page'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'query'*

Native name of the free-text query parameter.

### *class* illustration.providers.pexels.PexelsVideoSource(`*`, session=None)

Bases: [`PexelsSource`](_autosummary/illustration.providers.pexels.html.md#illustration.providers.pexels.PexelsSource)

Pure-search adapter for the Pexels video API (`pexels_video`).

The photo source’s auth (raw `Authorization` key, the same `PEXELS_API_KEY`),
paging and licence; its own endpoint and result. There is no duration filter on
this endpoint (only on the popular one), so `min_duration` / `max_duration`
are the façade’s post-filter. `has_audio` is not in the API and stays `None`.
The file links are signed player URLs: each rendition records no expiry, and a
link is never an identity (the video’s `id` is).

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://api.pexels.com/v1/videos/search'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pexels_video', description='Curated stock video under the Pexels License.', requires_key=True, homepage='https://www.pexels.com/videos/', default_cacheable=True, license_note='Single Pexels License (commercial OK); credit the videographer + backlink.', rate_limit='200/hour, 20,000/month', tags=('stock', 'video', 'keyed'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pexels_video'*

Registry key, e.g. `"openverse"`. Required.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': {'choices': {'landscape', 'portrait', 'square'}, 'name': 'orientation'}, 'safe': None, 'size': {'choices': {'large', 'medium', 'small'}, 'name': 'size'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.


# _autosummary/illustration.providers.pixabay.html.md

# illustration.providers.pixabay

Pixabay source — free commercial-use images, **API key required (query param)**.

Pixabay (`https://pixabay.com/api/`) is a second keyed provider whose license
explicitly permits **downloading, caching, and self-hosting** the files — the
download-to-your-own-server model a production pipeline wants (so `cacheable`
is `True`). Its key is sent as a **query parameter** (`key=`), not a header
— exercised here via the base `_auth_params` hook.

It is also the second provider for two canonical params: it supports `color`
(native `colors`, alongside Pexels) and `content_type` (native `image_type`
= photo/illustration/vector, alongside Openverse’s `category`), which is what
promotes both to first-class façade arguments under the ≥2-provider rule.

Quirks handled here: `tags` is a comma-separated string; the usable image URLs
are `largeImageURL` / `webformatURL` (`imageURL` needs full API access);
there is no per-result license (the single Pixabay Content License).

### Classes

| [`PixabaySource`](_autosummary/illustration.providers.pixabay.html.md#illustration.providers.pixabay.PixabaySource)(\*[, session])      | Pure-search adapter for the Pixabay image API.                   |
|------------------------------------------------------------------------------------|------------------------------------------------------------------|
| [`PixabayVideoSource`](_autosummary/illustration.providers.pixabay.html.md#illustration.providers.pixabay.PixabayVideoSource)(\*[, session]) | Pure-search adapter for the Pixabay video API (`pixabay_video`). |

### *class* illustration.providers.pixabay.PixabaySource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

Pure-search adapter for the Pixabay image API.

#### endpoint *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'https://pixabay.com/api/'*

Search endpoint URL. Required.

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pixabay', description='Free commercial-use images; license permits caching + self-hosting.', requires_key=True, homepage='https://pixabay.com', default_cacheable=True, license_note='Single Pixabay Content License; download-to-own-server (no hotlink).', rate_limit='100/60s (raisable); responses must be cached 24h', tags=('stock', 'free-commercial', 'keyed', 'cacheable'), media_type='image')*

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

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.

#### per_page_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'per_page'*

Native name of the results-per-page parameter.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'q'*

Native name of the free-text query parameter.

### *class* illustration.providers.pixabay.PixabayVideoSource(`*`, session=None)

Bases: [`PixabaySource`](_autosummary/illustration.providers.pixabay.html.md#illustration.providers.pixabay.PixabaySource)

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

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='pixabay_video', description='Free commercial-use stock video under the Pixabay Content License.', requires_key=True, homepage='https://pixabay.com/videos/', default_cacheable=True, license_note='Single Pixabay Content License (commercial OK, no attribution required); show the source.', rate_limit='100/60s (raisable); responses must be cached 24h', tags=('stock', 'video', 'free-commercial', 'keyed', 'cacheable'), media_type='video')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'pixabay_video'*

Registry key, e.g. `"openverse"`. Required.

#### param_map *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]* *= {'color': None, 'content_type': None, 'license_type': None, 'orientation': None, 'safe': {'coerce': <function PixabayVideoSource.<lambda>>, 'name': 'safesearch'}, 'size': {'choices': {'large', 'medium', 'small'}, 'coerce': <function PixabayVideoSource.<lambda>>, 'name': 'min_width'}}*

Canonical→native parameter spec (see [`illustration.translation`](_autosummary/illustration.translation.html.md#module-illustration.translation)).
Immutable empty default so subclasses never share one mutable dict.


# _autosummary/illustration.providers.wikimedia.html.md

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

| [`thumbnail_at_width`](_autosummary/illustration.providers.wikimedia.html.md#illustration.providers.wikimedia.thumbnail_at_width)(url, width, \*[, ...])   | Rewrite a Commons thumbnail URL to render at least `width` px wide.   |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|

### Classes

| [`WikimediaSource`](_autosummary/illustration.providers.wikimedia.html.md#illustration.providers.wikimedia.WikimediaSource)(\*[, session])      | Pure-search adapter for Wikimedia Commons (MediaWiki Action API).                                                                              |
|--------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| [`WikimediaVideoSource`](_autosummary/illustration.providers.wikimedia.html.md#illustration.providers.wikimedia.WikimediaVideoSource)(\*[, session]) | Wikimedia Commons **video** (`wikimedia_video`): the image source's search restricted to `filetype:video`, asking for `videoinfo` derivatives. |

### *class* illustration.providers.wikimedia.WikimediaSource(`*`, session=None)

Bases: [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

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

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='wikimedia', description='140M+ free media files with deep per-file metadata; no key.', requires_key=False, homepage='https://commons.wikimedia.org', default_cacheable=True, license_note='Per-file license varies (CC/PD; some share-alike) — gate for commercial use.', rate_limit='etiquette-bound (descriptive User-Agent required)', tags=('open', 'historical', 'editorial', 'breadth', 'no-key'), media_type='image')*

Static metadata (a per-instance one is synthesized in \_\_init_\_ if unset).

#### max_per_page *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 50*

Hard cap on results per page this provider allows.

#### name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'wikimedia'*

Registry key, e.g. `"openverse"`. Required.

#### query_param *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'gsrsearch'*

Native name of the free-text query parameter.

### *class* illustration.providers.wikimedia.WikimediaVideoSource(`*`, session=None)

Bases: [`WikimediaSource`](_autosummary/illustration.providers.wikimedia.html.md#illustration.providers.wikimedia.WikimediaSource)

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

#### info *: [SourceInfo](_autosummary/illustration.base.html.md#illustration.base.SourceInfo)* *= SourceInfo(name='wikimedia_video', description='Free video files from Wikimedia Commons (WebM/Ogg); no key.', requires_key=False, homepage='https://commons.wikimedia.org', default_cacheable=True, license_note='Per-file license varies (CC/PD; some share-alike) — gate for commercial use.', rate_limit='etiquette-bound (descriptive User-Agent required)', tags=('open', 'historical', 'editorial', 'archival', 'no-key'), media_type='video')*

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


# _autosummary/illustration.registry.html.md

# illustration.registry

The open-closed source registry and the `sources` view.

Providers register their [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource) instance by
name into a module-level mapping; the façade dispatches through it. Adding a
provider never touches the façade. The [`sources`](_autosummary/illustration.registry.html.md#illustration.registry.sources) view offers both
dict-style (`sources["pexels"]`) and attribute-style (`sources.pexels`)
access — the `denote` idiom — and is a *live view* over the SSOT registry, so
“what providers exist” can never drift from what is queryable.

```pycon
>>> from illustration.registry import list_sources
>>> "openverse" in list_sources()
True
```

### Module Attributes

| [`sources`](_autosummary/illustration.registry.html.md#illustration.registry.sources)   | `illustration.sources["openverse"]` or `.openverse`.   |
|------------------------------------------------------------|--------------------------------------------------------|

### Functions

| [`register_source`](_autosummary/illustration.registry.html.md#illustration.registry.register_source)(source, \*[, name])   | Register a source instance under `name` (default `source.name`).   |
|----------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| [`unregister_source`](_autosummary/illustration.registry.html.md#illustration.registry.unregister_source)(name)               | Remove a source from the registry (no error if absent).            |
| [`get_source`](_autosummary/illustration.registry.html.md#illustration.registry.get_source)(name)                      | Return the registered source named `name` (raises if unknown).     |
| [`list_sources`](_autosummary/illustration.registry.html.md#illustration.registry.list_sources)()                        | Sorted names of all registered sources.                            |
| [`default_sources`](_autosummary/illustration.registry.html.md#illustration.registry.default_sources)([media])              | The default source set for `media` (`"image"` or `"video"`).       |

### Classes

| [`SourcesView`](_autosummary/illustration.registry.html.md#illustration.registry.SourcesView)()   | A live `Mapping` over the registry with dict- *and* attribute-access.   |
|------------------------------------------------------------------|-------------------------------------------------------------------------|

### *class* illustration.registry.SourcesView

Bases: [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)

A live `Mapping` over the registry with dict- *and* attribute-access.

Attribute access (`sources.openverse`) is a convenience; dict access
(`sources["openverse"]`) is the canonical form and the only one that works
for a source whose name collides with a `Mapping` method (`get`,
`keys`, `values`, …).

### illustration.registry.default_sources(media='image')

The default source set for `media` (`"image"` or `"video"`).

Config `DFLT_SOURCES` (images) or `DFLT_VIDEO_SOURCES` (video), filtered to
registered, falling back to every registered source of that media if none of the
configured defaults are present, so the façade always has something to query
(`[]` when there is none).

```pycon
>>> default_sources("video")
['wikimedia_video']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.registry.get_source(name)

Return the registered source named `name` (raises if unknown).

* **Return type:**
  [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

### illustration.registry.list_sources()

Sorted names of all registered sources.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.registry.register_source(source, `*`, name=None)

Register a source instance under `name` (default `source.name`).

Returns the source, so it can be used as `SRC = register_source(MySource())`.

* **Return type:**
  [`RetrievalSource`](_autosummary/illustration.base.html.md#illustration.base.RetrievalSource)

### illustration.registry.sources *= SourcesView(['europeana_video', 'internet_archive_video', 'loc_video', 'nasa_video', 'openverse', 'pexels', 'pexels_video', 'pixabay', 'pixabay_video', 'wikimedia', 'wikimedia_video'])*

`illustration.sources["openverse"]` or `.openverse`.

* **Type:**
  Singleton view

### illustration.registry.unregister_source(name)

Remove a source from the registry (no error if absent).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/illustration.reranking.html.md

# illustration.reranking

Local cross-modal rerank — the precision stage (research report R1 §3).

Provider lexical/tag search is a cheap, high-recall *recall* stage; this module
is the expensive, high-precision *rerank* stage that re-scores the candidates by
true cross-modal (text↔image) similarity using a local CLIP-family model. The
default is **SigLIP 2** (Apache-2.0, commercially safe; R1’s recommended open
encoder).

The design is a clean seam: [`rerank()`](_autosummary/illustration.reranking.html.md#illustration.reranking.rerank) is a torch-free orchestrator over an
injectable [`Scorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.Scorer) (`(query, results) -> per-result scores`). The
default scorer ([`make_siglip_scorer()`](_autosummary/illustration.reranking.html.md#illustration.reranking.make_siglip_scorer)) loads SigLIP via `transformers` +
`torch` + `pillow` — all behind the optional `illustration[rerank]` extra
and imported lazily, so `import illustration` (and this module) stay light and
the scorer can later be swapped for an `ef`-hosted embedder with no call-site
change.

Typical recall→rerank→top-k use:

```default
hits = illustration.search("a stormy harbour at dusk", n=50)   # recall
top = illustration.rerank("a stormy harbour at dusk", hits)[:10]  # precision
```

or the convenience `illustration.search("...", n=50, rerank=True)[:10]`.

```pycon
>>> # orchestration is testable with a stub scorer (no model needed)
>>> from illustration.schema import ImageResult
>>> rs = [ImageResult(provider="p", id=str(i), url=f"u{i}") for i in range(3)]
>>> ranked = rerank("q", rs, scorer=lambda q, results: [0.1, 0.9, 0.5])
>>> [r.id for r in ranked], [round(r.score, 1) for r in ranked]
(['1', '2', '0'], [0.9, 0.5, 0.1])
```

### Module Attributes

| [`Scorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.Scorer)            | A scorer maps (query, results) -> one relevance score per result (parallel).   |
|--------------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`DFLT_RERANK_MODEL`](_autosummary/illustration.reranking.html.md#illustration.reranking.DFLT_RERANK_MODEL) | SigLIP 2 base (Apache-2.0).                                                    |

### Functions

| [`rerank`](_autosummary/illustration.reranking.html.md#illustration.reranking.rerank)(query, results, \*[, scorer, descending])   | Re-score `results` against `query` and return them sorted by score.                                            |
|-----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| [`make_siglip_scorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.make_siglip_scorer)(\*[, model, cache, ...])        | Build a SigLIP [`SiglipScorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.SiglipScorer) (raises if the extra is missing). |
| [`default_scorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.default_scorer)([model])                            | The default (cached) SigLIP scorer for `model` — built once per model.                                         |
| [`embed_images`](_autosummary/illustration.reranking.html.md#illustration.reranking.embed_images)(results, \*[, model])                 | L2-normalized SigLIP image embeddings for `results` (`None` per unfetchable).                                  |
| [`check_rerank_requirements`](_autosummary/illustration.reranking.html.md#illustration.reranking.check_rerank_requirements)()                        | Raise `RerankDependencyError` if the rerank extra isn't installed.                                             |

### Classes

| [`SiglipScorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.SiglipScorer)(\*[, model, cache, device, ...])   | Scores (query, image) pairs by SigLIP cross-modal cosine similarity.   |
|--------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|

### illustration.reranking.DFLT_RERANK_MODEL *= 'google/siglip2-base-patch16-224'*

SigLIP 2 base (Apache-2.0). Smaller/faster than So400m; set a
larger model (e.g. `google/siglip2-so400m-patch16-384`) for higher quality.

* **Type:**
  Default encoder

### illustration.reranking.Scorer

A scorer maps (query, results) -> one relevance score per result (parallel).

alias of `Callable`[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]], [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### *class* illustration.reranking.SiglipScorer(`*`, model='google/siglip2-base-patch16-224', cache=None, device=None, image_field='thumbnail_url')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Scores (query, image) pairs by SigLIP cross-modal cosine similarity.

The model is loaded lazily on first call; image embeddings are content-
addressed (keyed by model + image URL) in an injectable `dol` store, so a
re-rank of overlapping candidates is cheap. A candidate whose image can’t be
fetched/embedded scores `-1.0` (sorted to the bottom) rather than failing.

#### embed_pil_images(images, `*`, batch=64)

L2-normalized SigLIP embeddings of in-memory images (PIL), in order.

For images that have no URL to cache by, such as frames cut from a
video ([`illustration.frames`](_autosummary/illustration.frames.html.md#module-illustration.frames)), which keeps its own store. Batched,
so a channel’s worth of frames is a few forward passes per thousand.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

#### embed_text(text)

The L2-normalized SigLIP embedding of `text` (a query).

#### image_embeddings(results)

L2-normalized image embeddings (cached) for `results`; `None` per failure.

The image half of `__call__()`, exposed so Layer-2 sequence selection
can reuse the cached embeddings for cross-shot coherence/redundancy
without re-fetching or re-embedding.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### illustration.reranking.check_rerank_requirements()

Raise `RerankDependencyError` if the rerank extra isn’t installed.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.reranking.default_scorer(model='google/siglip2-base-patch16-224')

The default (cached) SigLIP scorer for `model` — built once per model.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]], [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### illustration.reranking.embed_images(results, `*`, model='google/siglip2-base-patch16-224')

L2-normalized SigLIP image embeddings for `results` (`None` per unfetchable).

Reuses the same content-addressed embedding cache the reranker populates, so
embedding candidates a second time (e.g. for Layer-2 sequence coherence) is
cheap. Needs the `[rerank]` extra; raises `RerankDependencyError` if
it’s missing. The returned list is aligned 1:1 with `results`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### illustration.reranking.make_siglip_scorer(`*`, model='google/siglip2-base-patch16-224', cache=None, device=None, image_field='thumbnail_url')

Build a SigLIP [`SiglipScorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.SiglipScorer) (raises if the extra is missing).

* **Return type:**
  [`SiglipScorer`](_autosummary/illustration.reranking.html.md#illustration.reranking.SiglipScorer)

### illustration.reranking.rerank(query, results, `*`, scorer=None, descending=True)

Re-score `results` against `query` and return them sorted by score.

Each returned `ImageResult` is a copy with `.score` populated.
`scorer` defaults to the SigLIP scorer (needs the `[rerank]` extra);
inject any `(query, results) -> scores` callable to use a different model
or a test double. An empty `results` returns `[]` without loading a model.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)]


# _autosummary/illustration.schema.html.md

# illustration.schema

The normalized result schema — the single source of truth (Pydantic v2).

[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) is the stable contract that every provider normalizes into
and that the (future) agentic curation layer consumes. License, attribution,
`source_page_url` and `cacheable` are first-class and populated from day one,
because licensing/cacheability is a primary concern for commercial-adjacent
video (see `misc/docs/design/illustration_design.md` §3).

```pycon
>>> r = ImageResult(provider="openverse", id="abc", url="https://x/img.jpg",
...                  license="by-sa", cacheable=True)
>>> r.provider, r.cacheable, r.tags
('openverse', True, [])
>>> r.model_dump()["license"]
'by-sa'
```

The `raw` field carries the untranslated provider payload (the escape-hatch
“nothing is lost” convention), so a downstream consumer can always reach a
provider-specific field the normalized schema doesn’t name.

### Module Attributes

| [`RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS)            | the fields that answer "may we ship this, and whom must we credit?".                                                                                                   |
|---------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`VIDEO_RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.VIDEO_RIGHTS_FIELDS)      | The extra rights flags a **video** hit carries (stock footage is licensed with restrictions a photo rarely has).                                                       |
| [`LICENSE_CONDITION_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.LICENSE_CONDITION_FIELDS) | The part of [`RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS) that says what the licence asks beyond its name (`misc/docs/design/license_conditions.md`). |
| [`MEDIA_RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.MEDIA_RIGHTS_FIELDS)      | Everything that answers "may we ship this?" for *any* media type — what persistence stores.                                                                            |
| [`MEDIA_TYPES`](_autosummary/illustration.schema.html.md#illustration.schema.MEDIA_TYPES)              | The values of the `media_type` tag, in union order.                                                                                                                    |
| [`AnyMediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.AnyMediaResult)           | Either kind of hit.                                                                                                                                                    |

### Functions

| [`parse_media_result`](_autosummary/illustration.schema.html.md#illustration.schema.parse_media_result)(obj)                 | Validate a dict (or pass through a model) into the right result type.                                          |
|------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| [`require_image`](_autosummary/illustration.schema.html.md#illustration.schema.require_image)(obj, \*[, where, strict]) | Return `obj` if it is an [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), else raise `TypeError`. |
| [`license_allowlist`](_autosummary/illustration.schema.html.md#illustration.schema.license_allowlist)(results, \*[, allow]) | Keep only results whose license is on the allowlist (R3's license gate).                                       |
| [`without_conditions`](_autosummary/illustration.schema.html.md#illustration.schema.without_conditions)(results, refuse)     | Drop the results whose licence sets a condition you cannot meet.                                               |
| [`check_attributions`](_autosummary/illustration.schema.html.md#illustration.schema.check_attributions)(results)             | Return the results whose `attribution` does not visibly name a licence.                                        |
| [`to_search_hit`](_autosummary/illustration.schema.html.md#illustration.schema.to_search_hit)(result)                   | Map an [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) to an `ir.SearchHit` for Layer-2 fusion.   |

### Classes

| [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)(\*, provider, id, url[, ...])         | What every normalized hit from any provider carries, whatever the media.   |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------|
| [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)(\*, provider, id, url[, ...])         | One normalized image hit from any provider.                                |
| [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult)(\*, provider, id, url[, ...])         | One normalized video hit from any provider.                                |
| [`Rendition`](_autosummary/illustration.schema.html.md#illustration.schema.Rendition)(\*, url[, mime_type, video_codec, ...]) | One playable encoding of a video, as a provider offers it.                 |
| [`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan)(\*, start, end)                          | A span of a media file, in seconds.                                        |

### illustration.schema.AnyMediaResult

Either kind of hit. Discriminated by `media_type`; a payload without the
tag is an image, so every stored selection and cached result still loads.

alias of `Annotated`[`Annotated`[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), `Tag`(tag=image)] | `Annotated`[[`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult), `Tag`(tag=video)], `Discriminator`(discriminator=`_media_type_of`, custom_error_type=[`None`](https://docs.python.org/3/builtins/constants.html#None), custom_error_message=[`None`](https://docs.python.org/3/builtins/constants.html#None), custom_error_context=[`None`](https://docs.python.org/3/builtins/constants.html#None))]

### *class* illustration.schema.ImageResult(\*, provider, id, url, thumbnail_url=None, width=None, height=None, title=None, description=None, tags=<factory>, license=None, license_url=None, license_conditions=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=False, avg_color=None, query=None, score=None, raw=<factory>)

Bases: [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

One normalized image hit from any provider.

The first eight fields plus `cacheable` are the cross-provider minimum the
design guarantees; the rest are populated when a provider supplies them.

#### *property* media_type *: [Literal](https://docs.python.org/3/library/typing.html#typing.Literal)['image']*

Always `"image"`; deliberately not a serialized field (see [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.schema.LICENSE_CONDITION_FIELDS *= ('license_conditions',)*

The part of [`RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS) that says what the licence asks beyond its name
(`misc/docs/design/license_conditions.md`).

### illustration.schema.MEDIA_RIGHTS_FIELDS *= ('license', 'license_url', 'attribution', 'source_page_url', 'author', 'author_url', 'cacheable', 'license_conditions', 'editorial_only', 'has_model_release', 'has_property_release', 'audio_policy')*

Everything that answers “may we ship this?” for *any* media type — what
persistence stores. For an image the last four are simply never recorded.

### illustration.schema.MEDIA_TYPES *= ('image', 'video')*

The values of the `media_type` tag, in union order.

### *class* illustration.schema.MediaResult(\*, provider, id, url, thumbnail_url=None, width=None, height=None, title=None, description=None, tags=<factory>, license=None, license_url=None, license_conditions=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=False, avg_color=None, query=None, score=None, raw=<factory>)

Bases: `BaseModel`

What every normalized hit from any provider carries, whatever the media.

A base, not a result: instantiate [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) or
[`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult). Neither subclasses the other, on purpose — code typed
on images (the `burns` render hook, `sequence`’s pHash dedupe) must not
silently accept a video; see [`require_image()`](_autosummary/illustration.schema.html.md#illustration.schema.require_image).

`media_type` tells them apart: `"image"` or `"video"`. It is a real
serialized field on [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult) only. [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) reports
`"image"` through a read-only property and does not serialize it, so the
image contract (dumps, JSON Schema, stored selections, parity fixtures) is
byte-for-byte what it was; a payload with no tag *is* an image
([`parse_media_result()`](_autosummary/illustration.schema.html.md#illustration.schema.parse_media_result)).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

#### model_copy(`*`, update=None, deep=False)

A copy with `update` applied; a new `license` brings its own conditions.

What the provider added to the old licence’s stays, “not known” included. This is
the way to change a result’s licence: setting the attribute leaves the old
licence’s conditions on it.

#### to_search_hit()

Adapt to an `ir.SearchHit` for Layer-2 cross-provider fusion.

Imported lazily so `import illustration` never requires `ir`.

### illustration.schema.RIGHTS_FIELDS *= ('license', 'license_url', 'attribution', 'source_page_url', 'author', 'author_url', 'cacheable', 'license_conditions')*

the fields that answer “may we ship this, and whom
must we credit?”. This tuple is the SSOT for that question — anything that
persists, forwards or re-materialises an [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) copies exactly
these, by these names, so no rename table is ever needed downstream. It is
the one field set that cannot be reconstructed later: a dead URL, a
re-keyed provider or a re-tagged aggregator all leave a stored selection
unable to answer it.

* **Type:**
  The **rights record**

### *class* illustration.schema.Rendition(`*`, url, mime_type=None, video_codec=None, width=None, height=None, fps=None, size_bytes=None, quality_label=None, expires_at=None)

Bases: `BaseModel`

One playable encoding of a video, as a provider offers it.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.schema.TimeSpan(`*`, start, end)

Bases: `BaseModel`

A span of a media file, in seconds.

Maps onto an OTIO `TimeRange`, a schema.org `Clip` and a media-fragment
`#t=start,end`.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.schema.VIDEO_RIGHTS_FIELDS *= ('editorial_only', 'has_model_release', 'has_property_release', 'audio_policy')*

The extra rights flags a **video** hit carries (stock footage is licensed
with restrictions a photo rarely has). They answer the same question as
[`RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS) and are persisted under the same names, but they live
beside it rather than inside it: [`RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.RIGHTS_FIELDS) is what an *image*
has, and it is projected wholesale onto `walkthru.AssetRights` and read off
every [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult). All four are optional; `None` means \*not
recorded\*, which is not the same claim as `False`.

### *class* illustration.schema.VideoResult(\*, provider, id, url, thumbnail_url=None, width=None, height=None, title=None, description=None, tags=<factory>, license=None, license_url=None, license_conditions=None, attribution=None, source_page_url=None, author=None, author_url=None, cacheable=False, avg_color=None, query=None, score=None, raw=<factory>, media_type='video', duration_s=None, fps=None, has_audio=None, renditions=<factory>, poster_url=None, preview_frames=<factory>, moment=None, editorial_only=None, has_model_release=None, has_property_release=None, audio_policy=None)

Bases: [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)

One normalized video hit from any provider.

Carries the [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult) fields plus what is specific to footage.
`url` stays the best *progressive* rendition at search time, so a reader
of `.url` keeps working; `renditions` lists every encoding on offer.

The four [`VIDEO_RIGHTS_FIELDS`](_autosummary/illustration.schema.html.md#illustration.schema.VIDEO_RIGHTS_FIELDS) are optional; `None` means \*not
recorded\*.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.schema.check_attributions(results)

Return the results whose `attribution` does not visibly name a licence.

`license_allowlist` gates on the *machine-readable* `license` field;
this is the companion audit for the *human-readable* `attribution`
string a credit roll actually renders. CC BY / CC BY-SA require the
licence to be identified in the credit — a licensed result with a
populated, correct `license` can still carry an `attribution` that is
just an author’s name (illustration#22, seen on ~4% of one Wikimedia
session’s hits), which silently breaches that condition if a consumer
renders `attribution` verbatim, as the package’s own guide tells them
to. This never rewrites or drops a result — it is read-only, for a
pipeline to review, log, or compose a fallback credit from `author` /
`license` / `license_url` for exactly the results it returns.

What counts as “naming the licence” depends on the licence. For the
CC BY family (`by`, `by-sa`, `by-nc`, …) the attribution must name
*that* licence (see [`illustration.licensing.licenses_named()`](_autosummary/illustration.licensing.html.md#illustration.licensing.licenses_named)), or
contain the result’s `license_url`: “© Jane Doe”, “Public domain”, or a
different CC code (e.g. “CC BY” for a `by-nc` image, which drops the NC
restriction) are all flagged. For any other licence, the looser
[`illustration.licensing.mentions_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.mentions_license) signal is used.

A result with no `license` at all is not flagged: there is nothing to
name, and it should already have been dropped by `license_allowlist` if
that matters to the caller.

```pycon
>>> a = ImageResult(provider="p", id="1", url="u", license="by-sa", attribution="Jane Doe")
>>> b = ImageResult(provider="p", id="2", url="u", license="by-sa",
...                  attribution="Jane Doe / CC BY-SA 4.0, via Wikimedia Commons")
>>> c = ImageResult(provider="p", id="3", url="u", license=None, attribution=None)
>>> [r.id for r in check_attributions([a, b, c])]
['1']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]

### illustration.schema.license_allowlist(results, `*`, allow=None)

Keep only results whose license is on the allowlist (R3’s license gate).

The mandatory per-file license-verification gate for commercial-adjacent
use: aggregators disclaim license accuracy, so callers should gate on a
known-good set. Both sides are run through
[`illustration.licensing.normalize_license()`](_autosummary/illustration.licensing.html.md#illustration.licensing.normalize_license) first, so a provider’s own
spelling (`cc-by-sa-4.0` from Commons, `Pixabay License`) matches the
canonical code without the allowlist having to enumerate every dialect —
and without ever dropping an `nc`/`nd` restriction. Results with no
`license` are dropped (unknown == not allowed).

```pycon
>>> a = ImageResult(provider="p", id="1", url="u", license="cc0")
>>> b = ImageResult(provider="p", id="2", url="u", license="by-nc")
>>> c = ImageResult(provider="p", id="3", url="u", license=None)
>>> [r.id for r in license_allowlist([a, b, c])]
['1']
>>> [r.id for r in license_allowlist([a, b, c], allow={"by-nc"})]
['2']
```

Provider dialects pass the same gate:

```pycon
>>> w = ImageResult(provider="wikimedia", id="4", url="u", license="cc-by-sa-4.0")
>>> p = ImageResult(provider="pixabay", id="5", url="u", license="Pixabay License")
>>> nd = ImageResult(provider="wikimedia", id="6", url="u", license="cc-by-nd-4.0")
>>> [r.id for r in license_allowlist([w, p, nd])]
['4', '5']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]

### illustration.schema.parse_media_result(obj)

Validate a dict (or pass through a model) into the right result type.

```pycon
>>> parse_media_result({"provider": "p", "id": "1", "url": "u"}).media_type
'image'
>>> parse_media_result({"provider": "p", "id": "1", "url": "u", "media_type": "video"}).media_type
'video'
```

* **Return type:**
  [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) | [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult)

### illustration.schema.require_image(obj, `*`, where='this function', strict=True)

Return `obj` if it is an [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult), else raise `TypeError`.

`strict=False` refuses only other [`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult) kinds (a video) and
lets a duck-typed stand-in through, for call sites that always took those.

The guard for image-only code paths. A [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult) is not an
[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) by design, but duck-typed code that reads `.url` would
take one without complaint and fetch a movie as a picture; this makes that
loud.

```pycon
>>> require_image(VideoResult(provider="p", id="1", url="u"), where="render")
Traceback (most recent call last):
...
TypeError: render expects an ImageResult, got VideoResult
```

* **Return type:**
  [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)

### illustration.schema.to_search_hit(result)

Map an [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) to an `ir.SearchHit` for Layer-2 fusion.

The bridge into the `ir` retrieval substrate so the agentic layer can
`ir.fuse_hits` across providers. `ir` is imported here, not at module
top, to keep the base façade dependency-light. Identity follows ir’s
`(source, artifact_id)` keying: `source` is the provider and
`artifact_id` is the provider-native id. The image URL is placed under the
`path` metadata key so `SearchHit.pointer` (which scans
`ir.base.POINTER_KEYS`) resolves to it; the full normalized result rides
along in `metadata` too.

`score` is `0.0` for any hit not yet reranked (Layer 1 leaves
`ImageResult.score` as `None`) — rely on *rank*, not magnitude, until a
Layer-2 reranker populates it; `ir.fuse_hits` (RRF) is rank-based, so this
is correct for fusion.

### illustration.schema.without_conditions(results, refuse)

Drop the results whose licence sets a condition you cannot meet.

The second half of the licence gate: [`license_allowlist()`](_autosummary/illustration.schema.html.md#illustration.schema.license_allowlist) asks which licences are
acceptable, this asks what you plan to do. Selling prints? Refuse
`"no-standalone-resale"`. `refuse` takes [`LICENSE_CONDITIONS`](_autosummary/illustration.licensing.html.md#illustration.licensing.LICENSE_CONDITIONS)
codes. A result whose conditions are not known is dropped too (unknown == not allowed),
and a code that does not exist is an error: it would refuse nothing, silently.

```pycon
>>> hits = [ImageResult(provider="p", id=i, url="u", license=i)
...         for i in ("cc0", "by", "pixabay-license", "rs-inc")]
>>> [r.id for r in without_conditions(hits, ["no-standalone-resale"])]
['cc0', 'by']
>>> [r.id for r in without_conditions(hits, [])]
['cc0', 'by', 'pixabay-license', 'rs-inc']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`MediaResult`](_autosummary/illustration.schema.html.md#illustration.schema.MediaResult)]


# _autosummary/illustration.schema_export.html.md

# illustration.schema_export

Export the Python SSOT as committed JSON for the TypeScript twin (`ts/`).

`illustration` ships twice: as this Python package and as the npm package
`illustration-search` (`ts/`), which runs the same `search()` in a browser.
The two must agree on the result schema, the rights record, the licence
vocabulary, every provider’s request vocabulary, and what each provider’s
payload normalises into. None of that is re-authored on the TypeScript side:
this module writes it out as JSON, the TS build generates its types from the
schema and reads the registries as data, and its parity tests replay the
fixtures below and assert the same output byte for byte.

What lands in `<out_dir>`:

- `image-result.schema.json` — [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) as
  JSON Schema (the codegen input for the Zod type).
- `media-result.schema.json` — the discriminated union of
  [`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) and
  [`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult) (`oneOf` plus a `media_type`
  > discriminator mapping). `image-result.schema.json` stays the image contract
  > on its own, and is what the TS twin generates from.
- `sources.json` — one record per registered source: endpoint, parameter
  names, paging caps, fixed params, auth style, canonical→native parameter
  names, and its [`SourceInfo`](_autosummary/illustration.base.html.md#illustration.base.SourceInfo).
- `constants.json` — `RIGHTS_FIELDS`, the licence alias and condition tables, the default
  allowlist, façade defaults, credential lookups, and licence-normalisation
  cases (input → canonical code) the TS port must reproduce.
- `fixtures/<source>.expected.json` — derived from the hand-authored
  `fixtures/<source>.payload.json` (shared with `conftest.py`): the
  normalised results, canonical→native translations for a fixed set of filter
  combinations, query/paging params, and the per-page clamp.

`tests/test_schema_export.py` pins the committed directory to a fresh export,
so a schema or provider change that forgets to run `illustration export-schema`
fails CI here, before the TS side can drift.

```pycon
>>> from illustration.schema_export import CANONICAL_REQUEST_CASES
>>> all(isinstance(case, dict) for case in CANONICAL_REQUEST_CASES)
True
```

### Module Attributes

| [`FIXTURE_QUERY`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.FIXTURE_QUERY)           | The query every fixture is normalised under (it lands in `ImageResult.query`).                                                                                                                                                                                                                                 |
|--------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`CANONICAL_REQUEST_CASES`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.CANONICAL_REQUEST_CASES) | Filter combinations every source translates in its fixture.                                                                                                                                                                                                                                                    |
| [`QUERY_CASES`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.QUERY_CASES)             | `(query, page, per_page)` triples every source builds query params for.                                                                                                                                                                                                                                        |
| [`COMMONS_QUERY_CASES`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.COMMONS_QUERY_CASES)     | what a lookup by exact titles sends.                                                                                                                                                                                                                                                                           |
| [`LICENSE_CASES`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.LICENSE_CASES)           | Licence spellings the TS `normalizeLicense` must fold identically.                                                                                                                                                                                                                                             |
| [`LICENSE_URL_CASES`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.LICENSE_URL_CASES)       | Licence and rights-statement URIs the TS `licenseFromUrl`, `normalizeLicense` and `displayLicense` must read identically: every spelling a deed or a record uses, each rights statement, and the look-alikes and hidden restrictions that must never fold onto an open code.                                   |
| [`ATTRIBUTION_CASES`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.ATTRIBUTION_CASES)       | `(raw credit, author, licence short name, licence, licence url)` for the Commons credit composer and the licence-naming rules the TS twin must read identically: the uploader's wording kept or extended, a bare author, "via Wikimedia Commons", non-ASCII neighbours of a CC code, case-folding, the long s. |

### Functions

| [`export_schema`](_autosummary/illustration.schema_export.html.md#illustration.schema_export.export_schema)([out_dir, sources])   | Write the JSON contract under `out_dir`; return the paths written.   |
|--------------------------------------------------------------------------------------|----------------------------------------------------------------------|

### illustration.schema_export.ATTRIBUTION_CASES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None), [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None), [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None), [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None), [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)], ...]* *= ((None, None, None, None, None), ('', 'Alice', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None), ('Alice / CC BY-SA 4.0, via Wikimedia Commons', 'Alice', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None), ('Use freely, credit ACME', 'Bob', 'CC BY 4.0', 'cc-by-4.0', None), ('Use freely, credit ACME', None, None, None, None), ('Carol, via Wikimedia Commons', 'Carol', 'Public domain', 'pd', None), ('Via Wikimedia Commons', None, 'CC0', 'cc0', None), ('Weiß', 'WEISS', 'CC BY 4.0', 'cc-by-4.0', None), ('© Jane Doe', 'Jane Doe', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None), ('Jane / CC BY-NC 4.0', 'Jane', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None), ('Jane, see https://creativecommons.org/licenses/by/4.0', 'Jane', 'CC BY 4.0', 'cc-by-4.0', 'https://creativecommons.org/licenses/by/4.0'), ('Jane / Creative Commons Attribution-ShareAlike 4.0', 'Jane', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None), ('éCC BY-SA', 'Jane', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None), ('CC BY-SAé', 'Jane', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None), ('Rembrandt / Public domain; CC0 1.0', 'Rembrandt', 'CC0 1.0', 'cc0', None), ('Jane / copyright holder', 'Jane', 'GFDL 1.3', 'gfdl', None), ('Jane', 'Jane', 'GFDL 1.3', 'gfdl', None), ('Jane Doe  /  cc by-nc-nd 3.0 ', 'Jane Doe', 'CC BY-NC-ND 3.0', 'cc-by-nc-nd-3.0', None), ('Jane, via Wikimedia', 'Jane', 'CC BY 4.0', 'cc-by-4.0', None), ('Jane —via wikimedia commons.', 'Jane', 'CC BY 4.0', 'cc-by-4.0', None), ('ſhare-alike CC BY-SA', 'Jane', 'CC BY-SA 4.0', 'cc-by-sa-4.0', None))*

`(raw credit, author, licence short name, licence, licence url)` for the Commons
credit composer and the licence-naming rules the TS twin must read identically:
the uploader’s wording kept or extended, a bare author, “via Wikimedia Commons”,
non-ASCII neighbours of a CC code, case-folding, the long s.

### illustration.schema_export.CANONICAL_REQUEST_CASES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)], ...]* *= ({}, {'color': 'blue', 'content_type': 'photo', 'license_type': 'commercial', 'orientation': 'landscape', 'safe': True, 'size': 'large'}, {'content_type': 'illustration', 'orientation': 'portrait', 'size': 'medium'}, {'content_type': 'vector', 'orientation': 'square', 'size': 'small'}, {'safe': False}, {'content_type': 'hologram', 'orientation': 'diagonal', 'size': 'huge'}, {'color': '#ff0000', 'license_type': 'all-cc'})*

Filter combinations every source translates in its fixture. Chosen to hit
every canonical parameter, every `choices` guard (a valid and an invalid
value), a boolean coercion in both states, and the empty case.

### illustration.schema_export.COMMONS_QUERY_CASES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [int](https://docs.python.org/3/builtins/functions.html#int), [int](https://docs.python.org/3/builtins/functions.html#int)], ...]* *= (('file:stormy_harbour.jpg| Dusk  Pier.jpg |File:Stormy Harbour.jpg|', 1, 1), ('File:a.jpg|Image:b.jpg|file :c.jpg|File:A.jpg', 1, 5), ('File:ა. პ.jpg|File:ßa.jpg|File:SSa.jpg', 1, 5), ('File:Café.jpg|File:Café.jpg|File:a\\xa0b.jpg|File:a\\x85b.jpg', 1, 5), ('File:|||', 1, 5), ('File:Pier 0.jpg|File:Pier 1.jpg|File:Pier 2.jpg|File:Pier 3.jpg|File:Pier 4.jpg|File:Pier 5.jpg|File:Pier 6.jpg|File:Pier 7.jpg|File:Pier 8.jpg|File:Pier 9.jpg|File:Pier 10.jpg|File:Pier 11.jpg|File:Pier 12.jpg|File:Pier 13.jpg|File:Pier 14.jpg|File:Pier 15.jpg|File:Pier 16.jpg|File:Pier 17.jpg|File:Pier 18.jpg|File:Pier 19.jpg|File:Pier 20.jpg|File:Pier 21.jpg|File:Pier 22.jpg|File:Pier 23.jpg|File:Pier 24.jpg|File:Pier 25.jpg|File:Pier 26.jpg|File:Pier 27.jpg|File:Pier 28.jpg|File:Pier 29.jpg|File:Pier 30.jpg|File:Pier 31.jpg|File:Pier 32.jpg|File:Pier 33.jpg|File:Pier 34.jpg|File:Pier 35.jpg|File:Pier 36.jpg|File:Pier 37.jpg|File:Pier 38.jpg|File:Pier 39.jpg|File:Pier 40.jpg|File:Pier 41.jpg|File:Pier 42.jpg|File:Pier 43.jpg|File:Pier 44.jpg|File:Pier 45.jpg|File:Pier 46.jpg|File:Pier 47.jpg|File:Pier 48.jpg|File:Pier 49.jpg|File:Pier 50.jpg|File:Pier 51.jpg|File:Pier 52.jpg|File:Pier 53.jpg|File:Pier 54.jpg|File:Pier 55.jpg|File:Pier 56.jpg|File:Pier 57.jpg|File:Pier 58.jpg|File:Pier 59.jpg', 1, 2), ('File:Pier 0.jpg|File:Pier 1.jpg|File:Pier 2.jpg|File:Pier 3.jpg|File:Pier 4.jpg|File:Pier 5.jpg|File:Pier 6.jpg|File:Pier 7.jpg|File:Pier 8.jpg|File:Pier 9.jpg|File:Pier 10.jpg|File:Pier 11.jpg|File:Pier 12.jpg|File:Pier 13.jpg|File:Pier 14.jpg|File:Pier 15.jpg|File:Pier 16.jpg|File:Pier 17.jpg|File:Pier 18.jpg|File:Pier 19.jpg|File:Pier 20.jpg|File:Pier 21.jpg|File:Pier 22.jpg|File:Pier 23.jpg|File:Pier 24.jpg|File:Pier 25.jpg|File:Pier 26.jpg|File:Pier 27.jpg|File:Pier 28.jpg|File:Pier 29.jpg|File:Pier 30.jpg|File:Pier 31.jpg|File:Pier 32.jpg|File:Pier 33.jpg|File:Pier 34.jpg|File:Pier 35.jpg|File:Pier 36.jpg|File:Pier 37.jpg|File:Pier 38.jpg|File:Pier 39.jpg|File:Pier 40.jpg|File:Pier 41.jpg|File:Pier 42.jpg|File:Pier 43.jpg|File:Pier 44.jpg|File:Pier 45.jpg|File:Pier 46.jpg|File:Pier 47.jpg|File:Pier 48.jpg|File:Pier 49.jpg|File:Pier 50.jpg|File:Pier 51.jpg|File:Pier 52.jpg|File:Pier 53.jpg|File:Pier 54.jpg|File:Pier 55.jpg|File:Pier 56.jpg|File:Pier 57.jpg|File:Pier 58.jpg|File:Pier 59.jpg', 2, 2))*

what a lookup by exact titles sends.

* **Type:**
  The same for the Commons sources only

### illustration.schema_export.FIXTURE_QUERY *= 'stormy harbour'*

The query every fixture is normalised under (it lands in `ImageResult.query`).

### illustration.schema_export.LICENSE_CASES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None), ...]* *= (None, '', '   ', 'by-sa', 'BY', '  BY  ', 'cc0', 'CC0 1.0', 'cc-0', 'cc-zero', 'cc-by-sa-4.0', 'CC BY-SA 4.0', 'cc-by-nc-nd-2.0', 'cc_by_3.0', 'Pexels License', 'Pixabay License', 'PD-USGov', 'public domain', 'Public Domain Mark', 'pdm', 'cc-pdm', 'sampling+', 'by-nc', 'CC-BY-SA-v2.5')*

Licence spellings the TS `normalizeLicense` must fold identically.

### illustration.schema_export.LICENSE_URL_CASES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None), ...]* *= (None, '', 'http://creativecommons.org/licenses/by/4.0/', 'http://creativecommons.org/licenses/by/3.0/de/', 'http://creativecommons.org/licenses/by/3.0/de/deed.en', 'http://creativecommons.org/licenses/by/2.0/en-gb/legalcode', 'http://creativecommons.org/licenses/by-nc/2.0/nl', 'https://www.creativecommons.org/licenses/by-sa/4.0/deed.en', 'http://creativecommons.org/licenses/by-nc/4.0', 'http://creativecommons.org/licenses/by-nd/2.5/', 'http://creativecommons.org/licenses/by-nc-sa/4.0/', 'http://creativecommons.org/licenses/by-nc-nd/4.0/', 'http://creativecommons.org/licenses/BY-SA/4.0/', 'http://creativecommons.org/publicdomain/zero/1.0/', 'http://creativecommons.org/publicdomain/zero/1.0/deed.nl', 'http://creativecommons.org/publicdomain/mark/1.0/', 'http://creativecommons.org/licenses/by/4.0/legalcode', 'http://creativecommons.org/licenses/by-sa/3.0/de/legalcode', 'http://creativecommons.org/licenses/by/2.0/en-gb/', 'http://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans', '  http://creativecommons.org/licenses/by/4.0/  ', 'PD-USGov', 'pd-usgov', 'http://rightsstatements.org/vocab/InC/1.0/', 'http://rightsstatements.org/vocab/InC-EDU/1.0/', 'http://rightsstatements.org/vocab/InC-NC/1.0/', 'http://rightsstatements.org/vocab/InC-RUU/1.0/', 'http://rightsstatements.org/vocab/InC-OW-EU/1.0/', 'http://rightsstatements.org/vocab/NoC-CR/1.0/', 'http://rightsstatements.org/vocab/NoC-NC/1.0/', 'http://rightsstatements.org/vocab/NoC-OKLR/1.0/', 'http://rightsstatements.org/vocab/NoC-US/1.0/', 'http://rightsstatements.org/vocab/CNE/1.0/', 'http://rightsstatements.org/vocab/UND/1.0/', 'http://rightsstatements.org/vocab/NKC/1.0/', 'https://rightsstatements.org/vocab/InC/1.0/', 'https://rightsstatements.org/vocab/InC-EDU/1.0/', 'https://rightsstatements.org/vocab/InC-NC/1.0/', 'https://rightsstatements.org/vocab/InC-RUU/1.0/', 'https://rightsstatements.org/vocab/InC-OW-EU/1.0/', 'https://rightsstatements.org/vocab/NoC-CR/1.0/', 'https://rightsstatements.org/vocab/NoC-NC/1.0/', 'https://rightsstatements.org/vocab/NoC-OKLR/1.0/', 'https://rightsstatements.org/vocab/NoC-US/1.0/', 'https://rightsstatements.org/vocab/CNE/1.0/', 'https://rightsstatements.org/vocab/UND/1.0/', 'https://rightsstatements.org/vocab/NKC/1.0/', 'http://creativecommons.org/licenses/by-xx/4.0/', 'http://creativecommons.org/licenses/sa/4.0/', 'http://creativecommons.org/licenses/by-nc-by/4.0/x/y', 'http://creativecommons.org/publicdomain/other/1.0/', 'https://example.org/licenses/by/4.0/', 'http://creativecommons.org/licenses/by/', 'http://rightsstatements.org/', 'http://creativecommons.org/licenses/by/4.0/nc/', 'http://creativecommons.org/licenses/by/4.0/nc-nd/', 'http://creativecommons.org/licenses/by/4.0/deed.nc-nd', 'http://creativecommons.org/licenses/by-sa/4.0/nd/deed.en', 'http://creativecommons.org/publicdomain/zero/1.0/nc/', 'http://creativecommons.org/licenses/by/4.0/-nc', 'http://creativecommons.org/licenses/by/4.0/by-nc/', 'http://creativecommons.org/licenses/by/4.0/\\nnc', 'http://creativecommons.org/licenses/by/4.0/ nc', 'http://creativecommons.org.evil.example/licenses/by/4.0/', 'http://user@creativecommons.org/licenses/by/4.0/', 'http://creativecommons.org/licenses/by/4.0/?x=1', 'http://creativecommons.org/licenses/by/4.0/#nc', 'http://creativecommons.org/licenses/by/%6Ec/4.0/', 'http://creativecommonſ.org/licenses/by/4.0/', 'http://creativecommons.org/publicdomain/marK/1.0/', 'http://creativecommons.org/licenses/by/４.0/')*

Licence and rights-statement URIs the TS `licenseFromUrl`, `normalizeLicense`
and `displayLicense` must read identically: every spelling a deed or a record
uses, each rights statement, and the look-alikes and hidden restrictions that
must never fold onto an open code.

### illustration.schema_export.QUERY_CASES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [int](https://docs.python.org/3/builtins/functions.html#int), [int](https://docs.python.org/3/builtins/functions.html#int)], ...]* *= (('stormy harbour', 1, 10), ('stormy harbour', 3, 5), ('Category:Ships at dusk', 1, 20), ('File:Stormy Harbour.jpg|File:Dusk Pier.jpg', 1, 10))*

`(query, page, per_page)` triples every source builds query params for.
The `Category:` and `File:` forms exercise Wikimedia’s routing; the
others are plain paging.

### illustration.schema_export.export_schema(out_dir=None, `*`, sources=None)

Write the JSON contract under `out_dir`; return the paths written.

`out_dir` defaults to the `schema/` directory of *this checkout* (the
one holding the hand-authored `fixtures/*.payload.json`). This is
repository tooling: with no checkout — an installed wheel, or a directory
with no payload fixtures — it refuses rather than scattering a partial
`schema/` tree wherever the shell happens to be.

`sources` defaults to every registered source. A source with no
`fixtures/<name>.payload.json` gets no expected-fixture file (its
registry record is still written), so a provider can be registered before
its canned payload exists, but the TS parity suite will then have nothing
to replay for it. A video source is exported like an image one: its
fixture holds `VideoResult`s.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]


# _autosummary/illustration.sequence.html.md

# illustration.sequence

Sequence-level selection — the M4 domain core (research report R2 §5).

M3’s [`illustration.curate()`](_autosummary/illustration.html.md#illustration.curate) picks the best image for *one* beat in isolation.
A storyboard is a *sequence*, so the right image for beat *i* depends on its
neighbours: consecutive shots should cohere visually, the set should stay
diverse, and no two beats should land on near-duplicate images. This module adds
that cross-shot layer — the one piece of M4 the ecosystem doesn’t already own
(`burns` renders, `walkthru` orchestrates time + narration, `lacing`
persists; none of them *choose* images).

The objective, greedily optimized left-to-right (an MMR-style pass, R2 §5):

```default
J(s) = Σ_i  rel(s_i)                          # per-beat relevance
     + α Σ_i  coherence(s_i, s_{i-1})         # consecutive-shot visual coherence
     − β Σ_i  redundancy(s_i, {s_j : j<i})    # diversity / anti-repetition
  subject to  phash_distance(s_i, s_j) ≥ τ    # hard near-duplicate constraint
```

Everything heavy is an **injectable seam**, and the defaults stay dependency-light
on purpose (the no-bloat directive): relevance defaults to the candidate’s
existing rerank `.score`; coherence/redundancy reuse the \*\*SigLIP image
embeddings illustration already caches in M2b\*\* (via
[`illustration.reranking.embed_images()`](_autosummary/illustration.reranking.html.md#illustration.reranking.embed_images), behind the `[rerank]` extra);
near-duplicate detection is an **in-house NumPy DCT perceptual hash** (no new
dep). When the embedding deps are absent the loop degrades gracefully to
relevance + dedup. Optional upgrades — `apricot` (submodular shortlisting) and
`imagededup` (CNN dedup) — plug in through the `shortlist` / `hasher` seams,
exactly like M3’s `Scorer` seam.

```pycon
>>> # offline: pure relevance, no embeddings, no dedup -> highest score per beat
>>> from illustration.schema import ImageResult
>>> beats = [
...     [ImageResult(provider="p", id="a", url="ua", score=0.9),
...      ImageResult(provider="p", id="b", url="ub", score=0.3)],
...     [ImageResult(provider="p", id="c", url="uc", score=0.2),
...      ImageResult(provider="p", id="d", url="ud", score=0.8)],
... ]
>>> sel = select_sequence(beats, embed=lambda rs: [None] * len(rs), hasher=lambda r: None)
>>> [bs.chosen.id for bs in sel.selections]
['a', 'd']
```

### Module Attributes

| [`DFLT_ALPHA`](_autosummary/illustration.sequence.html.md#illustration.sequence.DFLT_ALPHA)           | Coherence reward weight (α) — how much consecutive-shot similarity is favored.                                         |
|-----------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_BETA`](_autosummary/illustration.sequence.html.md#illustration.sequence.DFLT_BETA)            | Redundancy penalty weight (β) — how much repetition across the set is punished.                                        |
| [`DFLT_PHASH_THRESHOLD`](_autosummary/illustration.sequence.html.md#illustration.sequence.DFLT_PHASH_THRESHOLD) | Perceptual-hash Hamming distance below which two images are "near-duplicate".                                          |
| [`DFLT_SEQUENCE_N`](_autosummary/illustration.sequence.html.md#illustration.sequence.DFLT_SEQUENCE_N)      | Default candidate-pool width requested per beat by [`curate_sequence()`](_autosummary/illustration.sequence.html.md#illustration.sequence.curate_sequence). |

### Functions

| [`select_sequence`](_autosummary/illustration.sequence.html.md#illustration.sequence.select_sequence)(per_beat_candidates, \*[, ...])    | Choose one image per beat optimizing relevance + coherence − redundancy.    |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`curate_sequence`](_autosummary/illustration.sequence.html.md#illustration.sequence.curate_sequence)(beats, \*[, sources, n, per_beat]) | Curate a whole sequence: gather a candidate pool per beat, then select.     |
| [`phash`](_autosummary/illustration.sequence.html.md#illustration.sequence.phash)(image, \*[, hash_size, highfreq_factor])     | A DCT perceptual hash of a PIL image, as a `hash_size**2`-bit integer.      |
| [`hamming_distance`](_autosummary/illustration.sequence.html.md#illustration.sequence.hamming_distance)(a, b)                             | Number of differing bits between two perceptual hashes.                     |
| [`make_phash_hasher`](_autosummary/illustration.sequence.html.md#illustration.sequence.make_phash_hasher)(\*[, field, fetch])              | A pHash hasher that fetches each result's image once (cached for the pass). |

### Classes

| [`SequenceSelection`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceSelection)(\*[, selections, ...])     | One image chosen per beat, optimized for the cross-shot objective.   |
|-----------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`BeatSelection`](_autosummary/illustration.sequence.html.md#illustration.sequence.BeatSelection)(\*, beat_index, chosen[, ...]) | The chosen image (and why) for one beat in a sequence.               |
| [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult)(\*, beats, selection)         | The result of curating a whole sequence of beats.                    |

### *class* illustration.sequence.BeatSelection(`*`, beat_index, chosen, relevance=0.0, coherence=0.0, redundancy=0.0, forced_duplicate=False, n_candidates=0)

Bases: `BaseModel`

The chosen image (and why) for one beat in a sequence.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.sequence.DFLT_ALPHA *= 0.3*

Coherence reward weight (α) — how much consecutive-shot similarity is favored.

### illustration.sequence.DFLT_BETA *= 0.5*

Redundancy penalty weight (β) — how much repetition across the set is punished.

### illustration.sequence.DFLT_PHASH_THRESHOLD *= 6*

Perceptual-hash Hamming distance below which two images are “near-duplicate”.

### illustration.sequence.DFLT_SEQUENCE_N *= 12*

Default candidate-pool width requested per beat by [`curate_sequence()`](_autosummary/illustration.sequence.html.md#illustration.sequence.curate_sequence).

### *class* illustration.sequence.SequenceResult(`*`, beats, selection)

Bases: `BaseModel`

The result of curating a whole sequence of beats.

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### *class* illustration.sequence.SequenceSelection(\*, selections=<factory>, objective=0.0, notes=<factory>)

Bases: `BaseModel`

One image chosen per beat, optimized for the cross-shot objective.

#### *property* chosen *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[ImageResult](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) | [None](https://docs.python.org/3/builtins/constants.html#None)]*

The chosen image per beat, in order (`None` where a beat was empty).

#### model_config *: [ClassVar](https://docs.python.org/3/library/typing.html#typing.ClassVar)[ConfigDict]* *= {}*

Configuration for the model, should be a dictionary conforming to [`ConfigDict`][pydantic.config.ConfigDict].

### illustration.sequence.curate_sequence(beats, `*`, sources=None, n=12, per_beat=None, \*\*select_kwargs)

Curate a whole sequence: gather a candidate pool per beat, then select.

`per_beat` produces the candidate pool for one beat — a sequence of
[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult) (default: a recall + SigLIP rerank
via [`illustration.search()`](_autosummary/illustration.html.md#illustration.search), so pools carry relevance `.score`). For
the full per-beat CRAG loop, unwrap the loop’s `Candidate` envelopes:
`per_beat=lambda b: [c.result for c in illustration.curate(b).candidates]`.
Remaining keyword args pass through to [`select_sequence()`](_autosummary/illustration.sequence.html.md#illustration.sequence.select_sequence).

* **Return type:**
  [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult)

### illustration.sequence.hamming_distance(a, b)

Number of differing bits between two perceptual hashes.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### illustration.sequence.make_phash_hasher(`*`, field='thumbnail_url', fetch=None)

A pHash hasher that fetches each result’s image once (cached for the pass).

Returns `result -> int | None` (None when the image can’t be fetched or
Pillow/NumPy aren’t installed), suitable as [`select_sequence()`](_autosummary/illustration.sequence.html.md#illustration.sequence.select_sequence)’s
`hasher` seam. The fetch is content-deduped within the pass.

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult)], [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### illustration.sequence.phash(image, `*`, hash_size=8, highfreq_factor=4)

A DCT perceptual hash of a PIL image, as a `hash_size**2`-bit integer.

The standard pHash: resize to grayscale, take the low-frequency DCT block,
threshold against its median (excluding the DC term), pack into bits.
Implemented with a NumPy DCT matrix so it needs only Pillow + NumPy.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### illustration.sequence.select_sequence(per_beat_candidates, `*`, relevance=None, embed=None, hasher=None, shortlist=None, alpha=0.3, beta=0.5, phash_threshold=6, signature=None)

Choose one image per beat optimizing relevance + coherence − redundancy.

A greedy left-to-right pass: at each beat, pick the candidate maximizing
`rel + α·coherence(prev) − β·max_redundancy(chosen)`, excluding any
near-duplicate (pHash Hamming < `phash_threshold`) of an already-chosen
image. If *every* candidate for a beat is a near-duplicate, the constraint is
relaxed for that beat and the choice is flagged `forced_duplicate`.

Seams (all default to the lean in-house / M2b path, injectable for tests or
upgrades): `relevance` (default: candidate `.score` or 0), `embed`
(default: cached SigLIP embeddings via `[rerank]`; coherence/redundancy are
skipped when unavailable), `hasher` (default: in-house DCT pHash; dedup is
skipped when Pillow/NumPy are unavailable), `shortlist` (optional per-beat
pre-filter, e.g. an `apricot` submodular representative set).

`signature` upgrades the duplicate constraint from *same raster* to \*same
subject\* ([`illustration.duplicates`](_autosummary/illustration.duplicates.html.md#module-illustration.duplicates)). pHash cannot tell that four
nineteenth-century engravings after one portrait are one picture, and a
sequence that spends four beats on them is the failure this guards. When
given, it replaces the pHash test entirely — it strictly subsumes it.

* **Return type:**
  [`SequenceSelection`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceSelection)


# _autosummary/illustration.shots.html.md

# illustration.shots

Cut a video into shots: the first step of moment retrieval (#84, part of #37).

Long footage is not one picture. To say *where* in a reel something is, the
reel is first cut into shots (spans between hard cuts), each shot is scored, and
the best span is chosen. This module is the first step: shots in, as
[`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan) objects that cover the clip with no gap.

Two ways in, one result.

- **Frames in** ([`frame_shots()`](_autosummary/illustration.shots.html.md#illustration.shots.frame_shots)): a pure detector over `(t, image)` pairs,
  with no dependency beyond numpy and Pillow. It works on frames the package
  already samples ([`illustration.frames`](_autosummary/illustration.frames.html.md#module-illustration.frames): storyboards, or frames cut from a
  file), so it needs no video file and is testable offline. It compares colour
  histograms of consecutive frames, and calls a cut where the distance is both
  large (`threshold`) and large against its recent neighbours (`ratio`, so a
  camera whip or a flicker that raises every distance is not a cut).
  The resolution is the sampling interval: a cut is placed at the first frame of
  the new shot, so sample about as often as the shortest shot you care about.
- **A file in** ([`scenedetect_shots()`](_autosummary/illustration.shots.html.md#illustration.shots.scenedetect_shots)): PySceneDetect’s `ContentDetector`
  on the file, exact to the frame (the `[shots]` extra, imported lazily).

**What a wrong answer costs** ([`ERROR_COSTS`](_autosummary/illustration.shots.html.md#illustration.shots.ERROR_COSTS), data): a *missed* cut joins two shots
into one span, and the best-span choice downstream can then return footage from the wrong
scene; a *false* cut only splits a shot in two, which moment retrieval (#86) re-joins when
neighbouring shots score alike. So a missed cut costs more, and the defaults lean towards
cutting too much (a low `threshold` and `ratio`). The numbers are starting points, not
benchmarked: a corpus with marked cuts would set them by expected cost.

[`detect_shots()`](_autosummary/illustration.shots.html.md#illustration.shots.detect_shots) picks by the kind of `source` (a path: the file route;
anything else: frames), and takes `detector=` to swap in another (TransNetV2,
a hosted service): a callable `source -> list[TimeSpan]`.

```pycon
>>> import numpy as np
>>> dark, light = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 200, np.uint8)
>>> frames = [(0.0, dark), (1.0, dark), (2.0, light), (3.0, light)]
>>> [(s.start, s.end) for s in detect_shots(frames, duration=4.0, min_len_s=0.5)]
[(0.0, 2.0), (2.0, 4.0)]
```

### Module Attributes

| [`ERROR_COSTS`](_autosummary/illustration.shots.html.md#illustration.shots.ERROR_COSTS)            | What each kind of wrong answer costs, relative (see the module docstring).                        |
|-------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| [`DFLT_THRESHOLD`](_autosummary/illustration.shots.html.md#illustration.shots.DFLT_THRESHOLD)         | A cut needs a histogram distance (0 = same, 1 = disjoint) of at least this.                       |
| [`DFLT_RATIO`](_autosummary/illustration.shots.html.md#illustration.shots.DFLT_RATIO)             |                                                                                                   |
| [`DFLT_MIN_SHOT_S`](_autosummary/illustration.shots.html.md#illustration.shots.DFLT_MIN_SHOT_S)        | the stronger one stays.                                                                           |
| [`DFLT_CONTENT_THRESHOLD`](_autosummary/illustration.shots.html.md#illustration.shots.DFLT_CONTENT_THRESHOLD) | PySceneDetect's `ContentDetector` threshold (its own scale, 0-255 of colour change; its default). |

### Functions

| [`detect_shots`](_autosummary/illustration.shots.html.md#illustration.shots.detect_shots)(source, \*[, detector])     | The shots of `source`, as ordered spans that touch.                                               |
|-------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| [`frame_shots`](_autosummary/illustration.shots.html.md#illustration.shots.frame_shots)(frames, \*[, duration, ...]) | Shots of a clip from frames sampled over it, by histogram distance.                               |
| [`histogram_distance`](_autosummary/illustration.shots.html.md#illustration.shots.histogram_distance)(a, b, \*[, bins])     | How different two frames' colour histograms are: 0 identical, 1 disjoint.                         |
| [`scenedetect_shots`](_autosummary/illustration.shots.html.md#illustration.shots.scenedetect_shots)(path, \*[, ...])       | Shots of a video file by PySceneDetect's `ContentDetector` (the `[shots]` extra, 0.7+).           |
| [`spans_from_cuts`](_autosummary/illustration.shots.html.md#illustration.shots.spans_from_cuts)(cuts, \*[, start])       | Gap-free spans from `start` to `end` split at `cuts` (cuts outside, or at the ends, are dropped). |

### Exceptions

| [`ShotDependencyError`](_autosummary/illustration.shots.html.md#illustration.shots.ShotDependencyError)   | The optional extra the chosen detector needs is not installed.   |
|------------------------------------------------------------------------|------------------------------------------------------------------|

### illustration.shots.DFLT_CONTENT_THRESHOLD *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 27.0*

PySceneDetect’s `ContentDetector` threshold (its own scale, 0-255 of colour change; its default).

### illustration.shots.DFLT_MIN_SHOT_S *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.5*

the stronger one stays.

* **Type:**
  Cuts closer than this (seconds) are one cut

### illustration.shots.DFLT_RATIO *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 2.5*

… and at least this many times the mean of the last `window` distances that were not cuts.

### illustration.shots.DFLT_THRESHOLD *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.3*

A cut needs a histogram distance (0 = same, 1 = disjoint) of at least this.

### illustration.shots.ERROR_COSTS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]* *= {'false_cut': 1.0, 'missed_cut': 3.0}*

What each kind of wrong answer costs, relative (see the module docstring). A missed cut
merges two shots; a false cut splits one, and is undone by neighbours that score alike.

### *exception* illustration.shots.ShotDependencyError

Bases: [`ImportError`](https://docs.python.org/3/builtins/exceptions.html#ImportError)

The optional extra the chosen detector needs is not installed.

### illustration.shots.detect_shots(source, `*`, detector=None, \*\*options)

The shots of `source`, as ordered spans that touch.

`source`: one file path (PySceneDetect) or `(t, image)` frames (the pure
detector); `options` go to that detector (their names differ: `threshold` for
frames, `content_threshold` for a file). `detector=`: any callable
`(source, **options) -> spans` replaces both (TransNetV2, a hosted service); its
answer (`TimeSpan` objects or `(start, end)` pairs) is checked to touch. The built-in
routes also start at the clip’s start and end at its end.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan)]

### illustration.shots.frame_shots(frames, `*`, duration=None, threshold=0.3, ratio=2.5, window=5, min_len_s=0.5, bins=16)

Shots of a clip from frames sampled over it, by histogram distance.

`frames`: `(t, image)` pairs in time order. `duration`: the clip’s
length, the end of the last shot (default: the last frame’s time). A cut is
placed at the first frame of the new shot. See the module docstring for
`threshold` and `ratio`; `min_len_s` merges cuts closer than it.

A single frame, or none, is one shot (or no shot). A cut closer than `min_len_s` to the
start or the end of the clip is dropped: that is the shortest shot kept. Frames are sorted by time.

```pycon
>>> import numpy as np
>>> a, b = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 255, np.uint8)
>>> [(s.start, s.end) for s in frame_shots([(0, a), (1, a), (2, b), (3, b)], duration=4)]
[(0.0, 2.0), (2.0, 4.0)]
>>> frame_shots([])
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan)]

### illustration.shots.histogram_distance(a, b, `*`, bins=16)

How different two frames’ colour histograms are: 0 identical, 1 disjoint.

Half the L1 distance between the per-channel normalised histograms, so the
scale does not depend on the frame size or the number of channels.

```pycon
>>> import numpy as np
>>> black, white = np.zeros((4, 4, 3), np.uint8), np.full((4, 4, 3), 255, np.uint8)
>>> histogram_distance(black, black), histogram_distance(black, white)
(0.0, 1.0)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### illustration.shots.scenedetect_shots(path, `*`, content_threshold=27.0, min_len_s=0.5)

Shots of a video file by PySceneDetect’s `ContentDetector` (the `[shots]` extra, 0.7+).

Exact to the frame. `content_threshold` is PySceneDetect’s own scale (0-255 of colour
change), not [`frame_shots()`](_autosummary/illustration.shots.html.md#illustration.shots.frame_shots)’s `threshold` fraction. A clip with no cut is one shot.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan)]

### illustration.shots.spans_from_cuts(cuts, `*`, start=0.0, end)

Gap-free spans from `start` to `end` split at `cuts` (cuts outside, or at the ends, are dropped).

```pycon
>>> [(s.start, s.end) for s in spans_from_cuts([2.0, 5.0], end=8.0)]
[(0.0, 2.0), (2.0, 5.0), (5.0, 8.0)]
>>> [(s.start, s.end) for s in spans_from_cuts([0.0, 9.0], end=8.0)]
[(0.0, 8.0)]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimeSpan`](_autosummary/illustration.schema.html.md#illustration.schema.TimeSpan)]


# _autosummary/illustration.text.html.md

# illustration.text

Small text helpers shared by the video-retrieval modules (words of a text, overlap with a query).

### Functions

| [`word_overlap`](_autosummary/illustration.text.html.md#illustration.text.word_overlap)(query, text)   | The share of the query's words that `text` has, 0 to 1.   |
|------------------------------------------------------------------------------|-----------------------------------------------------------|

### illustration.text.word_overlap(query, text)

The share of the query’s words that `text` has, 0 to 1.

```pycon
>>> word_overlap("red kite flying", "A red kite over the hill"), word_overlap("", "x")
(0.6666666666666666, 0.0)
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)


# _autosummary/illustration.translation.html.md

# illustration.translation

Canonical → native parameter translation (the `denote` `param_map` idiom).

Each source declares a `param_map` mapping a *canonical* façade parameter name
to how that source expresses it natively. [`make_param_translator()`](_autosummary/illustration.translation.html.md#illustration.translation.make_param_translator) turns a
`param_map` into a callable that rewrites a dict of canonical kwargs into the
provider’s native kwargs, degrading gracefully on parameters the source does not
support.

A `param_map` value may be:

- a `str` — straight rename to that native parameter name;
- a `dict` — `{"name": <native>, "coerce": <fn>, "choices": <set>}` where
  `coerce` transforms the value (e.g. vocabulary mapping) and `choices`
  validates it;
- `None` — the parameter is *explicitly unsupported* by this source (degrade);
-  *(a canonical key absent from the map is also treated as unsupported)*.

```pycon
>>> pmap = {
...     "orientation": {"name": "aspect_ratio",
...                     "coerce": lambda o: {"landscape": "wide"}.get(o, o)},
...     "size": "size",
...     "license_type": None,
... }
>>> translate = make_param_translator(pmap)
>>> native, dropped = translate({"orientation": "landscape", "size": "large",
...                              "license_type": "commercial"})
>>> native
{'aspect_ratio': 'wide', 'size': 'large'}
>>> dropped
['license_type']
```

### Module Attributes

| [`ParamTranslator`](_autosummary/illustration.translation.html.md#illustration.translation.ParamTranslator)   | A translator maps canonical kwargs -> (native kwargs, dropped canonical names).   |
|--------------------------------------------------------------------|-----------------------------------------------------------------------------------|

### Functions

| [`make_param_translator`](_autosummary/illustration.translation.html.md#illustration.translation.make_param_translator)(param_map, \*[, ...])   | Build a translator from a `param_map` (see module docstring).   |
|------------------------------------------------------------------------------------------------|-----------------------------------------------------------------|

### illustration.translation.ParamTranslator

A translator maps canonical kwargs -> (native kwargs, dropped canonical names).

alias of `Callable`[[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], `Tuple`[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

### illustration.translation.make_param_translator(param_map, `*`, on_unsupported='ignore', source_name='')

Build a translator from a `param_map` (see module docstring).

`on_unsupported` governs what happens when a canonical param has no native
equivalent: `'ignore'` (drop silently, the graceful default), `'warn'`
(drop + [`warnings.warn()`](https://docs.python.org/3/library/warnings.html#warnings.warn)), or `'raise'` (raise `ValueError`).
Parameters whose value is `None` are skipped entirely (an unset filter).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]], [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]


# _autosummary/illustration.video.html.md

# illustration.video

Narration → Ken-Burns video hook — the M4 integration seam.

illustration’s job ends at *choosing* the images (see [`illustration.sequence`](_autosummary/illustration.sequence.html.md#module-illustration.sequence));
turning an ordered set of stills + narration into a pan/zoom video is the
ecosystem’s job. This module is the thin hook into it, in two flavours (both
opt-in, behind the `[video]` extra, both lazy-imported):

1. [`render_sequence_video()`](_autosummary/illustration.video.html.md#illustration.video.render_sequence_video) — the **direct convenience**: selections →
   `[(image, ken_burns_path, duration)]` → `burns.ken_burns_film`. Uses
   `burns` directly (pure substrate, the same renderer `walkthru` uses) — it
   deliberately does **not** route through `walkthru`’s reelee render target,
   which would risk an `illustration → reelee → illustration` cycle. Narration
   audio is supplied pre-built (e.g. from `mixing` or `walkthru`).
2. [`to_walkthru_document()`](_autosummary/illustration.video.html.md#illustration.video.to_walkthru_document) — the **pure-data adapter**: build a
   `walkthru.DemoDocument` (one b-roll beat per chosen image, poster slots
   filled, narration track populated) that a `walkthru`-using consumer (reelee)
   can pace, TTS, caption, and render its own way. No rendering happens here.

```pycon
>>> # the data adapter is pure (needs walkthru); the render hook needs burns+ffmpeg
>>> import importlib.util
>>> bool(importlib.util.find_spec("walkthru"))
True
```

### Module Attributes

| [`DFLT_PANEL_DURATION_S`](_autosummary/illustration.video.html.md#illustration.video.DFLT_PANEL_DURATION_S)   | Default per-beat on-screen duration (seconds) when none is supplied.   |
|--------------------------------------------------------------------------|------------------------------------------------------------------------|
| [`DFLT_FPS`](_autosummary/illustration.video.html.md#illustration.video.DFLT_FPS)                | Default frame rate for the rendered film.                              |

### Functions

| [`render_sequence_video`](_autosummary/illustration.video.html.md#illustration.video.render_sequence_video)(selections, \*, saveas)   | Render chosen images into a single Ken-Burns film via `burns`.              |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`to_walkthru_document`](_autosummary/illustration.video.html.md#illustration.video.to_walkthru_document)(selections, \*[, ...])     | Build a `walkthru.DemoDocument` from the selections (pure data, no render). |

### illustration.video.DFLT_FPS *= 30*

Default frame rate for the rendered film.

### illustration.video.DFLT_PANEL_DURATION_S *= 4.0*

Default per-beat on-screen duration (seconds) when none is supplied.

### illustration.video.render_sequence_video(selections, `*`, saveas, durations=4.0, narration_audio=None, fps=30, style='push', output_aspect=None, image_loader=None, render=None)

Render chosen images into a single Ken-Burns film via `burns`.

`selections` may be a [`SequenceResult`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceResult), a
[`SequenceSelection`](_autosummary/illustration.sequence.html.md#illustration.sequence.SequenceSelection), or a plain list of
[`ImageResult`](_autosummary/illustration.schema.html.md#illustration.schema.ImageResult). Each image gets an auto motion
path (`burns.ken_burns_path`, alternating push/pull for rhythm) and its
`durations` slice; `narration_audio` (a pre-built track) is muxed in.
Beats with no chosen image are skipped.

Seams: `image_loader` fetches an image to a PIL image (default: the shared
cached fetch — `burns` decodes PIL, not URLs); `render` is the renderer
(default: `burns.ken_burns_film`) — inject a stub to test without ffmpeg.
Returns whatever `render` returns (the output path for the default).

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)

### illustration.video.to_walkthru_document(selections, `*`, narration=None, durations=4.0, doc_id='illustration-storyboard', title=None)

Build a `walkthru.DemoDocument` from the selections (pure data, no render).

Emits one b-roll beat per chosen image (`poster` = the image URL,
`timing` from `durations`) and, if `narration` is given (one string per
beat), a narration track anchored to each beat. The consumer then runs
`walkthru.realize_narration` / `pace_steps_to_narration` / its renderer.
Beats with no chosen image are skipped. Needs the `[video]` extra.

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)


# _autosummary/illustration.video_duplicates.html.md

# illustration.video_duplicates

Tell when two video hits are the same film, and where a clip sits in a longer one (#87, part of #37).

Image duplicates ([`illustration.duplicates`](_autosummary/illustration.duplicates.html.md#module-illustration.duplicates)) compare one picture with one picture. Two uploads of
a film share no single picture to compare: they differ in size, encoding, frame rate and length. What
they share is most of their pictures, **at the same distance from each other in time**. So:

1. each film is a few sampled frames, each with its time and its perceptual hash
   ([`illustration.sequence.phash()`](_autosummary/illustration.sequence.html.md#illustration.sequence.phash));
2. two frames match when their hashes are close, and [`find_clip()`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.find_clip) looks for the one shift in time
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

**What a wrong answer costs** ([`ERROR_COSTS`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.ERROR_COSTS), data): a *false match* drops a film the caller never
learns of; a *missed* one leaves two of the same in a list a person or a later step still sees. So a
match needs [`MIN_PICTURES`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.MIN_PICTURES) different pictures, and more frames lined up than chance would give: a
frame that looks like the rest of the film too would line up anywhere.

**Measured** on six Commons films of 21 to 69 s (two volcanoes and two waterfalls among them), each
against a small, brighter, heavily compressed copy of itself and against the five others. Of 1.6 million
pairs of frames from different films none was within [`DFLT_MAX_DISTANCE`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.DFLT_MAX_DISTANCE) bits; no film or excerpt was
taken for another, nor one part of a film for another part. A copy read at the same moments
([`DFLT_FRAMES`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.DFLT_FRAMES) frames) was always recognised; with every moment moved at random by up to 0.4 s, 88
times in 100, by up to 1 s, 64. An excerpt of 8 s was found 66 times in 100 in a film sampled twice a second,
nearly always within 1 s of its place: nearly all the others show fewer than three different pictures.

**What it does not see.** Fixed-camera footage, unless something in it changes enough. A mirrored or heavily
cropped copy. One whose start was cut: by 1 s, three of the six films above were still recognised. A YouTube
storyboard against a file read by seeks: with a picture every five seconds two of the six, every ten one. A
film whose host stops half way (Commons limits bursts of reads): that one is warned of.

**What it may take for the same:** two edits that share most of their shots and are as long. And
[`find_clip()`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.find_clip) can place a piece of one talk in **another talk by the same camera in the same room**: in
drawn talks with a speaker who fills a fifth of the width and walks about, 12 to 21 pieces of 100 up to
three minutes long, up to a third for some talks, fewer with a smaller speaker. Whole talks were never
taken for one another.

### Module Attributes

| [`ERROR_COSTS`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.ERROR_COSTS)       | What each kind of wrong answer costs, relative (see the module docstring).   |
|--------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`DFLT_MAX_DISTANCE`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.DFLT_MAX_DISTANCE) | Hashes at most this many bits apart (of 64) are one picture.                 |
| [`DFLT_MIN_COVERAGE`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.DFLT_MIN_COVERAGE) | The share of a clip's frames that must line up in the film.                  |
| [`MIN_PICTURES`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.MIN_PICTURES)      |                                                                              |
| [`DFLT_FRAMES`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.DFLT_FRAMES)       | Frames read per search result.                                               |

### Functions

| [`dedupe_videos`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.dedupe_videos)(results, \*[, strategy])         | `results` with copies of a film collapsed, order kept: [`illustration.dedupe()`](_autosummary/illustration.html.md#illustration.dedupe) for video.              |
|-------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`find_clip`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.find_clip)(clip, film, \*[, max_distance, ...]) | Where `clip` is in `film`, or `None`: both as `(seconds, picture)` pairs.                                                                                                 |
| [`group_duplicate_videos`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.group_duplicate_videos)(results, \*[, ...])     | Partition `results` into groups of the same film, as [`illustration.group_duplicates()`](_autosummary/illustration.html.md#illustration.group_duplicates) does. |
| [`timed_frames`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.timed_frames)(result, \*[, n])                  | `n` frames of a search result with their times, read without downloading the film.                                                                                        |

### Classes

| [`ClipMatch`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.ClipMatch)(span, offset, coverage)   | Where a clip was found in a film.   |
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
([`illustration.sequence.DFLT_PHASH_THRESHOLD`](_autosummary/illustration.sequence.html.md#illustration.sequence.DFLT_PHASH_THRESHOLD)): two samplings of a film are a moment apart.

### illustration.video_duplicates.DFLT_MIN_COVERAGE *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.6*

The share of a clip’s frames that must line up in the film.

### illustration.video_duplicates.ERROR_COSTS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]* *= {'false_match': 5.0, 'missed_match': 1.0}*

What each kind of wrong answer costs, relative (see the module docstring).

### illustration.video_duplicates.MIN_PICTURES *: [int](https://docs.python.org/3/builtins/functions.html#int)* *= 3*

… and they must show at least this many different pictures. One view held for the whole film is no
evidence: another talk in the same room, or the next minute of the same one, lines up as well.

### illustration.video_duplicates.dedupe_videos(results, `*`, strategy='best', \*\*grouping)

`results` with copies of a film collapsed, order kept: [`illustration.dedupe()`](_autosummary/illustration.html.md#illustration.dedupe) for video.

`strategy` is one of [`illustration.duplicates.DUPLICATE_STRATEGIES`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DUPLICATE_STRATEGIES) (`"best"` keeps the
largest picture) or a callable; the rest goes to [`group_duplicate_videos()`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.group_duplicate_videos).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`VideoResult`](_autosummary/illustration.schema.html.md#illustration.schema.VideoResult)]

### illustration.video_duplicates.find_clip(clip, film, `*`, max_distance=10, min_coverage=0.6)

Where `clip` is in `film`, or `None`: both as `(seconds, picture)` pairs.

Sample `film` densely enough for what moves in it: a frame of the clip can only match a picture
taken close to the same moment (two a second do for most footage;
[`illustration.frames_sources.file_sampler()`](_autosummary/illustration.frames_sources.html.md#illustration.frames_sources.file_sampler) samples a file), and evenly. The two need not be
sampled alike. A clip that shows fewer than [`MIN_PICTURES`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.MIN_PICTURES) different pictures is not looked for.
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
  [`ClipMatch`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.ClipMatch) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.video_duplicates.group_duplicate_videos(results, \*, frames_of=None, max_distance=10, min_coverage=0.6, quality=<function \_film_quality>, workers=None)

Partition `results` into groups of the same film, as [`illustration.group_duplicates()`](_autosummary/illustration.html.md#illustration.group_duplicates) does.

Groups come in the order their first member appears, members best first by `quality` (the larger
picture; a hit that states no size counts as the smallest). Every member matches every other. \*\*Only
films of about the same length are compared\*\*, and only those are read, so a list with no two alike
costs nothing. An excerpt is not the same film as the reel it is from ([`find_clip()`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.find_clip) finds those),
nor are two `moment`s of one film.

`frames_of(result)` gives `(seconds, picture)` pairs (default: [`timed_frames()`](_autosummary/illustration.video_duplicates.html.md#illustration.video_duplicates.timed_frames)), for
`workers` results at once (default: one for your own, `illustration.keyframes.WORKERS` for the
package’s). A film that cannot be read, or not all of it, is warned of, as a copy of it may be
missed; when none could be read and a dependency is missing, that is raised.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`DuplicateGroup`](_autosummary/illustration.duplicates.html.md#illustration.duplicates.DuplicateGroup)]

### illustration.video_duplicates.timed_frames(result, `*`, n=8)

`n` frames of a search result with their times, read without downloading the film.

From a YouTube storyboard, or `ffmpeg` seeks into the smallest rendition
([`illustration.keyframes`](_autosummary/illustration.keyframes.html.md#module-illustration.keyframes)): not from a provider’s previews, which do not say when they are.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]


# ai-agents.html.md

# For AI agents

`illustration` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `illustration`

Use when you need to FIND AN EXISTING image — stock, Creative-Commons, or public-domain — to illustrate a narration beat, storyboard panel, script line, scene description, or slide. Retrieval, NOT generation. Triggers on “find a photo/image for this beat”, “illustrate this narration”, “get b-roll stills for a voiceover”, “search stock images”, “find a public-domain / CC image of X”, “pick one image per beat for a storyboard”, “openverse / wikimedia commons / pexels / pixabay search”, and any use of illustration.search / rerank / curate / curate_sequence / license_allowlist / to_walkthru_document. Use INSTEAD of generating an image whenever a real photograph or existing artwork is wanted, and BEFORE hand-rolling an HTTP client against a stock-photo API. ALSO read it before shipping any retrieved image into a video, page, or deck — it carries the licence and attribution obligations that come with third-party media.

Source: [`.claude/skills/illustration`](https://github.com/reeleehq/illustration/tree/HEAD/.claude/skills/illustration).

## Instruction files

Files agents read before working in this repository.

- [`CLAUDE.md`](https://github.com/reeleehq/illustration/tree/HEAD/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://reeleehq.github.io/illustration/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`illustration.md`](https://reeleehq.github.io/illustration/illustration.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://reeleehq.github.io/illustration/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-22 20:45 UTC** from commit 087de03 on branch main, for **illustration 0.0.55** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 087de036f84f00c62665de669519fe09736c2579 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/illustration |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/illustration                                                         |
| Run          | 51165034359                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 087de036f84f00c62665de669519fe09736c2579 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #006c70                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.55, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/illustration && cd illustration
git checkout 087de036f84f00c62665de669519fe09736c2579
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


