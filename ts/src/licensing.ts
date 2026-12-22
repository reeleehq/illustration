/**
 * Licence normalisation and the allowlist gate, mirroring `illustration.licensing`
 * and `illustration.schema.license_allowlist`.
 *
 * The alias table is generated data, not re-typed here. The transform is the
 * same three steps in the same order as Python, because the order is what makes
 * `cc-0` reachable (the version strip would otherwise eat its `-0`), and the
 * invariant is the same: **a restriction token is never dropped**. The Python
 * side's `license_normalization_cases` are replayed in `parity.test.ts`.
 */

import { CONSTANTS } from './generated/constants';
import type { ImageResult } from './generated/image-result';

const ALIASES: Readonly<Record<string, string>> = CONSTANTS.license_aliases;

/** The default commercial-safe allowlist (`DFLT_LICENSE_ALLOWLIST` on the Python side). */
export const DEFAULT_LICENSE_ALLOWLIST: readonly string[] = CONSTANTS.default_license_allowlist;

// A trailing version, e.g. the "-4.0" of "cc-by-sa-4.0"; the leading separator is
// required so a code that merely ends in a digit (`cc0`) is left alone.
const VERSION_SUFFIX = /[-_ ]v?\d+(?:\.\d+)*$/;
const CC_PREFIX = /^cc[-_ ]/;
const SEPARATORS = /[\s_]+/g;

// Licence and rights-statement URIs (illustration#36). ASCII only, as on the Python side
// (`re.A`): a look-alike letter (a long s, a Kelvin sign, full-width digits) is not a match,
// which is why these have no `u` flag.
const CC_NOT_ELEMENT = '(?!(?:nc|nd|sa|by)\\b)';
const CC_PORT = `${CC_NOT_ELEMENT}[a-z]{2}(?:-[a-z]{2})?`;
const CC_DEED = `deed(?:\\.${CC_NOT_ELEMENT}[a-z]{2,3}(?:[-_][a-z]{2,4})?)?`;
const CC_URL = new RegExp(
  '^https?://(?:www\\.)?creativecommons\\.org/(?<kind>licenses|publicdomain)/' +
    '(?<what>[a-z0-9-]+)/(?<version>[0-9]+(?:\\.[0-9]+)*)' +
    `(?:/(?<port>${CC_PORT}))?(?:/legalcode)?/?(?:${CC_DEED})?/?$`,
  'i',
);
const RS_URL = /^https?:\/\/(?:www\.)?rightsstatements\.org\/(?:vocab|page)\/(?<id>[a-z-]+)\/(?<version>[0-9]+(?:\.[0-9]+)*)\/?$/i;
const CC_ELEMENTS = /^by(?:-(?:nc|nd|sa))*$/;
const PUBLICDOMAIN_KINDS: Readonly<Record<string, string>> = { mark: 'pdm', zero: 'cc0' };

/** The spelling (`cc-by-sa-4.0`) a licence or rights-statement URI names, or `null`.
 *  A licence element outside `by`/`nc`/`nd`/`sa`, or a URI that is none of these, gives
 *  `null`: it is never guessed at. */
export function licenseFromUrl(value: string | null | undefined): string | null {
  const text = (value ?? '').trim();
  const cc = CC_URL.exec(text);
  if (cc?.groups) {
    const what = cc.groups.what!.toLowerCase();
    const version = cc.groups.version!;
    if (cc.groups.kind!.toLowerCase() === 'licenses') return CC_ELEMENTS.test(what) ? `cc-${what}-${version}` : null;
    const code = Object.hasOwn(PUBLICDOMAIN_KINDS, what) ? PUBLICDOMAIN_KINDS[what] : undefined;
    return code ? `${code}-${version}` : null;
  }
  const rs = RS_URL.exec(text);
  if (rs?.groups) return `rs-${rs.groups.id!.toLowerCase()}-${rs.groups.version}`;
  return null;
}

/** The jurisdiction port of a ported Creative Commons licence URI, upper-cased, or `null`
 *  (`.../licenses/by/3.0/de/` -> `DE`). `licenseFromUrl` drops it on purpose; a credit names it. */
export function licenseJurisdiction(value: string | null | undefined): string | null {
  const port = CC_URL.exec((value ?? '').trim())?.groups?.port;
  return port ? port.toUpperCase() : null;
}

/** Fold a provider's licence spelling (or licence URI) onto one canonical, comparable code.
 *  `null` for null/blank: an absent licence is never a code. */
export function normalizeLicense(value: string | null | undefined): string | null {
  if (!value || !value.trim()) return null;
  value = licenseFromUrl(value) ?? value; // a licence URI names its code
  let code = value.trim().toLowerCase().replace(SEPARATORS, '-');
  if (Object.hasOwn(ALIASES, code)) return ALIASES[code]!;
  code = code.replace(VERSION_SUFFIX, '');
  if (Object.hasOwn(ALIASES, code)) return ALIASES[code]!;
  code = code.replace(CC_PREFIX, '');
  return (Object.hasOwn(ALIASES, code) ? ALIASES[code]! : code) || null;
}

/** Keep only results whose licence is on the allowlist; unknown is not allowed.
 *  Both sides are normalised, so provider dialects match without enumeration. */
export function licenseAllowlist<T extends Pick<ImageResult, 'license'>>(
  results: Iterable<T>,
  opts: { allow?: Iterable<string> | null } = {},
): T[] {
  const allowed = new Set<string>();
  for (const code of opts.allow ?? DEFAULT_LICENSE_ALLOWLIST) {
    const normalized = normalizeLicense(code);
    if (normalized !== null) allowed.add(normalized);
  }
  const kept: T[] = [];
  for (const result of results) {
    const code = normalizeLicense(result.license);
    if (code !== null && allowed.has(code)) kept.push(result);
  }
  return kept;
}

/** What a licence can ask beyond what its code names: code -> the sentence to show beside a
 *  credit (`LICENSE_CONDITIONS`). A reading aid; the text at `license_url` is what binds. */
export const LICENSE_CONDITIONS: Readonly<Record<string, string>> = CONSTANTS.license_conditions;
const CONDITIONS_OF: Readonly<Record<string, readonly string[]>> = CONSTANTS.conditions_of_license;

/** The conditions a licence sets beyond what its code names; `null` when they are not known
 *  (`license_conditions`), which never means "none". */
export function licenseConditions(value: string | null | undefined): string[] | null {
  const code = normalizeLicense(value);
  return code !== null && Object.hasOwn(CONDITIONS_OF, code) ? [...CONDITIONS_OF[code]!] : null;
}

/** What a result asks once its licence `from` is found to be `to`: the new licence's conditions
 *  replace the old one's; what the source added of its own accord stays, and so does its "not
 *  known". The same licence, however spelled, changes nothing (`conditions_after`). */
export function conditionsAfter(conditions: readonly string[] | null | undefined, from: string | null | undefined, to: string | null | undefined): string[] | null {
  if (normalizeLicense(from) === normalizeLicense(to)) return conditions ? [...conditions] : null;
  const before = licenseConditions(from);
  const after = licenseConditions(to);
  if (after === null || (conditions == null && before !== null)) return null;
  return [...after, ...(conditions ?? []).filter((c) => !before?.includes(c) && !after.includes(c))];
}

/** Drop the results whose licence sets a condition you cannot meet, and those whose conditions
 *  are not known (`without_conditions`). A hit stored before the field existed has none known
 *  here, where Python reads them off its licence: `licenseConditions(hit.license)`. A code
 *  that does not exist is an error: it would refuse nothing, silently. */
export function withoutConditions<T extends Pick<ImageResult, 'license_conditions'>>(
  results: Iterable<T>,
  refuse: string | Iterable<string>,
): T[] {
  const refused = checkedConditions(refuse);
  if (refused.size === 0) return [...results];
  // a condition this version has no code for is one it cannot judge: not known
  const accepted = (c: string) => Object.hasOwn(LICENSE_CONDITIONS, c) && !refused.has(c);
  return [...results].filter((r) => r.license_conditions != null && r.license_conditions.every(accepted));
}

/** `codes` as a set; an error when one is no licence condition (`checked_conditions`). */
export function checkedConditions(codes: string | Iterable<string>): Set<string> {
  const checked = new Set(typeof codes === 'string' ? [codes] : codes);
  const unknown = [...checked].filter((c) => !Object.hasOwn(LICENSE_CONDITIONS, c));
  if (unknown.length > 0) {
    throw new Error(`unknown licence condition(s) ${unknown.join(', ')}; known: ${Object.keys(LICENSE_CONDITIONS).join(', ')}`);
  }
  return checked;
}

/** Display labels of the rights statements (rightsstatements.org), by lower-cased id: generated. */
const RIGHTS_STATEMENT_LABELS: Readonly<Record<string, string>> = CONSTANTS.rights_statement_labels;

/** Conventional human spelling of every canonical permission code `normalizeLicense` can produce:
 *  generated, so a code added on the Python side cannot drift here. */
const DISPLAY_NAMES: Readonly<Record<string, string>> = CONSTANTS.license_display_names;

/** The canonical codes of an open CC / public-domain licence (what a rights-statement source may cache). */
export const CC_CODES: ReadonlySet<string> = new Set(CONSTANTS.cc_codes);

const own = (table: Readonly<Record<string, string>>, key: string | null): string | undefined =>
  key !== null && Object.hasOwn(table, key) ? table[key] : undefined;

/** The conventional human spelling of a licence, for on-screen credit (`display_license`).
 *  Presentation only: what does not resolve to a known permission code is returned as
 *  recorded (whitespace collapsed), never reinterpreted. */
export function displayLicense(value: string | null | undefined): string | null {
  if (!value || !value.trim()) return null;
  value = licenseFromUrl(value) ?? value;
  const raw = value.trim().toLowerCase().replace(SEPARATORS, '-');
  if (raw.startsWith('rs-')) {
    const label = own(RIGHTS_STATEMENT_LABELS, raw.replace(VERSION_SUFFIX, '').slice(3));
    if (label !== undefined) return label;
  }
  if (Object.hasOwn(ALIASES, raw)) {
    const aliased = own(DISPLAY_NAMES, ALIASES[raw]!);
    if (aliased !== undefined) return aliased;
  }
  const versionMatch = VERSION_SUFFIX.exec(raw);
  const version = versionMatch ? versionMatch[0].replace(/^[-_ ]+/, '').replace(/^v/, '') : null;
  const name = own(DISPLAY_NAMES, normalizeLicense(raw.replace(VERSION_SUFFIX, '')));
  if (name !== undefined) return version ? `${name} ${version}` : name;
  return value.trim().split(/\s+/).join(' ');
}

// Loose signal words that a piece of free text is *naming* a licence or rights status.
// `\b` in Python is Unicode-aware, in JS ASCII-only: these lookarounds are Python's boundary
// before / after a word character (letters, digits, `_`), so "éCC BY-SA" names no licence on either side.
const WB = '(?<![\\p{L}\\p{N}_])';
const WE = '(?![\\p{L}\\p{N}_])';
const LICENSE_MENTION = new RegExp(
  `©|${WB}(cc0|cc|creative\\s+commons|public\\s+domain|copyright|licen[cs]e|all\\s+rights\\s+reserved)${WE}`,
  'iu',
);

/** Whether `attribution` appears to name a licence or rights status (`mentions_license`). */
export function mentionsLicense(attribution: string | null | undefined): boolean {
  return Boolean(attribution) && LICENSE_MENTION.test(attribution!);
}

// Long-form Creative Commons element names -> the short tokens of a code.
const CC_LONG_FORMS: readonly (readonly [RegExp, string])[] = [
  [/creative[\s-]+commons/giu, 'cc'],
  [/attribution/giu, 'by'],
  [/share[\s-]?alike/giu, 'sa'],
  [/non[\s-]?commercial/giu, 'nc'],
  [/no[\s-]?deriv(?:ative)?s?/giu, 'nd'],
];
// A CC code as written in running text: "CC BY-SA 4.0", "cc-by-nc-nd", "CC0", "CC Zero", "CC PDM".
const CC_CODE_IN_TEXT = new RegExp(`${WB}cc[-\\s]*(by(?:[-\\s]+(?:nc|nd|sa)${WE})*|0|zero|pdm)${WE}`, 'giu');
const PUBLIC_DOMAIN = new RegExp(`${WB}public[\\s-]+domain${WE}`, 'iu');

/** The canonical codes of every Creative Commons / public-domain licence `text` names
 *  (`licenses_named`); versions are ignored, as in `normalizeLicense`. */
export function licensesNamed(text: string | null | undefined): Set<string> {
  const codes = new Set<string>();
  if (!text) return codes;
  let folded = text;
  for (const [pattern, short] of CC_LONG_FORMS) folded = folded.replace(pattern, short);
  for (const m of folded.matchAll(CC_CODE_IN_TEXT)) {
    const code = normalizeLicense('cc-' + m[1]!.replace(/[-\s]+/g, '-'));
    if (code) codes.add(code);
  }
  if (PUBLIC_DOMAIN.test(folded)) codes.add('pdm');
  return codes;
}

/** `"by-sa-3.0-de"` -> `"by-sa"`: the permission elements a credit line has to identify;
 *  `""` outside the CC BY family. */
function byFamily(code: string | null): string {
  const elements: string[] = [];
  for (const token of (code ?? '').split('-')) {
    if (!['by', 'nc', 'nd', 'sa'].includes(token)) break;
    elements.push(token);
  }
  return elements[0] === 'by' ? elements.join('-') : '';
}

/** Whether `attribution` identifies `license` well enough to render (`attribution_names_license`):
 *  for the CC BY family it must name *that* licence or contain `licenseUrl`; for any other
 *  licence the looser `mentionsLicense` signal is used. */
export function attributionNamesLicense(
  attribution: string | null | undefined,
  license: string | null | undefined,
  opts: { licenseUrl?: string | null } = {},
): boolean {
  const family = byFamily(normalizeLicense(license));
  if (family) {
    if (opts.licenseUrl && attribution && attribution.includes(opts.licenseUrl)) return true;
    return [...licensesNamed(attribution)].some((c) => byFamily(c) === family);
  }
  return mentionsLicense(attribution);
}
