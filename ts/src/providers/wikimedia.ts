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

import { type Json, defineSource, makeResult, required, sourceRecord } from '../source';
import { CONSTANTS } from '../generated/constants';
import { attributionNamesLicense, licenseConditions } from '../licensing';

const TAG_RE = /<[^>]+>/g;
const HREF_RE = /href=["']([^"']+)["']/i;
const CATEGORY_PREFIX = 'category:';
const FILE_PREFIX = 'file:';

function isFileTitle(query: string): boolean {
  return query.trim().toLowerCase().startsWith(FILE_PREFIX);
}

function isCategory(query: string): boolean {
  return query.trim().toLowerCase().startsWith(CATEGORY_PREFIX);
}

function categoryTitle(query: string): string {
  return `Category:${query.trim().slice(CATEGORY_PREFIX.length).trim()}`;
}

/** The canonical `File:Name` title, as Commons writes it: an underscore is a space, a run of
 *  spaces is one, and the first letter is a capital (`_file_title`). */
function fileTitle(title: string): string {
  const trimmed = title.trim();
  const bare = isFileTitle(trimmed) ? trimmed.slice(FILE_PREFIX.length) : trimmed;
  const name = bare.replaceAll('_', ' ').split(/\s+/).filter(Boolean).join(' ');
  const letter = [...name][0] ?? '';
  const capital = letter.toUpperCase();
  return `File:${[...capital].length === 1 ? capital + name.slice(letter.length) : name}`;
}

/** The distinct titles a `File:a|File:b` query names, in order (`_file_titles`). */
function fileTitles(query: string): string[] {
  return [...new Set(query.split('|').filter((part) => part.trim()).map(fileTitle))];
}

/** How many titles a lookup sends: as many as a request can hold, whatever was asked for,
 *  because any of them may be missing. */
const titlesPerPage = (mode: 'image' | 'video') =>
  sourceRecord(mode === 'video' ? 'wikimedia_video' : 'wikimedia').max_per_page;

/** Whether `page` ends the results (`_is_last_page`): a page of titles is short when Commons
 *  merges two of them, and category members are asked for once. */
export function isLastPage(query: string, page: number, nItems: number, perPage: number, mode: 'image' | 'video'): boolean {
  if (isFileTitle(query)) return page * titlesPerPage(mode) >= fileTitles(query).length;
  if (isCategory(query) && mode === 'image') return true;
  return nItems < perPage;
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
    return {
      generator: null, // removed by the request builder; this is a direct lookup
      titles: fileTitles(query).slice((page - 1) * titlesPerPage(mode), page * titlesPerPage(mode)).join('|'),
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
  isLastPage: (query, page, nItems, perPage) => isLastPage(query, page, nItems, perPage, 'image'),
  items: pageItems,
  normalize(item, query) {
    const info = ((item.imageinfo as Json[] | undefined) ?? [{}])[0] ?? {};
    if (!String(info.mime ?? '').startsWith('image/')) throw new Error('not an image file');
    return makeResult({ ...mediaFields(item, query), provider: 'wikimedia' });
  },
});
