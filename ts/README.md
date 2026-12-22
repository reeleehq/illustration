# illustration-search

Text-to-image retrieval over open-media corpora, **in the browser**. The TypeScript twin of the Python [`illustration`](https://github.com/reeleehq/illustration) package: one `search()` over Openverse, Wikimedia Commons, Pexels and Pixabay, every hit normalised into one schema with licence and attribution first-class.

```bash
npm install illustration-search
```

```ts
import { search } from 'illustration-search';

// Openverse and Wikimedia need no key.
const hits = await search('stormy harbour at dusk', { n: 5 });

// Pexels and Pixabay take the caller's own key. The facade never reads storage.
const stock = await search('harbour', {
  source: ['pexels', 'pixabay'],
  credentials: { pexels: PEXELS_KEY, pixabay: PIXABAY_KEY },
  orientation: 'landscape',
  licenseAllow: true, // keep only commercial-safe licences
});

for (const h of hits) console.log(h.url, h.license, h.attribution, h.cacheable);
```

All four providers answer browser requests directly, with two things to know. **Commons sends CORS headers only when the request carries `origin=*`**, which the generated source record adds for you; a curl without it reads green and a browser is blocked. And the table of `*` origins is for *simple* requests: the `userAgent` option sends a non-simple `Api-User-Agent` header, which makes a browser preflight, and the preflight allow-lists are tighter (Openverse's does not list `api-user-agent`; Pixabay answers `OPTIONS` with 405). So `userAgent` is sent only to sources whose record sets `api_user_agent` (today, Wikimedia). The transport is one option, `fetch`, so a server relay is a `fetch` that rewrites the URL.

## What a hit carries

An `ImageResult`, generated from the Python schema: `provider`, `id`, `url`, `thumbnail_url`, `width`, `height`, `title`, `description`, `tags`, the eight **rights fields** (`license`, `license_url`, `attribution`, `source_page_url`, `author`, `author_url`, `cacheable`, `license_conditions`, exported as `RIGHTS_FIELDS`; the last says what the licence asks beyond its name, as codes of `LICENSE_CONDITIONS`; `[]` = nothing more, `null` = not known; refuse some with `licenseRefuse`), `avg_color`, `query`, `score`, and `raw` (the untranslated provider payload).

Aggregators disclaim licence accuracy, so the gate is yours: `licenseAllow: true` (the default commercial-safe set) or a list of codes. Both sides are normalised through the same alias table as Python (`normalizeLicense`), and unknown is never allowed.

## Video

`search(q, { media: 'video' })` queries the default video sources (`wikimedia_video`, keyless) and returns `VideoResult`s: `duration_s`, `renditions` (each with its mime type, codec, size), `poster_url`, `preview_frames`. Name a keyed one with `source: 'pexels_video'` or `'europeana_video'` and pass its key in `credentials`. `minDuration` / `maxDuration` (seconds) are applied to the assembled results; a hit with no recorded duration is dropped, so with bounds a search can return fewer than `n`. A source asked for the wrong media is an error; with no source registered for a media the result is `[]` and a warning says why.

Some facts need a second call: `resolve(hit, { credentials })` completes a shortlisted result through its source (Europeana's record gives the duration and the renditions). Ask it for the items you shortlist, not for every hit.

Licence URIs are read like their Python twins: `licenseFromUrl('http://creativecommons.org/licenses/by-sa/4.0/')` is `cc-by-sa-4.0`, a rights statement (`rightsstatements.org`) folds to its own `rs-…` code and never passes the allowlist, and `displayLicense` gives the human spelling for a credit line.

## What this package deliberately does not do

- **Store bytes.** URLs from providers are ephemeral or hotlink-restricted (Pixabay). Ingest a chosen picture into your own store, with its rights record; `cacheable` says whether you may.
- **Rerank, dedupe, curate.** That is `illustration`'s Layer 2 (SigLIP, DINOv2, a VLM judge) and stays on the Python side.

## How it stays in step with Python

`schema/` at the repo root is written by `illustration export-schema`: the JSON Schema, the source registry, the licence tables and **parity fixtures** (what Python makes of each provider's canned payload, and of each filter combination). `npm run codegen` generates `src/generated/` from it, and `npm test` replays every fixture through the hand-ported provider code. A change on either side that forgets the other fails CI.

Adding a provider: register it on the Python side, run `illustration export-schema`, write its hooks under `src/providers/`, and `registerSource` it.
