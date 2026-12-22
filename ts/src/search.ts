/**
 * The front door: `search(query, options)`, the TS twin of `illustration.search`.
 *
 * Layer 1 only. Rerank, dedupe and curation (illustration's Layer 2) are model
 * and numpy territory and stay on the Python side; caching is the application's
 * (a browser has no content-addressed store, the server relay's side does).
 *
 * `media: "video"` searches the video sources (`DFLT_VIDEO_SOURCES`: the keyless ones; name
 * a keyed one, e.g. `source: "pexels_video"`) and returns `VideoResult`s; `minDuration` /
 * `maxDuration` and `resolve` are the video extras, as on the Python side.
 */

import { CONSTANTS } from './generated/constants';
import type { ImageResult } from './generated/image-result';
import type { VideoResult } from './generated/video-result';
import { checkedConditions, licenseAllowlist, withoutConditions } from './licensing';
import { defaultSources, getSource } from './registry';
import { type MediaResult, resolveResult, searchSource } from './source';

export type MediaType = 'image' | 'video';

export interface SearchOptions {
  /** Results wanted **per source** (default `CONSTANTS.defaults.n`). */
  readonly n?: number;
  /** A source name, a list of names, or omitted for the default set. */
  readonly source?: string | readonly string[];
  readonly orientation?: 'landscape' | 'portrait' | 'square' | (string & {});
  readonly size?: 'large' | 'medium' | 'small' | (string & {});
  /** Exclude mature content where the provider supports it (default `true`). */
  readonly safe?: boolean;
  /** `commercial` | `all-cc` | `modification` | `all` (providers with licence filtering). */
  readonly licenseType?: string;
  /** A named colour or `#hex` (Pexels, Pixabay). */
  readonly color?: string;
  /** `photo` | `illustration` | `vector` (providers map or skip what they lack). */
  readonly contentType?: 'photo' | 'illustration' | 'vector' | (string & {});
  /** The licence gate: `false` (default) = none; `true` = the default commercial-safe
   *  allowlist; an iterable of codes = keep only those. Aggregators disclaim licence
   *  accuracy, so gate when commercial use matters. */
  readonly licenseAllow?: boolean | Iterable<string>;
  /** Conditions you cannot meet, as `LICENSE_CONDITIONS` codes (e.g. `['no-standalone-resale']`
   *  to sell prints): drops the hits whose licence sets one, or whose conditions are not known. */
  readonly licenseRefuse?: Iterable<string>;
  /** Per-source native params, e.g. `{ pexels: { color: 'blue' } }` (the escape hatch). */
  readonly providerParams?: Readonly<Record<string, Readonly<Record<string, unknown>>>>;
  /** The caller's keys by provider name. The facade never reads storage. */
  readonly credentials?: Readonly<Record<string, string | null | undefined>>;
  /** `'caller'` (default): keyed providers need `credentials`. `'transport'`: the
   *  `fetch` you pass is a relay that adds keys itself — none required, none sent. */
  readonly auth?: 'caller' | 'transport';
  /** `"image"` (default) or `"video"`. With no source registered for it the result is `[]`
   *  and a warning says why. */
  readonly media?: MediaType;
  /** Seconds, `media: "video"` only. Applied to the assembled results, so the bound holds
   *  whatever the provider filters natively; a hit with no recorded duration is dropped
   *  (it cannot be shown to meet the bound). With bounds a search can return fewer than `n`. */
  readonly minDuration?: number;
  readonly maxDuration?: number;
  /** The transport seam (default `globalThis.fetch`). */
  readonly fetch?: typeof globalThis.fetch;
  readonly signal?: AbortSignal;
  /** Sent as `Api-User-Agent`; Wikimedia etiquette asks for a descriptive one. */
  readonly userAgent?: string;
}

/** Search for up to `n` images (or videos) per source. Per-source lists are concatenated in
 *  source order (up to `n × sources`); the licence gate and the duration bounds are applied
 *  over the whole. */
export function search(query: string, opts: SearchOptions & { media: 'video' }): Promise<VideoResult[]>;
export function search(query: string, opts?: SearchOptions & { media?: 'image' }): Promise<ImageResult[]>;
export function search(query: string, opts?: SearchOptions): Promise<MediaResult[]>;
export async function search(query: string, opts: SearchOptions = {}): Promise<MediaResult[]> {
  if (!query || typeof query !== 'string') throw new Error('query must be a non-empty string');
  const n = opts.n ?? CONSTANTS.defaults.n;
  if (!(n > 0)) throw new Error(`n must be a positive integer, got ${n}`);
  const media = opts.media ?? 'image';
  if (media !== 'image' && media !== 'video') throw new Error(`media must be one of image, video, got ${JSON.stringify(media)}`);
  const bounds = { minDuration: opts.minDuration ?? undefined, maxDuration: opts.maxDuration ?? undefined } as const;
  for (const [label, b] of Object.entries(bounds)) {
    if (b !== undefined && !(typeof b === 'number' && Number.isFinite(b) && b >= 0)) {
      throw new Error(`${label} must be a finite number of seconds >= 0, got ${String(b)}`);
    }
  }
  if (media !== 'video' && (bounds.minDuration !== undefined || bounds.maxDuration !== undefined)) {
    throw new Error("minDuration/maxDuration need media: 'video'");
  }
  if (bounds.minDuration !== undefined && bounds.maxDuration !== undefined && bounds.minDuration > bounds.maxDuration) {
    throw new Error(`minDuration (${bounds.minDuration}) is above maxDuration (${bounds.maxDuration})`);
  }
  const refused = checkedConditions(opts.licenseRefuse ?? []); // before anything is fetched
  const names = resolveSourceNames(opts.source, media);
  if (names.length === 0) {
    console.warn(
      `no ${media} source is registered, so there is nothing to search; register one (a RetrievalSource whose info.media_type is ${JSON.stringify(media)}).`,
    );
    return [];
  }
  const canonical = {
    orientation: opts.orientation ?? null,
    size: opts.size ?? null,
    safe: opts.safe ?? true,
    license_type: opts.licenseType ?? null,
    color: opts.color ?? null,
    content_type: opts.contentType ?? null,
  };
  const perSource = await Promise.all(
    names.map((name) =>
      searchSource(getSource(name), query, {
        n,
        canonical,
        apiKey: opts.credentials?.[name] ?? null,
        auth: opts.auth,
        nativeParams: opts.providerParams?.[name] ?? null,
        fetch: opts.fetch,
        signal: opts.signal,
        userAgent: opts.userAgent,
      }),
    ),
  );
  let results = perSource.flat();
  // Python truthiness: `false`, and an EMPTY allowlist, mean no gate at all.
  const allow = opts.licenseAllow === true ? null : opts.licenseAllow ? [...opts.licenseAllow] : undefined;
  if (opts.licenseAllow === true || (allow && allow.length > 0)) {
    results = licenseAllowlist(results, { allow });
  }
  results = withoutConditions(results, refused);
  // duration bounds: a view over the assembled results, like the licence gate
  if (bounds.minDuration !== undefined || bounds.maxDuration !== undefined) {
    results = results.filter((r) => withinDuration(r, bounds.minDuration, bounds.maxDuration));
  }
  return results;
}

/** Options of `resolve`: where the key and the transport come from, as for `search`. */
export type ResolveOptions = Pick<SearchOptions, 'credentials' | 'auth' | 'fetch' | 'signal' | 'userAgent'> & {
  /** The source to ask; default: the one named by `result.provider`. */
  readonly source?: string;
};

/** Complete a shortlisted `result` through its source's `resolve` hook: for what a second call
 *  provides (renditions, a duration). Ask it for the items a caller shortlisted, not for every
 *  hit. A source with nothing to add returns the result as it is. */
export async function resolve<T extends MediaResult>(result: T, opts: ResolveOptions = {}): Promise<T> {
  const name = opts.source ?? result.provider;
  return (await resolveResult(getSource(name), result, {
    apiKey: opts.credentials?.[name] ?? null,
    auth: opts.auth,
    fetch: opts.fetch,
    signal: opts.signal,
    userAgent: opts.userAgent,
  })) as T;
}

/** Whether `duration_s` lies in `[lo, hi]` (either bound may be absent); no duration is out. */
function withinDuration(result: MediaResult, lo?: number, hi?: number): boolean {
  const d = 'duration_s' in result ? result.duration_s : null;
  if (d === null || d === undefined) return false;
  return !((lo !== undefined && d < lo) || (hi !== undefined && d > hi));
}

function resolveSourceNames(source: SearchOptions['source'], media: MediaType): string[] {
  if (source === undefined || source === null) return defaultSources(media);
  const names = typeof source === 'string' ? [source] : [...source];
  if (names.length === 0) throw new Error('source list is empty; pass at least one source name');
  for (const name of names) {
    const served = getSource(name).record.info.media_type;
    if (served !== media) throw new Error(`source ${JSON.stringify(name)} serves ${served}, not ${media}: pass media: ${JSON.stringify(served)}`);
  }
  return names;
}
