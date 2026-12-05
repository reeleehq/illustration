// The façade and the search template against a fake fetch: no test ever hits the network.

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

import { MissingCredentialError, ProviderError, RateLimitError } from './errors';
import { RIGHTS_FIELDS, licenseAllowlist, resolve as resolveHit, search, type VideoResult } from './index';
import { getSource } from './registry';
import { requestHeaders, requestUrl } from './source';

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
