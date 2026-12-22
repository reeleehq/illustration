// Parity with the Python side, replayed from schema/ (what `illustration export-schema` wrote).
//
// Everything a provider *codes* — coerce functions, item extraction, normalisation, query
// routing — is ported by hand in src/providers/. These tests are what stop the port from
// drifting: Python computed every expectation below from the same canned payload and the
// same request cases, and the TS side must produce it byte for byte.

import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

import { UnknownSourceError } from './errors';
import { CONSTANTS } from './generated/constants';
import { SOURCE_RECORDS } from './generated/sources';
import {
  attributionNamesLicense,
  licenseJurisdiction,
  displayLicense,
  conditionsAfter,
  licenseConditions,
  licenseFromUrl,
  licensesNamed,
  mentionsLicense,
  normalizeLicense,
} from './licensing';
import { commonsConditions, wikimediaAttribution } from './providers/wikimedia';
import { getSource, listSources } from './registry';
import { perPageFor } from './source';

const FIXTURES = resolve(__dirname, '../../schema/fixtures');

interface Fixture {
  query: string;
  expected: Record<string, unknown>[];
  requests: { canonical: Record<string, unknown>; native: Record<string, unknown>; dropped: string[] }[];
  query_params: { query: string; page: number; per_page: number; params: Record<string, unknown> }[];
  per_page: { n: number; per_page: number }[];
}

function load(name: string): { payload: Record<string, unknown>; fixture: Fixture } {
  return {
    payload: JSON.parse(readFileSync(resolve(FIXTURES, `${name}.payload.json`), 'utf8')),
    fixture: JSON.parse(readFileSync(resolve(FIXTURES, `${name}.expected.json`), 'utf8')),
  };
}

const exported = readdirSync(FIXTURES)
  .filter((f) => f.endsWith('.expected.json'))
  .map((f) => f.replace(/\.expected\.json$/, ''));

describe('every exported source is registered here, and vice versa', () => {
  it('registry ⇔ fixtures', () => {
    expect(listSources().sort()).toEqual(exported.sort());
  });

  it('registry ⇔ the generated records that have a TS twin', () => {
    const twins = SOURCE_RECORDS.filter((r) => r.ts_twin).map((r) => r.name);
    expect(listSources().sort()).toEqual(twins.sort());
  });

  it.each(SOURCE_RECORDS.filter((r) => !r.ts_twin).map((r) => r.name))(
    '%s is Python-only: recorded, never registered',
    (name) => {
      expect(() => getSource(name)).toThrow(UnknownSourceError);
    },
  );
});

describe.each(exported)('%s', (name) => {
  const { payload, fixture } = load(name);
  const source = getSource(name);

  it('normalises the canned payload exactly as Python does', () => {
    const results = [];
    for (const item of source.items(payload)) {
      try {
        results.push(source.normalize(item, fixture.query));
      } catch {
        // skipped, as `_safe_normalize` skips
      }
    }
    expect(results).toEqual(fixture.expected);
  });

  it.each(fixture.requests)('translates canonical filters %#', (c) => {
    const { native, dropped } = source.translate(c.canonical);
    expect(native).toEqual(c.native);
    expect(dropped.sort()).toEqual([...c.dropped].sort());
  });

  it.each(fixture.query_params)('builds query params for %s', (c) => {
    expect(source.queryParams(c.query, c.page, c.per_page)).toEqual(c.params);
  });

  it.each(fixture.per_page)('clamps n=$n to per_page=$per_page', (c) => {
    expect(perPageFor(source.record, c.n)).toBe(c.per_page);
  });
});

describe('licence URIs', () => {
  it.each(CONSTANTS.license_url_cases)('reads %o', (c) => {
    expect(licenseFromUrl(c.input)).toBe(c.license_from_url);
    expect(normalizeLicense(c.input)).toBe(c.normalized);
    expect(displayLicense(c.input)).toBe(c.display);
    expect(licenseJurisdiction(c.input)).toBe(c.jurisdiction);
  });
});

describe('credit lines', () => {
  it.each(CONSTANTS.attribution_cases)('reads %o', (c) => {
    expect(mentionsLicense(c.raw)).toBe(c.mentions);
    expect([...licensesNamed(c.raw)].sort()).toEqual(c.named);
    expect(attributionNamesLicense(c.raw, c.license || c.license_short, { licenseUrl: c.license_url })).toBe(c.names_license);
    expect(
      wikimediaAttribution(c.raw, c.author, c.license_short, { license: c.license, licenseUrl: c.license_url }),
    ).toBe(c.composed);
  });
});

describe('licence normalisation', () => {
  it.each(CONSTANTS.commons_restriction_cases)('reads a Commons mark %o', (c) => {
    expect(commonsConditions(c.license, c.input)).toEqual(c.conditions);
  });
  it.each(CONSTANTS.conditions_after_cases)('follows a changed licence %o', (c) => {
    expect(conditionsAfter(c.before, c.old, c.new)).toEqual(c.conditions);
  });
  it.each(CONSTANTS.license_normalization_cases)('folds %o', (c) => {
    expect(normalizeLicense(c.input)).toBe(c.output);
    expect(displayLicense(c.input)).toBe(c.display);
    expect(licenseConditions(c.input)).toEqual(c.conditions);
  });

  it('never drops a restriction token', () => {
    for (const token of CONSTANTS.restriction_tokens) {
      expect(normalizeLicense(`cc-by-${token}-4.0`)).toContain(token);
    }
  });
});
