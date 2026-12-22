/**
 * Wikimedia Commons (no key): 140M+ free media files with deep per-file metadata.
 * Twin of `illustration/providers/wikimedia.py`; pinned by `schema/fixtures/wikimedia.expected.json`.
 *
 * Quirks carried over: `query.pages` (a list under formatversion 2) is sorted by search `index`;
 * pagination is offset-based (`gsroffset`); a `Category:…` query routes to the category-members
 * generator and a `File:…` query to an exact-title lookup (which *drops* `generator`, expressed
 * as a `null` value the request builder removes); the `Artist` field is HTML; non-images in the
 * File namespace are dropped by MIME during normalisation.
 */

import { decodeHTML } from 'entities';

import { type Json, type PagePosition, defineSource, makeResult, required, sourceRecord } from '../source';
import { CONSTANTS } from '../generated/constants';
import { attributionNamesLicense, licenseConditions } from '../licensing';

const TAG_RE = /<[^>]+>/g;
const HREF_RE = /href=["']([^"']+)["']/i;
const CATEGORY_PREFIX = 'category:';

// What Commons takes for a space in a title (MediaWiki's own list, and line breaks).
const TITLE_SPACE = '[ _\\t\\r\\n\\u00a0\\u1680\\u180e\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]';
const TITLE_SPACES_RE = new RegExp(`${TITLE_SPACE}+`, 'g');
const FILE_QUERY_RE = new RegExp(`^${TITLE_SPACE}*file:`, 'i');
// The namespace before a title, spelled any way Commons reads it (`Image:` is its old name).
const FILE_NAMESPACE_RE = new RegExp(`^${TITLE_SPACE}*(?:file|image)${TITLE_SPACE}*:`, 'i');

function isFileTitle(query: string): boolean {
  return FILE_QUERY_RE.test(query);
}

function isCategory(query: string): boolean {
  return query.trim().toLowerCase().startsWith(CATEGORY_PREFIX);
}

function categoryTitle(query: string): string {
  return `Category:${query.trim().slice(CATEGORY_PREFIX.length).trim()}`;
}

/** The name in a `File:` title, with its spaces as Commons writes them (`_file_name`). */
function fileName(title: string): string {
  return title.replace(FILE_NAMESPACE_RE, '').replace(TITLE_SPACES_RE, ' ').replace(/^ | $/g, '');
}

/** Two names with one key are one file: Commons capitalises the first letter. Only for telling
 *  repeats apart, never sent: Commons leaves some letters as they are (`_same_file_key`). */
function sameFileKey(name: string): string {
  const composed = name.normalize('NFC');
  const letter = [...composed][0] ?? '';
  const capital = letter.toUpperCase();
  return [...capital].length === 1 ? capital + composed.slice(letter.length) : composed;
}

/** The distinct titles a `File:a|File:b` query names, in order (`_file_titles`). */
function fileTitles(query: string): string[] {
  const names = new Map<string, string>();
  for (const name of query.split('|').map(fileName)) {
    const key = sameFileKey(name);
    if (name && !names.has(key)) names.set(key, name);
  }
  return [...names.values()].map((name) => `File:${name}`);
}

/** How many titles a lookup sends: as many as a request can hold, whatever was asked for,
 *  because any of them may be missing. */
const titlesPerPage = (mode: 'image' | 'video') =>
  sourceRecord(mode === 'video' ? 'wikimedia_video' : 'wikimedia').max_per_page;

/** What the next page of a category needs: the response names it (`_next_page_params`). */
function nextMembers(response: Json): Record<string, unknown> {
  const following = (response.continue as Json | undefined)?.gcmcontinue;
  return following ? { gcmcontinue: following } : {};
}

/** Whether this page ends the results (`_is_last_page`): a page of titles is short when Commons
 *  merges two of them, and only the response says whether a category has more. */
export function isLastPage(query: string, response: Json, at: PagePosition, mode: 'image' | 'video'): boolean {
  if (isFileTitle(query)) return at.page * titlesPerPage(mode) >= fileTitles(query).length;
  if (isCategory(query) && mode === 'image') return !('gcmcontinue' in nextMembers(response));
  return at.nItems < at.perPage;
}

function stripHtml(value: string | null | undefined): string | null {
  if (!value) return null;
  const text = decodeHTML(value.replace(TAG_RE, '')).trim();
  return text || null;
}

function firstHref(value: string | null | undefined): string | null {
  if (!value) return null;
  const m = HREF_RE.exec(value);
  if (!m) return null;
  const url = m[1]!;
  return url.startsWith('//') ? `https:${url}` : url;
}

function buildAttribution(author: string | null, licenseShort: string | null): string | null {
  if (author && licenseShort) return `${author} / ${licenseShort}, via Wikimedia Commons`;
  if (author) return `${author}, via Wikimedia Commons`;
  if (licenseShort) return `${licenseShort}, via Wikimedia Commons`;
  return null;
}

const VIA_COMMONS_RE = /[\s,;/\u2014\u2013-]*(?<![\p{L}\p{N}_])via\s+wikimedia(?:\s+commons)?[\s.,;]*$/iu;
const TRAILING_PUNCT_RE = /[ ,;/\u2014\u2013-]+$/;

/** Equal once case and surrounding whitespace/punctuation are ignored (`_same_text`). */
function sameText(a: string, b: string): boolean {
  const norm = (x: string) =>
    // `toUpperCase().toLowerCase()` approximates Python's `casefold()` ("Weiß" == "WEISS")
    x.normalize('NFC').split(/\s+/).filter(Boolean).join(' ').replace(/^[ .,;]+|[ .,;]+$/g, '').toUpperCase().toLowerCase();
  return norm(a) === norm(b);
}

/**
 * The credit sentence, always naming the licence when one is known (`_attribution`): the
 * uploader's own wording kept verbatim as a prefix, the licence appended when that wording
 * does not identify it (CC BY / BY-SA require it), a bare author or "via Wikimedia Commons"
 * replaced by the composed author + licence credit.
 */
export function wikimediaAttribution(
  raw: string | null,
  author: string | null,
  licenseShort: string | null,
  opts: { license: string | null; licenseUrl: string | null },
): string | null {
  const stem = (raw ?? '').replace(VIA_COMMONS_RE, '').replace(TRAILING_PUNCT_RE, '');
  if (!stem || (author && raw !== null && sameText(raw, author))) return buildAttribution(author, licenseShort);
  if (!licenseShort || attributionNamesLicense(raw, opts.license || licenseShort, { licenseUrl: opts.licenseUrl })) return raw;
  return `${stem} / ${licenseShort}, via Wikimedia Commons`;
}

const COMMONS_RESTRICTIONS: Readonly<Record<string, string>> = CONSTANTS.commons_restrictions;

/** The licence's conditions and those of the file's own `Restrictions` (a `|` list), or `null`
 *  when either is not known (`_conditions`). */
export function commonsConditions(license: string | null, restrictions: unknown): string[] | null {
  const conditions = licenseConditions(license);
  if (restrictions != null && typeof restrictions !== 'string') return null;
  const named = ((restrictions as string) || '').split('|').map((r) => r.trim().toLowerCase()).filter(Boolean);
  if (conditions === null || !named.every((r) => Object.hasOwn(COMMONS_RESTRICTIONS, r))) return null;
  return [...new Set([...conditions, ...named.map((r) => COMMONS_RESTRICTIONS[r]!)])];
}

/** The fields every Commons file carries, image or video (`_media_fields`): one extmetadata reading. */
export function mediaFields(item: Json, query: string) {
  const info = ((item.imageinfo as Json[] | undefined) ?? [{}])[0] ?? {};
  const em = (info.extmetadata as Record<string, Json> | undefined) ?? {};
  const emValue = (key: string): string | null => {
    const v = em[key];
    return typeof v === 'object' && v !== null && typeof v.value === 'string' ? v.value : null;
  };
  const artistHtml = emValue('Artist');
  let title = (item.title as string | undefined) ?? '';
  if (title.startsWith('File:')) title = title.slice('File:'.length);
  const licenseShort = emValue('LicenseShortName');
  return {
    provider: undefined as unknown as string, // set by the caller
    id: String(required(item, 'pageid')),
    url: String(required(info, 'url')),
    thumbnail_url: (info.thumburl as string | null | undefined) ?? null,
    width: (info.width as number | null | undefined) ?? null,
    height: (info.height as number | null | undefined) ?? null,
    title: title || null,
    description: stripHtml(emValue('ImageDescription')),
    tags: [] as string[], // Commons categories are noisy/HTML; omitted at this layer
    license: emValue('License') || licenseShort,
    license_url: emValue('LicenseUrl'),
    license_conditions: commonsConditions(emValue('License') || licenseShort, em.Restrictions?.value),
    attribution: wikimediaAttribution(
      stripHtml(emValue('Attribution')),
      stripHtml(artistHtml),
      licenseShort || emValue('License') || emValue('LicenseUrl'),
      { license: emValue('License') || licenseShort, licenseUrl: emValue('LicenseUrl') },
    ),
    source_page_url: (info.descriptionurl as string | null | undefined) ?? null,
    author: stripHtml(artistHtml),
    author_url: firstHref(artistHtml),
    cacheable: true, // free content; preserve attribution (gate per-file licence)
    avg_color: null,
    query,
    raw: { ...item },
  };
}

/** Shared by the image and the video source: the items of a (list or pageid-keyed) response. */
function pageItems(response: Json): Json[] {
  const pages = ((response.query as Json | undefined)?.pages as Json[] | Record<string, Json> | undefined) ?? [];
  // A list under formatversion 2 (API order, which a pageid-keyed dict would lose at
  // JSON.parse); sort by search `index` for relevance, stable for category members.
  const items = Array.isArray(pages) ? pages : Object.values(pages);
  return items.sort((a, b) => ((a.index as number | undefined) ?? 0) - ((b.index as number | undefined) ?? 0));
}

/** The query shape: a `File:` lookup, a `Category:` generator, or a text search. */
export function queryShape(query: string, page: number, perPage: number, mode: 'image' | 'video') {
  if (isFileTitle(query)) {
    const titles = fileTitles(query);
    const size = titlesPerPage(mode);
    const most = CONSTANTS.defaults.max_pages * size;
    if (titles.length > most) throw new Error(`${titles.length} titles in one lookup: ask for at most ${most} at a time`);
    return {
      generator: null, // removed by the request builder; this is a direct lookup
      titles: titles.slice((page - 1) * size, page * size).join('|'),
    };
  }
  const paging = { gsrlimit: perPage, gsroffset: (page - 1) * perPage };
  if (!isCategory(query)) {
    const text = mode === 'video' ? `${query} ${VIDEO_FILTER}` : query;
    return { gsrsearch: text, ...paging };
  }
  if (mode === 'video') {
    // The category-members generator cannot filter by file type: search inside the category.
    const title = categoryTitle(query).slice('Category:'.length);
    return { gsrsearch: `incategory:"${title}" ${VIDEO_FILTER}`, ...paging };
  }
  return { generator: 'categorymembers', gcmtitle: categoryTitle(query), gcmtype: 'file', gcmlimit: perPage };
}

const VIDEO_FILTER = 'filetype:video';

export const wikimedia = defineSource('wikimedia', {
  paramMap: {}, // Commons exposes no canonical search-time filters here
  pageParams(page, perPage) {
    return { gsrlimit: perPage, gsroffset: (page - 1) * perPage };
  },
  queryParams: (query, page, perPage) => queryShape(query, page, perPage, 'image'),
  nextPageParams: nextMembers,
  isLastPage: (query, response, at) => isLastPage(query, response, at, 'image'),
  items: pageItems,
  normalize(item, query) {
    const info = ((item.imageinfo as Json[] | undefined) ?? [{}])[0] ?? {};
    if (!String(info.mime ?? '').startsWith('image/')) throw new Error('not an image file');
    return makeResult({ ...mediaFields(item, query), provider: 'wikimedia' });
  },
});
