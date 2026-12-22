/**
 * A source = its declared record (generated) + its coded hooks (a provider module),
 * and the one search template every source runs through — the TS twin of
 * `illustration.base.RetrievalSource`.
 *
 * `searchSource` is the template method: it enforces the credential check,
 * canonical→native translation, pagination capped by `max_pages`, and per-item
 * normalisation that *skips* a malformed item rather than failing the search.
 * Provider modules supply hooks; they never re-implement the template.
 *
 * Transport is one argument, `fetch` (default `globalThis.fetch`). A server relay
 * is a `fetch` that rewrites the URL; nothing else changes.
 */

import { MissingCredentialError, ProviderError, RateLimitError } from './errors';
import { CONSTANTS } from './generated/constants';
import { type ImageResult, imageResultSchema } from './generated/image-result';
import { type VideoResult, videoResultSchema } from './generated/video-result';
import { SOURCE_RECORDS } from './generated/sources';
import { conditionsAfter, licenseConditions } from './licensing';
import type { SourceRecord } from './source-record';
import { type ParamMap, type ParamTranslator, makeParamTranslator } from './translation';

export type Json = Record<string, unknown>;

/** What a source returns: an image or a video hit (`media_type` tells which). */
export type MediaResult = ImageResult | VideoResult;

/** The transport a `resolve` hook may use: one GET, on the source's own host, with the key attached. */
export interface ResolveIo {
  get(url: string, params?: Readonly<Record<string, unknown>>): Promise<Json>;
  /** The caller's key for this source, or `null`. */
  readonly apiKey: string | null;
}

/** Where a search is: the 1-based page just read, how many items it held of `perPage` asked. */
export interface PagePosition {
  page: number;
  nItems: number;
  perPage: number;
}

/** The coded half of a source. */
export interface SourceHooks {
  /** Canonical→native spec; `coerce` functions live here because they cannot be data. */
  readonly paramMap: ParamMap;
  /** Extract the raw result items from a decoded response. */
  items(response: Json): Iterable<Json>;
  /** Map one raw item to an `ImageResult` (or a `VideoResult` for a video source). Throw to have the item skipped. */
  normalize(item: Json, query: string): MediaResult;
  /** Complete a shortlisted result with what takes a second call (a duration, renditions):
   *  `illustration.resolve`'s per-source hook. Absent = the hit already carries everything. */
  resolve?(result: MediaResult, io: ResolveIo): Promise<MediaResult>;
  /** Every param that depends on the query (the query itself and paging).
   *  Override when the request *shape* changes with the query (Wikimedia). */
  queryParams?(query: string, page: number, perPage: number): Record<string, unknown>;
  /** Native pagination params for a 1-based page. Override for offset models. */
  pageParams?(page: number, perPage: number): Record<string, unknown>;
  /** Native params the *next* page needs from this response, or `null` when it has none
   *  (cursor paging: Europeana's `nextCursor`). Absent = `{}`: nothing is carried. */
  nextPageParams?(response: Json): Record<string, unknown> | null;
  /** Whether the page just read ends the results. Absent = it does when it came back short. */
  isLastPage?(query: string, response: Json, at: PagePosition): boolean;
}

export interface RetrievalSource extends SourceHooks {
  readonly name: string;
  readonly record: SourceRecord;
  readonly translate: ParamTranslator;
  queryParams(query: string, page: number, perPage: number): Record<string, unknown>;
  pageParams(page: number, perPage: number): Record<string, unknown>;
  nextPageParams?(response: Json): Record<string, unknown> | null;
  isLastPage?(query: string, response: Json, at: PagePosition): boolean;
}

/** The generated record for `name`, or throw: a provider module cannot exist
 *  without its Python twin having been exported. */
export function sourceRecord(name: string): SourceRecord {
  const record = SOURCE_RECORDS.find((r) => r.name === name);
  if (!record) {
    throw new Error(
      `No exported record for source ${JSON.stringify(name)}: register it on the Python side and run \`illustration export-schema\`.`,
    );
  }
  return record;
}

/** Bind a provider module's hooks to its generated record. */
export function defineSource(name: string, hooks: SourceHooks): RetrievalSource {
  const record = sourceRecord(name);
  const pageParams =
    hooks.pageParams?.bind(hooks) ??
    ((page: number, perPage: number) => ({
      [record.page_param]: page,
      [record.per_page_param]: perPage,
    }));
  const queryParams =
    hooks.queryParams?.bind(hooks) ??
    ((query: string, page: number, perPage: number) => ({
      [record.query_param]: query,
      ...pageParams(page, perPage),
    }));
  return {
    ...hooks,
    name,
    record,
    translate: makeParamTranslator(hooks.paramMap),
    pageParams,
    queryParams,
  };
}

/** Python's `item["key"]`: the value, or throw so `safeNormalize` skips the item.
 *  `String(undefined)` would otherwise mint an id or url of `"undefined"`. */
export function required(item: Json, key: string): unknown {
  const value = item[key];
  if (value === undefined || value === null) throw new Error(`item has no ${key}`);
  return value;
}

/** Fill schema defaults and validate: what the Python side's `ImageResult(...)`
 *  constructor does. Undefined fields take their defaults (`null`, `[]`, `{}`). */
export function makeResult(fields: Partial<ImageResult> & Pick<ImageResult, 'provider' | 'id' | 'url'>): ImageResult {
  const defined: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(fields)) if (v !== undefined) defined[k] = v;
  if (!('license_conditions' in defined)) defined.license_conditions = licenseConditions(fields.license); // null: a provider's "not known"
  return imageResultSchema.parse(defined);
}

/** Fill schema defaults and validate a video hit: the `VideoResult(...)` constructor. */
export function makeVideoResult(
  fields: Partial<VideoResult> & Pick<VideoResult, 'provider' | 'id' | 'url'>,
): VideoResult {
  const defined: Record<string, unknown> = { media_type: 'video' };
  for (const [k, v] of Object.entries(fields)) if (v !== undefined) defined[k] = v;
  if (!('license_conditions' in defined)) defined.license_conditions = licenseConditions(fields.license); // null: a provider's "not known"
  return videoResultSchema.parse(defined);
}

export interface SearchSourceOptions {
  /** Results wanted (default `CONSTANTS.defaults.n`). */
  readonly n?: number;
  /** The caller's key for a keyed provider. */
  readonly apiKey?: string | null;
  /** Who supplies the credential. `'caller'` (default): a keyed provider needs `apiKey`
   *  here, and it is attached to the request. `'transport'`: the `fetch` you pass (a
   *  server relay) adds the key itself — no pre-flight check, nothing attached. */
  readonly auth?: 'caller' | 'transport';
  /** Provider-native params merged last, overriding translated ones (the escape hatch). */
  readonly nativeParams?: Readonly<Record<string, unknown>> | null;
  /** Canonical filters (`orientation`, `size`, `safe`, …), translated per source. */
  readonly canonical?: Readonly<Record<string, unknown>>;
  /** The transport seam. A relay is a `fetch` that rewrites the URL. */
  readonly fetch?: typeof globalThis.fetch;
  readonly signal?: AbortSignal;
  /**
   * Sent as `Api-User-Agent` (a browser cannot set `User-Agent`; Wikimedia honours this one),
   * and only to sources whose record sets `api_user_agent`: the header is non-simple, so a
   * browser preflights it, and Openverse and Pixabay refuse that preflight.
   */
  readonly userAgent?: string;
}

/** The per-page clamp: at least `min_per_page`, at most `max_per_page`, ideally `n`. */
export function perPageFor(record: SourceRecord, n: number): number {
  return Math.max(record.min_per_page, Math.min(n, record.max_per_page));
}

/** Search one source and return up to `n` normalised results. */
export async function searchSource(
  source: RetrievalSource,
  query: string,
  opts: SearchSourceOptions = {},
): Promise<MediaResult[]> {
  if (!query) throw new Error('query must be a non-empty string');
  const n = opts.n ?? CONSTANTS.defaults.n;
  const { record } = source;
  const apiKey = opts.auth === 'transport' ? null : (opts.apiKey ?? null);
  if (record.info.requires_key && !apiKey && opts.auth !== 'transport') {
    throw new MissingCredentialError(source.name, {
      envVar: record.env_var,
      consoleUrl: record.console_url,
    });
  }
  const { native } = source.translate(opts.canonical ?? {});
  Object.assign(native, opts.nativeParams ?? {});

  const results: MediaResult[] = [];
  const perPage = perPageFor(record, n);
  let page = 1;
  let carry: Record<string, unknown> = {};
  while (results.length < n && page <= CONSTANTS.defaults.max_pages) {
    const params = {
      ...record.fixed_params,
      ...native,
      ...source.queryParams(query, page, perPage),
      ...carry,
    };
    const response = await get(source, params, { ...opts, apiKey });
    const items = Array.from(source.items(response));
    if (items.length === 0) break;
    for (const item of items) {
      const normalized = safeNormalize(source, item, query);
      if (normalized !== null) {
        results.push(normalized);
        if (results.length >= n) break;
      }
    }
    const at = { page, nItems: items.length, perPage };
    if (source.isLastPage ? source.isLastPage(query, response, at) : at.nItems < at.perPage) break;
    const next = source.nextPageParams ? source.nextPageParams(response) : {};
    if (next === null) break; // the response names no next page
    carry = next;
    page += 1;
  }
  return results.slice(0, n);
}

/** Complete a shortlisted `result` through its source's `resolve` hook (`illustration.resolve`).
 *  A source with no hook, or a result from another provider, comes back as it is. A lookup
 *  URL on another host than the source's own is refused: the key rides on the request. */
export async function resolveResult(
  source: RetrievalSource,
  result: MediaResult,
  opts: Pick<SearchSourceOptions, 'apiKey' | 'auth' | 'fetch' | 'signal' | 'userAgent'> = {},
): Promise<MediaResult> {
  if (!source.resolve) return result;
  const apiKey = opts.auth === 'transport' ? null : (opts.apiKey ?? null);
  const io: ResolveIo = {
    apiKey,
    get(url, params = {}) {
      // a result the hook returns unchanged (not ours, a bad id) never needs the key
      if (source.record.info.requires_key && !apiKey && opts.auth !== 'transport') {
        throw new MissingCredentialError(source.name, {
          envVar: source.record.env_var,
          consoleUrl: source.record.console_url,
        });
      }
      const target = new URL(url);
      if (target.protocol !== 'https:' || target.host !== new URL(source.record.endpoint).host) {
        throw new ProviderError(source.name, `refusing a request to another host: ${url}`);
      }
      return get(source, params, { ...opts, apiKey }, url);
    },
  };
  const resolved = await source.resolve(result, io);
  if (resolved.license === result.license || resolved.license_conditions !== result.license_conditions) return resolved;
  // the hook found another licence and left the conditions of the old one
  return { ...resolved, license_conditions: conditionsAfter(result.license_conditions, result.license, resolved.license) };
}

function safeNormalize(source: RetrievalSource, item: Json, query: string): MediaResult | null {
  try {
    return source.normalize(item, query);
  } catch {
    return null; // one bad item must not sink the whole search
  }
}

/** Build the request URL: fixed + translated + query params, then the auth
 *  query param, with `null`/`undefined` values *removed* (a provider suppresses
 *  one of its own fixed params that way, as Wikimedia drops `generator`). */
export function requestUrl(
  source: RetrievalSource,
  params: Readonly<Record<string, unknown>>,
  apiKey: string | null,
  endpoint: string = source.record.endpoint,
): URL {
  const url = new URL(endpoint);
  const merged: Record<string, unknown> = { ...params };
  const { auth } = source.record;
  if (auth.kind === 'query' && apiKey && auth.name) {
    merged[auth.name] = (auth.format ?? '{key}').replace('{key}', apiKey);
  }
  for (const [key, value] of Object.entries(merged)) {
    if (value === null || value === undefined) continue;
    // a list is a repeated key, as `requests` sends it (Europeana's `qf`)
    if (Array.isArray(value)) for (const v of value) url.searchParams.append(key, String(v));
    else url.searchParams.set(key, String(value));
  }
  return url;
}

export function requestHeaders(source: RetrievalSource, apiKey: string | null, userAgent?: string): Headers {
  const headers = new Headers({ Accept: 'application/json' });
  const { auth, api_user_agent } = source.record;
  if (userAgent && api_user_agent) headers.set('Api-User-Agent', userAgent);
  if (auth.kind === 'header' && apiKey && auth.name) {
    headers.set(auth.name, (auth.format ?? '{key}').replace('{key}', apiKey));
  }
  return headers;
}

async function get(
  source: RetrievalSource,
  params: Readonly<Record<string, unknown>>,
  opts: SearchSourceOptions & { apiKey: string | null },
  endpoint?: string,
): Promise<Json> {
  const doFetch = opts.fetch ?? globalThis.fetch;
  let response: Response;
  try {
    response = await doFetch(requestUrl(source, params, opts.apiKey, endpoint), {
      method: 'GET',
      headers: requestHeaders(source, opts.apiKey, opts.userAgent),
      signal: opts.signal,
    });
  } catch (e) {
    // a transport error may quote the URL, and a key sent as a query param is in it
    throw new ProviderError(source.name, `request failed: ${redact(String((e as Error).message ?? e), opts.apiKey)}`);
  }
  const { status } = response;
  if (status === 429) throw new RateLimitError(source.name, 'rate limit exceeded', 429);
  if (status === 401 || status === 403) {
    throw new ProviderError(source.name, 'authentication failed (check API key)', status);
  }
  // an error body may echo the request, key included (Europeana's does)
  if (status >= 400) throw new ProviderError(source.name, await shortBody(response, opts.apiKey), status);
  let decoded: unknown;
  try {
    decoded = await response.json();
  } catch {
    throw new ProviderError(source.name, 'response was not valid JSON', status);
  }
  if (typeof decoded !== 'object' || decoded === null || Array.isArray(decoded)) {
    throw new ProviderError(source.name, `unexpected response type: ${Array.isArray(decoded) ? 'array' : typeof decoded}`, status);
  }
  return decoded as Json;
}

/** `text` with the key replaced by `***`. */
const redact = (text: string, secret: string | null): string => {
  if (!secret) return text;
  // as sent, and as a URL percent-encodes it (a key with `+`, `/` or `=`), longest first
  const forms = [
    ...new Set([
      secret,
      encodeURIComponent(secret),
      encodeURIComponent(secret).replace(/%20/g, '+'),
      new URLSearchParams({ k: secret }).toString().slice(2), // how `url.searchParams` sends it
    ]),
  ];
  // a server may echo the escapes in lower case
  for (const f of [...forms]) forms.push(f.replace(/%[0-9A-F]{2}/g, (m) => m.toLowerCase()));
  return forms.sort((a, b) => b.length - a.length).reduce((t, f) => t.split(f).join('***'), text);
};

/** The start of an error body, the key redacted first (a key cut at the limit would leave its head in clear). */
async function shortBody(response: Response, secret: string | null): Promise<string> {
  try {
    const text = redact(await response.text(), secret).trim();
    return text.length > 200 ? `${text.slice(0, 200)}…` : text || `HTTP ${response.status}`;
  } catch {
    return `HTTP ${response.status}`;
  }
}
