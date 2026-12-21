/**
 * The video sources: Pexels Videos (key), Europeana (key) and Wikimedia Commons video (no key).
 * Twins of `PexelsVideoSource`, `EuropeanaVideoSource` and `WikimediaVideoSource`; pinned by
 * `schema/fixtures/{pexels_video,europeana_video,wikimedia_video}.expected.json`.
 */

import {
  CC_CODES,
  displayLicense,
  licenseFromUrl,
  licenseJurisdiction,
  normalizeLicense,
} from '../licensing';
import { CONSTANTS } from '../generated/constants';
import { type Json, type MediaResult, defineSource, makeVideoResult, required } from '../source';
import type { VideoResult } from '../generated/video-result';
import { mediaFields, queryShape } from './wikimedia';

type Rendition = VideoResult['renditions'][number];

const DECIMAL = /^\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s*$/;

/** Python's `float(x)` for what JSON carries: a number, or a decimal string (`""` and `"0x10"`
 *  raise there, as here). */
function pyFloat(value: unknown): number {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string' && DECIMAL.test(value)) return Number(value);
  throw new Error(`could not convert ${JSON.stringify(value)} to float`);
}

/** `float(x)` where a failure means "no value" (`_float`). */
function toFloat(value: unknown): number | null {
  try {
    return value === null || value === undefined ? null : pyFloat(value);
  } catch {
    return null;
  }
}
const toInt = (value: unknown): number | null => {
  const n = toFloat(value);
  return n === null ? null : Math.trunc(n);
};

const asJsonList = (value: unknown): Json[] => (Array.isArray(value) ? (value as Json[]) : []);

// --- Pexels Videos ---------------------------------------------------------------------------

const PEXELS_LICENSE = 'Pexels License';
const PEXELS_LICENSE_URL = 'https://www.pexels.com/license/';

function pexelsRendition(file: Json): Rendition {
  return {
    url: file.link as string,
    mime_type: (file.file_type as string | null | undefined) ?? null,
    video_codec: null,
    width: (file.width as number | null | undefined) ?? null,
    height: (file.height as number | null | undefined) ?? null,
    fps: (file.fps as number | null | undefined) ?? null,
    size_bytes: null,
    quality_label: (file.quality as string | null | undefined) ?? null,
    expires_at: null,
  };
}

export const pexelsVideo = defineSource('pexels_video', {
  paramMap: {
    orientation: { name: 'orientation', choices: ['landscape', 'portrait', 'square'] },
    // large = 4K, medium = Full HD, small = HD (Pexels' own meaning)
    size: { name: 'size', choices: ['large', 'medium', 'small'] },
    safe: null,
    license_type: null,
    color: null, // not a video filter
    content_type: null,
  },
  items: (response) => asJsonList(response.videos),
  normalize(item, query) {
    const files = asJsonList(item.video_files).filter((f) => f.link);
    const renditions = files.filter((f) => String(f.file_type ?? '').startsWith('video/')).map(pexelsRendition);
    // the best progressive file: the widest (first on a tie, as Python's `max`); none falls back to the page
    let best: Rendition | null = null;
    for (const r of renditions) if (best === null || (r.width ?? 0) > (best.width ?? 0)) best = r;
    const user = (item.user as Json | undefined) ?? {};
    const author = (user.name as string | undefined) || null;
    const image = (item.image as string | null | undefined) ?? null;
    return makeVideoResult({
      provider: 'pexels_video',
      id: String(required(item, 'id')),
      url: (best ? best.url : (item.url as string | undefined)) as string,
      thumbnail_url: image,
      width: (item.width as number | null | undefined) ?? null,
      height: (item.height as number | null | undefined) ?? null,
      duration_s: item.duration !== undefined && item.duration !== null ? pyFloat(item.duration) : null,
      fps: best ? best.fps : null,
      renditions,
      poster_url: image,
      preview_frames: asJsonList(item.video_pictures)
        .filter((p) => p.picture)
        .map((p) => p.picture as string),
      license: PEXELS_LICENSE,
      license_url: PEXELS_LICENSE_URL,
      attribution: author ? `Video by ${author} on Pexels` : 'Video from Pexels',
      source_page_url: (item.url as string | null | undefined) ?? null,
      author,
      author_url: (user.url as string | undefined) || null,
      cacheable: true, // Pexels License permits caching for display
      query,
      raw: { ...item },
    });
  },
});

// --- Europeana --------------------------------------------------------------------------------

const RECORD_ENDPOINT = 'https://api.europeana.eu/record/v2';
/** `/<dataset>/<local id>`: what may be put in the record URL (never a path of its own). */
const RECORD_ID_RE = /^\/[\w-]+\/[\w.-]+$/;
/** Fields of a search hit that carry the API key (`link` is `...json?wskey=KEY`). */
const KEYED_FIELDS = new Set(['link', 'apikey', 'wskey']);

/** Europeana wraps most fields in a list: its first non-empty string. */
function first(value: unknown): string | null {
  let v = value;
  if (Array.isArray(v)) v = v.find((x) => x) ?? null;
  return v ? String(v) : null;
}

/** `CC BY 3.0` and, for a ported licence, its country: `CC BY 3.0 DE`. */
function licenceCredit(rights: string | null): string | null {
  const name = displayLicense(rights);
  const port = licenseJurisdiction(rights);
  return name && port ? `${name} ${port}` : name;
}

/** Whether `url` is not a media file: unlisted, or listed with a non-video type. A listed
 *  resource with no type at all is unknown, not a page: the hit's own url stays. */
function isPlayerPage(resources: Json[], url: string): boolean {
  const own = resources.find((w) => w.about === url);
  if (!own) return true;
  const mime = String(own.ebucoreHasMimeType ?? '');
  return mime !== '' && !mime.startsWith('video/');
}

/** The listed video file with the most pixels, then bytes (first wins a tie). */
function bestFile(video: Json[]): Json | null {
  let best: Json | null = null;
  let bestKey: [number, number] = [-1, -1];
  for (const w of video) {
    if (!w.about) continue;
    const key: [number, number] = [(toInt(w.ebucoreWidth) ?? 0) * (toInt(w.ebucoreHeight) ?? 0), toInt(w.ebucoreFileByteSize) ?? 0];
    if (key[0] > bestKey[0] || (key[0] === bestKey[0] && key[1] > bestKey[1])) {
      best = w;
      bestKey = key;
    }
  }
  return best;
}

function europeanaAttribution(
  creator: string | null,
  title: string | null,
  provider: string | null,
  rights: string | null,
): string {
  const credit = [creator, title ? `\u201c${title}\u201d` : null, licenceCredit(rights)].filter(Boolean).join(' / ');
  const where = provider ? `${provider} via Europeana` : 'via Europeana';
  return credit ? `${credit}, ${where}` : where;
}

function europeanaRendition(w: Json): Rendition {
  return {
    url: w.about as string,
    mime_type: (w.ebucoreHasMimeType as string | null | undefined) ?? null,
    video_codec: (w.edmCodecName as string | null | undefined) ?? null,
    width: toInt(w.ebucoreWidth),
    height: toInt(w.ebucoreHeight),
    fps: toFloat(w.ebucoreFrameRate),
    size_bytes: toInt(w.ebucoreFileByteSize),
    quality_label: null,
    expires_at: null,
  };
}

/** How much each Creative Commons code restricts reuse (higher is stricter); a rights
 *  statement, or no licence at all, is stricter than any of them. */
const STRICTNESS: Record<string, number> = { cc0: 0, pdm: 0, by: 1, 'by-sa': 2, 'by-nd': 3, 'by-nc': 3, 'by-nc-sa': 4, 'by-nc-nd': 5 };
const UNKNOWN_STRICTNESS = 9;
function strictness(rights: string | null): number {
  if (!rights) return UNKNOWN_STRICTNESS;
  return STRICTNESS[normalizeLicense(licenseFromUrl(rights) ?? rights) ?? ''] ?? UNKNOWN_STRICTNESS;
}

/** The licence fields of a hit under `rights` (a CC or rightsstatements.org URI). */
function rightsFields(rights: string, result: MediaResult): Partial<VideoResult> {
  const license = licenseFromUrl(rights);
  const raw = (result.raw ?? {}) as Json;
  return {
    license: license || rights,
    license_url: rights,
    cacheable: CC_CODES.has(normalizeLicense(license || rights) ?? ''),
    attribution: europeanaAttribution(result.author ?? null, result.title ?? null, first(raw.dataProvider), rights),
  };
}

/** A web resource may carry its own rights, which override the record's: one that says
 *  something else is not offered under the hit's. */
function sameRights(webResource: Json, result: MediaResult): boolean {
  const own = first(webResource.webResourceEdmRights);
  if (!own) return true;
  const theirs = result.license_url && (licenseFromUrl(result.license_url) ?? result.license_url);
  return normalizeLicense(licenseFromUrl(own) ?? own) === normalizeLicense(theirs || null);
}

export const europeanaVideo = defineSource('europeana_video', {
  paramMap: {},
  // Cursor paging (`start` + `rows` cannot pass 1000 records): the first page opens the cursor
  // with `*`, every later one sends the previous `nextCursor` (see `nextPageParams`).
  pageParams: (page, perPage) => ({ rows: perPage, ...(page === 1 ? { cursor: '*' } : {}) }),
  nextPageParams: (response) => (response.nextCursor ? { cursor: response.nextCursor } : null),
  items: (response) => asJsonList(response.items),
  normalize(item, query) {
    const rightsValues = [...new Set((Array.isArray(item.rights) ? (item.rights as string[]) : []).filter(Boolean))];
    // Two different rights on one record: which one governs is not ours to pick, so the
    // licence is unknown (it fails the gate) rather than the first listed.
    const rights = rightsValues.length === 1 ? rightsValues[0]! : null;
    const license = licenseFromUrl(rights);
    const creator = first(item.dcCreator);
    const provider = first(item.dataProvider);
    const shownBy = first(item.edmIsShownBy);
    if (!shownBy) throw new Error('no playable media');
    const preview = first(item.edmPreview);
    return makeVideoResult({
      provider: 'europeana_video',
      id: String(required(item, 'id')),
      url: shownBy,
      thumbnail_url: preview,
      poster_url: preview,
      title: first(item.title),
      description: first(item.dcDescription),
      license: license || rights,
      license_url: rights,
      attribution: europeanaAttribution(creator, first(item.title), provider, rights),
      source_page_url: first(item.edmIsShownAt) || (item.guid as string | undefined) || null,
      author: creator,
      // Only an open Creative Commons / public-domain licence may be downloaded;
      // a rights statement (in copyright, restricted, unknown) may not.
      cacheable: CC_CODES.has(normalizeLicense(license || rights) ?? ''),
      query,
      // `link` is the record's API url, with our `wskey` in it; `apikey` echoes it
      raw: Object.fromEntries(Object.entries(item).filter(([k]) => !KEYED_FIELDS.has(k))),
    });
  },
  async resolve(result, io) {
    if (!('media_type' in result) || result.media_type !== 'video') return result;
    if (result.provider !== 'europeana_video' || !RECORD_ID_RE.test(result.id)) return result;
    const record = await io.get(`${RECORD_ENDPOINT}${result.id}.json`);
    const resources = asJsonList((record.object as Json | undefined)?.aggregations).flatMap((agg) =>
      asJsonList(agg.webResources),
    );
    const video = resources.filter(
      (w) => String(w.ebucoreHasMimeType ?? '').startsWith('video/') && sameRights(w, result),
    );
    let shown = video.find((w) => w.about === result.url) ?? null;
    const update: Partial<VideoResult> = { renditions: video.filter((w) => w.about).map(europeanaRendition) };
    if (!shown && isPlayerPage(resources, result.url)) {
      // `edmIsShownBy` is sometimes a player page, not a media file: play the best file the
      // record lists (it is then the resource the hit plays)
      shown = bestFile(video);
      if (shown) update.url = shown.about as string;
    }
    // the resource the hit plays (after any player-page swap) may carry rights of its own:
    // when they are stricter than the record's, the hit carries them (a restricted file must
    // not keep an open licence); never when they are freer
    const played = shown ?? resources.find((w) => w.about === result.url) ?? null;
    const ownRights = played ? first(played.webResourceEdmRights) : null;
    if (ownRights && strictness(ownRights) > strictness(result.license_url ?? null)) {
      Object.assign(update, rightsFields(ownRights, result));
    }
    if (shown) {
      // only the resource the hit plays: another file's length is not its
      const ms = toFloat(shown.ebucoreDuration);
      update.duration_s = ms !== null ? ms / 1000 : null;
      update.width = toInt(shown.ebucoreWidth) || result.width;
      update.height = toInt(shown.ebucoreHeight) || result.height;
      update.fps = toFloat(shown.ebucoreFrameRate);
    }
    return { ...result, ...update };
  },
});

// --- Wikimedia Commons video -------------------------------------------------------------------

const CODECS_RE = /codecs="?([^"]*)"?/i;

/** The `codecs` list of a derivative's type (`vp9, opus`), or null. */
function wikimediaCodecs(d: Json): string | null {
  const type = String(d.type ?? '');
  const cut = type.indexOf(';');
  const found = cut < 0 ? null : CODECS_RE.exec(type.slice(cut + 1));
  return found ? found[1]! : null;
}

/** Whether a video has sound, from its renditions' codec lists: true when any names an audio
 *  codec, false when some are given and none does (a video-only transcode), null when none say.
 *  The twin of Python's `has_audio_from_codecs`; the codec table is the generated constant. */
export function hasAudioFromCodecs(codecLists: Iterable<string | null | undefined>): boolean | null {
  let seen = false;
  for (const codecs of codecLists) {
    const names = (codecs ?? '').split(',').map((c) => c.trim().toLowerCase()).filter(Boolean);
    if (names.length === 0) continue;
    seen = true;
    if (names.some((n) => CONSTANTS.audio_codec_prefixes.some((prefix) => n.startsWith(prefix)))) return true;
  }
  return seen ? false : null;
}

/** One `videoinfo` derivative: `type` is `video/webm; codecs="vp9, opus"`, split into the
 *  mime type and the video codec. */
function wikimediaRendition(d: Json): Rendition {
  const type = String(d.type ?? '');
  const cut = type.indexOf(';');
  const mime = (cut < 0 ? type : type.slice(0, cut)).trim();
  const params = cut < 0 ? '' : type.slice(cut + 1);
  const codecs = CODECS_RE.exec(params);
  const videoCodec = codecs ? codecs[1]!.split(',')[0]!.trim() : null;
  return {
    url: d.src as string,
    mime_type: mime || null,
    video_codec: videoCodec || null,
    width: (d.width as number | null | undefined) ?? null,
    height: (d.height as number | null | undefined) ?? null,
    fps: null,
    size_bytes: null,
    quality_label: ((d.shorttitle as string | undefined) || (d.transcodekey as string | undefined)) ?? null,
    expires_at: null,
  };
}

export const wikimediaVideo = defineSource('wikimedia_video', {
  paramMap: {},
  pageParams: (page, perPage) => ({ gsrlimit: perPage, gsroffset: (page - 1) * perPage }),
  queryParams: (query, page, perPage) => queryShape(query, page, perPage, 'video'),
  items(response) {
    const pages = ((response.query as Json | undefined)?.pages as Json[] | Record<string, Json> | undefined) ?? [];
    const items = Array.isArray(pages) ? pages : Object.values(pages);
    return items.sort((a, b) => ((a.index as number | undefined) ?? 0) - ((b.index as number | undefined) ?? 0));
  },
  normalize(item, query) {
    const info = ((item.imageinfo as Json[] | undefined) ?? [{}])[0] ?? {};
    const mediatype = String(info.mediatype ?? '').toUpperCase();
    // Commons' own classification wins (an audio-only .webm is AUDIO)
    const isVideo = mediatype ? mediatype === 'VIDEO' : String(info.mime ?? '').startsWith('video/');
    if (!isVideo) throw new Error('not a video file');
    const derivatives = asJsonList(((item.videoinfo as Json[] | undefined) ?? [{}])[0]?.derivatives);
    const duration = info.duration;
    return makeVideoResult({
      ...mediaFields(item, query),
      provider: 'wikimedia_video',
      duration_s: duration !== undefined && duration !== null ? pyFloat(duration) : null,
      poster_url: (info.thumburl as string | null | undefined) ?? null,
      has_audio: hasAudioFromCodecs(derivatives.map(wikimediaCodecs)),
      renditions: derivatives
        // playable video only (not a playlist), and not the original again
        .filter((d) => d.src && d.src !== info.url && String(d.type ?? '').startsWith('video/'))
        .map(wikimediaRendition),
    });
  },
});
