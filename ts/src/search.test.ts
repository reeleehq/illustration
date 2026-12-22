// The façade and the search template against a fake fetch: no test ever hits the network.

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

import { MissingCredentialError, ProviderError, RateLimitError } from './errors';
import { RIGHTS_FIELDS, licenseAllowlist, resolve as resolveHit, search, withoutConditions, type VideoResult } from './index';
import { getSource } from './registry';
import { commonsConditions } from './providers/wikimedia';
import { requestHeaders, requestUrl, searchSource } from './source';

const FIXTURES = resolve(__dirname, '../../schema/fixtures');
const payload = (name: string) =>
  JSON.parse(readFileSync(resolve(FIXTURES, `${name}.payload.json`), 'utf8')) as Record<string, unknown>;

/** A fetch that answers every request with `body` and records what it was asked. */
function fakeFetch(body: unknown, status = 200) {
  const calls: { url: URL; headers: Headers }[] = [];
  const fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ url: new URL(String(input)), headers: new Headers(init?.headers) });
    return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
  }) as typeof globalThis.fetch;
  return { fetch, calls };
}

describe('search', () => {
  it('defaults to openverse, no key, and returns full ImageResults', async () => {
    const { fetch, calls } = fakeFetch(payload('openverse'));
    const hits = await search('stormy harbour', { fetch });
    expect(hits).toHaveLength(2);
    expect(hits[0]!.provider).toBe('openverse');
    for (const field of RIGHTS_FIELDS) expect(hits[0]).toHaveProperty(field);
    expect(calls[0]!.url.origin + calls[0]!.url.pathname).toBe('https://api.openverse.org/v1/images/');
    expect(calls[0]!.url.searchParams.get('q')).toBe('stormy harbour');
    expect(calls[0]!.url.searchParams.get('mature')).toBe('false'); // safe=true by default
  });

  it('slices to n and stops paging on a short page', async () => {
    const { fetch, calls } = fakeFetch(payload('openverse'));
    const hits = await search('harbour', { n: 1, fetch });
    expect(hits).toHaveLength(1);
    expect(calls).toHaveLength(1);
  });

  it('fans out to several sources in order and concatenates', async () => {
    const bodies: Record<string, unknown> = {
      'api.openverse.org': payload('openverse'),
      'commons.wikimedia.org': payload('wikimedia'),
    };
    const fetch = (async (input: RequestInfo | URL) =>
      new Response(JSON.stringify(bodies[new URL(String(input)).hostname]))) as typeof globalThis.fetch;
    const hits = await search('harbour', { source: ['openverse', 'wikimedia'], fetch });
    expect(hits.map((h) => h.provider)).toEqual(['openverse', 'openverse', 'wikimedia']);
  });

  it('refuses a keyed provider without a key, naming where to get one', async () => {
    await expect(search('x', { source: 'pexels', fetch: fakeFetch({}).fetch })).rejects.toThrow(MissingCredentialError);
    await expect(search('x', { source: 'pexels', fetch: fakeFetch({}).fetch })).rejects.toThrow(/pexels\.com\/api/);
  });

  it('sends the key the way each provider wants it, and never in the message', async () => {
    const pexels = fakeFetch(payload('pexels'));
    await search('x', { source: 'pexels', credentials: { pexels: 'SECRET-P' }, fetch: pexels.fetch });
    expect(pexels.calls[0]!.headers.get('authorization')).toBe('SECRET-P');
    expect(pexels.calls[0]!.url.searchParams.has('key')).toBe(false);

    const pixabay = fakeFetch(payload('pixabay'));
    await search('x', { source: 'pixabay', credentials: { pixabay: 'SECRET-X' }, fetch: pixabay.fetch });
    expect(pixabay.calls[0]!.url.searchParams.get('key')).toBe('SECRET-X');
    expect(pixabay.calls[0]!.headers.has('authorization')).toBe(false);
  });

  it('applies the licence gate over the assembled results', async () => {
    const { fetch } = fakeFetch(payload('openverse'));
    const gated = await search('harbour', { fetch, licenseAllow: ['cc0'] });
    expect(gated.map((h) => h.license)).toEqual(['cc0']);
    const all = await search('harbour', { fetch, licenseAllow: true });
    expect(all).toHaveLength(2); // by-sa and cc0 are both on the default allowlist
  });

  it('drops what a refused condition rules out, and a misspelt one is an error', async () => {
    const { fetch } = fakeFetch(payload('openverse'));
    const kept = await search('harbour', { fetch, licenseRefuse: ['no-implied-endorsement'] });
    expect(kept.map((h) => h.license)).toEqual(['cc0']); // the CC BY family asks it
    for (const licenseRefuse of [['no-resale'], '']) {
      const untouched = fakeFetch(payload('openverse'));
      await expect(search('harbour', { fetch: untouched.fetch, licenseRefuse })).rejects.toThrow('unknown licence condition');
      expect(untouched.calls).toHaveLength(0);
    }
    expect(withoutConditions([{ license_conditions: ['no-standalone_resale'] }], 'likeness-permission')).toEqual([]);
    expect(commonsConditions('pd', 'insignia|trademarked')).toEqual(['no-official-insignia', 'no-third-party-marks-on-goods']);
    expect(commonsConditions('pd', 'insignia|nazi')).toBeNull();
    expect(commonsConditions('pd', '')).toEqual([]);
    const hits = [{ license_conditions: null }, { license_conditions: [] }];
    expect(withoutConditions(hits, 'no-standalone-resale')).toEqual([{ license_conditions: [] }]); // null: not known
    expect(withoutConditions(hits, [])).toHaveLength(2);
  });

  it('translates HTTP failures into typed provider errors', async () => {
    await expect(search('x', { fetch: fakeFetch({}, 429).fetch })).rejects.toThrow(RateLimitError);
    await expect(search('x', { fetch: fakeFetch({}, 500).fetch })).rejects.toThrow(ProviderError);
  });
});

describe('search: media "video"', () => {
  it('defaults to the keyless video sources and returns VideoResults', async () => {
    const { fetch, calls } = fakeFetch(payload('wikimedia_video'));
    const hits = await search('harbour', { media: 'video', fetch });
    expect(hits.map((h) => [h.provider, h.media_type])).toEqual([
      ['wikimedia_video', 'video'],
      ['wikimedia_video', 'video'],
    ]);
    expect(hits[0]!.renditions).toHaveLength(2);
    expect(calls[0]!.url.searchParams.get('gsrsearch')).toBe('harbour filetype:video');
  });

  it('reads has_audio from the tracks of the uploaded file, or leaves it unknown', () => {
    const entries = (o: Record<string, unknown>) => Object.entries(o).map(([name, value]) => ({ name, value }));
    const ogg = (...types: unknown[]) =>
      entries({ version: 2, streams: types.map((type, i) => ({ name: i, value: entries({ type }) })) });
    const picture = { fileformat: 'webm', video: entries({ dataformat: 'vp9' }) };
    const cases: [unknown, boolean | null][] = [
      [entries({ ...picture, audio: entries({ channels: 2 }) }), true],
      [entries(picture), false],
      [entries({ ...picture, audio: [] }), false],
      [ogg('Theora'), false],
      [ogg('Skeleton', 'Theora'), null], // a stream the reader never names
      [[...entries({ fileformat: 'webm', video: entries({ dataformat: 'vp9' }), error: entries({ e: 'broke off' }) })], null],
      [entries({ fileformat: 'webm', video: [], warning: [{ name: 0, value: 'Missing mandatory TrackUID for audio track' }] }), null],
      [entries({ fileformat: 'matroska', video: [], warning: [{ name: 0, value: 'Unhandled seekhead element' }] }), false],
      [ogg('Theora', 'Opus'), true],
      [ogg('Theora', 'Dirac'), null],
      [ogg(), null],
      [entries({ fileformat: 'webm' }), null],
      [entries({ fileformat: 'mpeg', video: [] }), null],
      [[null, { value: 1 }, { name: ['x'] }], null],
      ['0', null],
      [undefined, null],
    ];
    for (const [metadata, expected] of cases) {
      const item = { title: 'File:A.webm', pageid: 1, imageinfo: [{ mediatype: 'VIDEO', url: 'u', extmetadata: {} }], videoinfo: [{ derivatives: [], metadata }] };
      const hit = getSource('wikimedia_video').normalize(item, 'q') as { has_audio: boolean | null };
      expect(hit.has_audio, JSON.stringify(metadata)).toBe(expected);
    }
  });

  it('keeps images and videos apart: a source must serve the media asked for', async () => {
    const f = fakeFetch({}).fetch;
    await expect(search('x', { source: 'pexels_video', fetch: f })).rejects.toThrow(/serves video, not image/);
    await expect(search('x', { media: 'video', source: 'openverse', fetch: f })).rejects.toThrow(/serves image, not video/);
  });

  it('applies the duration bounds to the assembled results; no duration is out', async () => {
    const { fetch } = fakeFetch(payload('wikimedia_video'));
    expect(await search('x', { media: 'video', fetch, minDuration: 10 })).toHaveLength(1);
    expect(await search('x', { media: 'video', fetch, maxDuration: 5 })).toHaveLength(0);
    expect(await search('x', { media: 'video', fetch, minDuration: 0 })).toHaveLength(1);
    await expect(search('x', { media: 'video', fetch, minDuration: 5, maxDuration: 1 })).rejects.toThrow(/above/);
    await expect(search('x', { media: 'video', fetch, minDuration: -1 })).rejects.toThrow(/finite number/);
    await expect(search('x', { fetch, minDuration: 1 })).rejects.toThrow(/need media/);
  });

  it('a keyed video source needs the caller key, sent as the source says', async () => {
    const { fetch, calls } = fakeFetch(payload('pexels_video'));
    await expect(search('x', { media: 'video', source: 'pexels_video', fetch })).rejects.toThrow(MissingCredentialError);
    const hits = await search('x', { media: 'video', source: 'pexels_video', credentials: { pexels_video: 'K' }, fetch });
    expect(hits[0]!.provider).toBe('pexels_video');
    expect(calls[0]!.headers.get('Authorization')).toBe('K');
  });

  it('gates Europeana by its rights URI: a rights statement never passes', async () => {
    const { fetch, calls } = fakeFetch(payload('europeana_video'));
    const credentials = { europeana_video: 'K' };
    const all = await search('x', { media: 'video', source: 'europeana_video', credentials, fetch });
    const gated = await search('x', { media: 'video', source: 'europeana_video', credentials, fetch, licenseAllow: true });
    expect(all.length).toBeGreaterThan(gated.length);
    expect(gated.map((h) => h.license)).toEqual(['cc-by-sa-4.0']);
    expect(calls[0]!.url.searchParams.get('wskey')).toBe('K');
    expect(calls[0]!.url.searchParams.getAll('qf')).toEqual(['TYPE:VIDEO']);
  });
});

describe('Europeana cursor paging and credit', () => {
  const rec = (i: number) => ({
    id: `/1/r${i}`,
    title: [`t${i}`],
    rights: ['http://creativecommons.org/publicdomain/mark/1.0/'],
    edmIsShownBy: [`https://m.example/${i}.mp4`],
  });
  const unplayable = { id: '/1/none', rights: ['http://creativecommons.org/publicdomain/mark/1.0/'] }; // dropped

  it('follows nextCursor instead of an offset', async () => {
    const pages = [
      { items: [rec(1), unplayable, rec(2)], nextCursor: 'AoE/a+b==' },
      { items: [rec(3), unplayable, rec(4)], nextCursor: 'C2' },
    ];
    const calls: URL[] = [];
    const fetch = (async (input: RequestInfo | URL) => {
      calls.push(new URL(String(input)));
      return new Response(JSON.stringify(pages[calls.length - 1]), { headers: { 'content-type': 'application/json' } });
    }) as typeof globalThis.fetch;
    const hits = await search('storm', { n: 3, media: 'video', source: 'europeana_video', credentials: { europeana_video: 'K' }, fetch });
    expect(hits.map((h) => h.id)).toEqual(['/1/r1', '/1/r2', '/1/r3']);
    expect(calls.map((u) => u.searchParams.get('cursor'))).toEqual(['*', 'AoE/a+b==']);
    expect(calls.every((u) => !u.searchParams.has('start'))).toBe(true);
  });

  it('stops on a full page that names no nextCursor', async () => {
    const { fetch, calls } = fakeFetch({ items: [rec(1), unplayable, rec(2)] });
    const hits = await search('storm', { n: 3, media: 'video', source: 'europeana_video', credentials: { europeana_video: 'K' }, fetch });
    expect(hits).toHaveLength(2);
    expect(calls).toHaveLength(1);
  });

  it('credits a ported licence with its country, and the title', async () => {
    const item = { ...rec(1), title: ['Sturm'], dcCreator: ['Ana'], dataProvider: ['A Museum'], rights: ['http://creativecommons.org/licenses/by/3.0/de/'] };
    const { fetch } = fakeFetch({ items: [item] });
    const [h] = await search('x', { n: 1, media: 'video', source: 'europeana_video', credentials: { europeana_video: 'K' }, fetch });
    expect(h!.attribution).toBe('Ana / \u201cSturm\u201d / CC BY 3.0 DE, A Museum via Europeana');
  });
});

describe('the Europeana key stays out of results and errors', () => {
  it('keeps no hit field that carries the key', async () => {
    const base = payload('europeana_video');
    const items = (base.items as Record<string, unknown>[]).map((i) => ({ ...i, link: 'https://api.europeana.eu/record/v2/1/a.json?wskey=SECRETKEY', apikey: 'SECRETKEY' }));
    const hits = await search('x', { media: 'video', source: 'europeana_video', credentials: { europeana_video: 'SECRETKEY' }, fetch: fakeFetch({ ...base, items }).fetch });
    expect(hits.length).toBeGreaterThan(0);
    expect(JSON.stringify(hits)).not.toContain('SECRETKEY');
  });

  it('redacts a key echoed with lower-case escapes', async () => {
    const key = 'a+b/c=';
    const err = await search('x', { media: 'video', source: 'europeana_video', credentials: { europeana_video: key }, fetch: fakeFetch({ error: 'bad a%2bb%2fc%3d' }, 400).fetch }).catch((e: Error) => e);
    expect(String((err as Error).message)).not.toContain('a%2bb');
  });

  it('redacts a key encoded as url.searchParams sends it', async () => {
    const key = 'ab~c!d(e)f+g/h=';
    const sent = new URLSearchParams({ k: key }).toString().slice(2);
    const err = await search('x', { media: 'video', source: 'europeana_video', credentials: { europeana_video: key }, fetch: fakeFetch({ error: `bad ${sent}` }, 400).fetch }).catch((e: Error) => e);
    expect(String((err as Error).message)).not.toContain(sent);
  });

  it('redacts a percent-encoded key in an error body', async () => {
    const body = { error: 'bad key ab%2Bc%2Fd%3D' };
    const err = await search('x', { media: 'video', source: 'europeana_video', credentials: { europeana_video: 'ab+c/d=' }, fetch: fakeFetch(body, 400).fetch }).catch((e: Error) => e);
    expect(String((err as Error).message)).not.toContain('ab%2B');
  });

  it('redacts an error body that echoes the key, before cutting it', async () => {
    const body = { apikey: 'SECRETKEY', success: false, error: 'x'.repeat(170) + 'SECRETKEY' };
    const err = await search('x', { media: 'video', source: 'europeana_video', credentials: { europeana_video: 'SECRETKEY' }, fetch: fakeFetch(body, 400).fetch }).catch((e: Error) => e);
    expect(String((err as Error).message)).not.toContain('SECRE');
  });
});

describe('resolve', () => {
  const record = {
    object: {
      aggregations: [
        {
          webResources: [
            { about: 'https://media.europeana.example/BG_1234.mp4', ebucoreHasMimeType: 'video/mp4', ebucoreDuration: '61500', ebucoreWidth: '640', ebucoreHeight: 480, ebucoreFrameRate: 25, edmCodecName: 'h264' },
            { about: 'https://media.europeana.example/other.mp4', ebucoreHasMimeType: 'video/mp4', ebucoreDuration: 1000, webResourceEdmRights: ['http://rightsstatements.org/vocab/InC/1.0/'] },
            { about: 'https://media.europeana.example/poster.jpg', ebucoreHasMimeType: 'image/jpeg' },
          ],
        },
      ],
    },
  };

  async function hit() {
    const credentials = { europeana_video: 'K' };
    const { fetch } = fakeFetch(payload('europeana_video'));
    const [first] = await search('x', { media: 'video', source: 'europeana_video', credentials, fetch });
    return { first: first!, credentials };
  }

  it('adds the duration and the renditions the record lists, for the hit it plays', async () => {
    const { first, credentials } = await hit();
    const { fetch, calls } = fakeFetch(record);
    const done = (await resolveHit(first, { credentials, fetch })) as VideoResult;
    expect(calls[0]!.url.href.startsWith('https://api.europeana.eu/record/v2/2021803/Beeld_en_Geluid_BG_1234.json')).toBe(true);
    expect(calls[0]!.url.searchParams.get('wskey')).toBe('K');
    expect(done.duration_s).toBe(61.5);
    expect(done.width).toBe(640);
    expect(done.fps).toBe(25);
    // the resource under other rights is not offered under the hit's; the image is not video
    expect(done.renditions.map((r) => r.url)).toEqual(['https://media.europeana.example/BG_1234.mp4']);
    expect(first.duration_s).toBeNull(); // never mutates
  });

  it('gives the hit the rights of the file it plays, when that file has its own', async () => {
    const { first, credentials } = await hit();
    expect(first.cacheable).toBe(true);
    const inc = 'http://rightsstatements.org/vocab/InC/1.0/';
    const own = { object: { aggregations: [{ webResources: [{ about: first.url, ebucoreHasMimeType: 'video/mp4', webResourceEdmRights: [inc] }] }] } };
    const done = (await resolveHit(first, { credentials, fetch: fakeFetch(own).fetch })) as VideoResult;
    expect(done.license_url).toBe(inc);
    expect(done.license_conditions).toBeNull(); // not the old licence's
    expect(withoutConditions([done], 'likeness-permission')).toEqual([]);
    expect(done.cacheable).toBe(false);
    expect(done.attribution).toContain('In Copyright');
    expect(done.renditions).toEqual([]);
  });

  it('never opens a restricted hit because its file claims freer rights', async () => {
    const credentials = { europeana_video: 'K' };
    const item = { id: '/1/a', rights: ['http://rightsstatements.org/vocab/NoC-NC/1.0/'], edmIsShownBy: ['https://m.example/a.mp4'] };
    const [h] = await search('x', { n: 1, media: 'video', source: 'europeana_video', credentials, fetch: fakeFetch({ items: [item] }).fetch });
    const own = { object: { aggregations: [{ webResources: [{ about: h!.url, ebucoreHasMimeType: 'video/mp4', webResourceEdmRights: ['http://creativecommons.org/licenses/by/4.0/'] }] }] } };
    const done = (await resolveHit(h!, { credentials, fetch: fakeFetch(own).fetch })) as VideoResult;
    expect([done.license_url, done.cacheable]).toEqual([h!.license_url, h!.cacheable]);
  });

  it('plays the best listed file when the hit points at a player page', async () => {
    const { first, credentials } = await hit();
    const pageHit = { ...first, url: 'https://player.example/watch/1234' };
    const rec2 = { object: { aggregations: [{ webResources: [
      { about: 'https://media.europeana.example/small.mp4', ebucoreHasMimeType: 'video/mp4', ebucoreWidth: 320, ebucoreHeight: 240, ebucoreDuration: '1000' },
      { about: 'https://media.europeana.example/big.mp4', ebucoreHasMimeType: 'video/mp4', ebucoreWidth: 1280, ebucoreHeight: 720, ebucoreDuration: '2000' },
    ] }] } };
    const { fetch } = fakeFetch(rec2);
    const done = (await resolveHit(pageHit, { credentials, fetch })) as VideoResult;
    expect(done.url).toBe('https://media.europeana.example/big.mp4');
    expect(done.duration_s).toBe(2);
    expect(pageHit.url).toBe('https://player.example/watch/1234'); // never mutates
  });

  it('returns a result it cannot complete as it is, and sends no key to another provider', async () => {
    const { first, credentials } = await hit();
    const { fetch, calls } = fakeFetch(record);
    expect(await resolveHit({ ...first, provider: 'pexels_video' }, { credentials: { pexels_video: 'K' }, fetch })).toEqual({ ...first, provider: 'pexels_video' });
    expect(await resolveHit({ ...first, id: '/../x' }, { credentials, fetch })).toEqual({ ...first, id: '/../x' });
    const [img] = await search('x', { fetch: fakeFetch(payload('openverse')).fetch });
    expect(await resolveHit(img!, { fetch })).toBe(img);
    expect(calls).toHaveLength(0);
    await expect(resolveHit(first, { fetch })).rejects.toThrow(MissingCredentialError);
  });
});

describe('a Commons lookup', () => {
  const titles = (count: number, ext = 'jpg') => Array.from({ length: count }, (_, k) => `File:Pier ${k}.${ext}`);

  /** Answers as Commons does: a page per title, a missing one without a pageid, and a
   *  category's members from the first unless `gcmcontinue` says. */
  function commons({ missing = [] as string[], members = [] as string[] } = {}) {
    const asked: URLSearchParams[] = [];
    const page = (title: string) => {
      if (missing.includes(title)) return { title, missing: true };
      const video = title.endsWith('.webm');
      const mime = video ? 'video/webm' : title.endsWith('.pdf') ? 'application/pdf' : 'image/jpeg';
      return { title, pageid: title, imageinfo: [{ mime, mediatype: video ? 'VIDEO' : 'BITMAP', url: title, extmetadata: {} }] };
    };
    const fetch = (async (input: RequestInfo | URL) => {
      const params = new URL(String(input)).searchParams;
      asked.push(params);
      let names = (params.get('titles') ?? '').split('|').filter(Boolean);
      let following = {};
      if (params.has('gcmtitle')) {
        const start = Number(params.get('gcmcontinue') ?? 0);
        const end = start + Number(params.get('gcmlimit'));
        names = members.slice(start, end);
        if (end < members.length) following = { continue: { gcmcontinue: String(end), continue: 'gcmcontinue||' } };
      }
      return new Response(JSON.stringify({ ...following, query: { pages: names.map(page) } }));
    }) as typeof globalThis.fetch;
    return { fetch, asked };
  }

  it.each([
    ['wikimedia', 'jpg', [50, 10]],
    ['wikimedia_video', 'webm', [49, 11]],
  ] as const)('asks %s for many titles in slices, once each', async (source, ext, slices) => {
    const { fetch, asked } = commons();
    const all = titles(60, ext);
    const hits = await searchSource(getSource(source), [...all, all[0]].join('|'), { n: 100, fetch });
    expect(hits.map((h) => h.id)).toEqual(all);
    expect(asked.map((p) => p.get('titles')!.split('|').length)).toEqual(slices);
  });

  it('finds a good title behind many missing ones', async () => {
    const all = titles(80);
    const { fetch } = commons({ missing: all.slice(0, 70) });
    const hits = await search(all.join('|'), { source: 'wikimedia', n: 1, fetch });
    expect(hits.map((h) => h.id)).toEqual([all[70]]);
  });

  it('pages a category as the response says, and stops when it names no next page', async () => {
    const plans = Array.from({ length: 10 }, (_, k) => `File:Plan ${k}.pdf`);
    const paged = commons({ members: [...plans, ...titles(13)] });
    const hits = await search('Category:Piers', { source: 'wikimedia', n: 10, fetch: paged.fetch });
    expect(hits.map((h) => h.id)).toEqual(titles(10));
    const last = commons({ members: ['File:Plan.pdf', ...titles(9)] });
    expect(await search('Category:Piers', { source: 'wikimedia', n: 10, fetch: last.fetch })).toHaveLength(9);
    expect(last.asked).toHaveLength(1);
  });

  it('pages a video category by offset', async () => {
    const films = titles(60, 'webm');
    const fetch = (async (input: RequestInfo | URL) => {
      const params = new URL(String(input)).searchParams;
      const start = Number(params.get('gsroffset'));
      const pages = films.slice(start, start + Number(params.get('gsrlimit'))).map(film);
      return new Response(JSON.stringify({ query: { pages } }));
    }) as typeof globalThis.fetch;
    const film = (title: string) => ({ title, pageid: title, imageinfo: [{ mediatype: 'VIDEO', url: title, extmetadata: {} }] });
    const hits = await searchSource(getSource('wikimedia_video'), 'Category:Piers', { n: 55, fetch });
    expect(hits.map((h) => h.id)).toEqual(films.slice(0, 55));
  });

  it('refuses more titles than a search can ask for', async () => {
    const asking = search(titles(1251).join('|'), { source: 'wikimedia', n: 1, fetch: commons().fetch });
    await expect(asking).rejects.toThrow(/at most 1250/);
  });
});
