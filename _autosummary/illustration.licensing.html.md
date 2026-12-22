# illustration.licensing

Licence-code normalisation — one vocabulary for four provider vocabularies.

Every provider spells the same licence differently: Openverse emits `by-sa`,
Wikimedia Commons emits `cc-by-sa-4.0` (and `CC BY-SA 4.0` as the short
name), Pixabay emits `Pixabay License`. [`normalize_license()`](#illustration.licensing.normalize_license) folds those
spellings onto one canonical code so the licence gate
([`illustration.schema.license_allowlist()`](illustration.schema.html.md#illustration.schema.license_allowlist)) can compare like with like,
instead of silently returning `[]` for two of the four built-in sources.

\*\*The safety invariant, and it is the whole reason this module is small and
boring: normalisation may never drop a restriction token.\*\* `nc`
(non-commercial) and `nd` (no-derivatives) are exactly what an allowlist
exists to exclude, so the transform only ever removes things that carry no
permission meaning — a `cc`/`cc-` prefix and a trailing version number —
and every other spelling must be listed, by hand, in [`LICENSE_ALIASES`](#illustration.licensing.LICENSE_ALIASES).
A code that is not recognised stays as-is and therefore fails the allowlist:
**unknown is not allowed**, in both directions.

```pycon
>>> normalize_license("cc-by-sa-4.0")
'by-sa'
>>> normalize_license("CC BY-SA 4.0")
'by-sa'
>>> normalize_license("Pixabay License")
'pixabay-license'
>>> normalize_license("cc-by-nc-nd-4.0")          # restrictions survive intact
'by-nc-nd'
>>> normalize_license(None) is None
True
```

[`display_license()`](#illustration.licensing.display_license) is the inverse-flavoured sibling, for *showing* a
licence rather than comparing it — see its own docstring for why it works on
the recorded spelling rather than the normalised code.

### Module Attributes

| [`LICENSE_ALIASES`](#illustration.licensing.LICENSE_ALIASES)    | Whole-code spellings that no mechanical rule can fold, mapped by hand.                             |
|---------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`RESTRICTION_TOKENS`](#illustration.licensing.RESTRICTION_TOKENS) | Tokens that *restrict* use.                                                                        |
| [`CC_CODES`](#illustration.licensing.CC_CODES)           | the only ones a result may be cached or downloaded under on a rights-statement source (Europeana). |
| [`LICENSE_CONDITIONS`](#illustration.licensing.LICENSE_CONDITIONS) | code -> the sentence to show beside a credit.                                                      |

### Functions

| [`license_from_url`](#illustration.licensing.license_from_url)(value)                     | The spelling (`cc-by-sa-4.0`) a licence or rights-statement URI names, or `None`.                                                                                              |
|----------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`license_jurisdiction`](#illustration.licensing.license_jurisdiction)(value)                 | The jurisdiction port of a ported Creative Commons licence URI, upper-cased, or `None`.                                                                                        |
| [`license_credit`](#illustration.licensing.license_credit)(value)                       | How a credit line names a licence: `CC BY 3.0` and, for a ported licence, its country, `CC BY 3.0 DE`; a rights statement by its label.                                        |
| [`attribution_names_license`](#illustration.licensing.attribution_names_license)(attribution, ...) | Whether `attribution` identifies `license` well enough to render.                                                                                                              |
| [`normalize_license`](#illustration.licensing.normalize_license)(value)                    | Fold a provider's licence spelling onto one canonical, comparable code.                                                                                                        |
| [`display_license`](#illustration.licensing.display_license)(value)                      | The conventional human spelling of a licence, for on-screen credit.                                                                                                            |
| [`mentions_license`](#illustration.licensing.mentions_license)(attribution)               | Whether `attribution` appears to name a licence or rights status.                                                                                                              |
| [`licenses_named`](#illustration.licensing.licenses_named)(text)                        | The canonical codes (as [`normalize_license()`](#illustration.licensing.normalize_license) spells them) of every Creative Commons / public-domain licence that `text` names. |
| [`license_conditions`](#illustration.licensing.license_conditions)(value)                   | The conditions a licence sets beyond what its code names, as [`LICENSE_CONDITIONS`](#illustration.licensing.LICENSE_CONDITIONS) codes; `None` when they are not known.        |

### illustration.licensing.CC_CODES *= frozenset({'by', 'by-nc', 'by-nc-nd', 'by-nc-sa', 'by-nd', 'by-sa', 'cc0', 'pdm'})*

the only
ones a result may be cached or downloaded under on a rights-statement source
(Europeana). Exported to the TS twin through `schema/constants.json`.

* **Type:**
  The canonical codes of an open Creative Commons / public-domain licence

### illustration.licensing.LICENSE_ALIASES *= {'cc-0': 'cc0', 'cc-pdm': 'pdm', 'cc-publicdomain': 'pdm', 'cc-zero': 'cc0', 'creative-commons-attribution-license-(reuse-allowed)': 'by', 'pd': 'pdm', 'pdm-owner': 'pdm', 'public-domain': 'pdm', 'public-domain-mark': 'pdm', 'publicdomain': 'pdm', 'zero': 'cc0'}*

Whole-code spellings that no mechanical rule can fold, mapped by hand. Kept
deliberately short: every entry is a judgement that two strings name the same
permissions, and a wrong entry silently widens the gate. Every key must stay
*reachable* — `"cc-0"` was dead for a release because the version strip ran
first and turned it into `"cc"`, so a CC0 image spelled that way was dropped
by the default gate; `test_every_alias_key_is_reachable` now pins that.

### illustration.licensing.LICENSE_CONDITIONS *= {'likeness-permission': 'Get permission from an identifiable person before a commercial use.', 'no-agency-staff-in-promotion': "Do not show the agency's current staff or astronauts, or name them, to promote a product or service.", 'no-implied-endorsement': 'Do not imply that its author, its source, or a person or brand in it endorses you.', 'no-misleading-or-offensive-use': 'Do not use it in a misleading, offensive or unlawful way, above all if it shows recognisable people.', 'no-official-insignia': "Do not use an agency's or a state's insignia, logotype or emblem without its permission.", 'no-standalone-distribution': 'Do not pass the unaltered file on, on its own, even for free.', 'no-standalone-resale': 'Do not sell it unaltered, on its own (a print, a poster), or put it on another stock site.', 'no-third-party-marks-on-goods': 'If it shows a recognisable trade mark or logo, do not use it commercially on goods or services.', 'no-trademark-use': 'Do not use it as part of a trade mark, a logo, or a trade, business or service name.'}*

code -> the sentence to show beside a
credit. Sources and reasons: `misc/docs/design/license_conditions.md`. A reading aid;
the text at the result’s `license_url` is what binds.

* **Type:**
  What a licence can ask beyond what its code names

### illustration.licensing.RESTRICTION_TOKENS *= frozenset({'nc', 'nd', 'sampling'})*

Tokens that *restrict* use. Present only so the guard test can assert that
normalisation never removes one; nothing in the transform consults it.

### illustration.licensing.attribution_names_license(attribution, license, `*`, license_url=None)

Whether `attribution` identifies `license` well enough to render.

The one rule, shared by [`illustration.schema.check_attributions()`](illustration.schema.html.md#illustration.schema.check_attributions)
(the audit) and the providers that compose credits (illustration#48), so
the two cannot disagree. For the CC BY family the credit must name *that*
licence ([`licenses_named()`](#illustration.licensing.licenses_named)) or contain `license_url`: “© Jane Doe”,
“Public domain”, or a different CC code do not count. For any other
licence the looser [`mentions_license()`](#illustration.licensing.mentions_license) signal is used.

```pycon
>>> attribution_names_license("Jane Doe / CC BY-SA 4.0", "cc-by-sa-4.0")
True
>>> attribution_names_license("© Jane Doe", "cc-by-sa-4.0")
False
>>> attribution_names_license("CC BY Jane", "cc-by-nc-4.0")  # drops NC
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### illustration.licensing.display_license(value)

The conventional human spelling of a licence, for on-screen credit.

Unlike [`normalize_license()`](#illustration.licensing.normalize_license) (a canonical code for *comparison*, with
the version stripped by design), this is for *display* — a credit line, a
video description, an attribution card — and works on the **recorded**
spelling rather than the normalised one, because the version is
information a normalised code deliberately drops and a credit arguably
should keep: `cc-by-sa-4.0` and a hypothetical `cc-by-sa-3.0` compare
equal under [`normalize_license()`](#illustration.licensing.normalize_license) but are not the same licence to name
on screen.

Recognised Creative Commons / public-domain codes (the same vocabulary
[`normalize_license()`](#illustration.licensing.normalize_license) produces) get the conventional spelling —
`"by-sa"` → `"CC BY-SA"`, `"cc0"` → `"CC0"`, `"pdm"` →
`"Public Domain Mark"` — with the recorded version appended if the input
carried one. This is presentation only: an input that does not resolve to
a known permission code is returned as recorded (whitespace collapsed,
case and version kept), never reinterpreted — it must still fail [`normalize_license()`](#illustration.licensing.normalize_license)’s consumers
(e.g. [`illustration.schema.license_allowlist()`](illustration.schema.html.md#illustration.schema.license_allowlist)) exactly as before.

```pycon
>>> display_license("cc-by-sa-4.0")
'CC BY-SA 4.0'
>>> display_license("CC BY-SA 4.0")
'CC BY-SA 4.0'
>>> display_license("by-sa")           # no version in the recorded spelling
'CC BY-SA'
>>> display_license("cc0"), display_license("CC0 1.0")
('CC0', 'CC0 1.0')
>>> display_license("pd"), display_license("public domain")
('Public Domain Mark', 'Public Domain Mark')
>>> display_license("cc-by-nc-nd-4.0")  # restrictions survive, same as normalize_license
'CC BY-NC-ND 4.0'
>>> display_license("Pixabay License")  # not a CC/PD code -- shown, not invented
'Pixabay License'
>>> display_license("cc-0")  # whole-code alias: "-0" is not a version
'CC0'
>>> display_license("GFDL 1.3"), display_license("PD-US-expired")
('GFDL 1.3', 'PD-US-expired')
>>> display_license("http://creativecommons.org/licenses/by-sa/4.0/")
'CC BY-SA 4.0'
>>> display_license("http://rightsstatements.org/vocab/InC/1.0/")
'In Copyright'
>>> display_license(None) is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_conditions(value)

The conditions a licence sets beyond what its code names, as
[`LICENSE_CONDITIONS`](#illustration.licensing.LICENSE_CONDITIONS) codes; `None` when they are not known.

```pycon
>>> license_conditions("Pixabay License")[0], license_conditions("CC0 1.0")
('no-standalone-resale', [])
>>> license_conditions("rs-inc-1.0") is license_conditions(None) is None  # not known, not "none"
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_credit(value)

How a credit line names a licence: `CC BY 3.0` and, for a ported licence, its
country, `CC BY 3.0 DE`; a rights statement by its label.

```pycon
>>> license_credit("http://creativecommons.org/licenses/by/3.0/de/")
'CC BY 3.0 DE'
>>> license_credit("https://creativecommons.org/publicdomain/mark/1.0/")
'Public Domain Mark 1.0'
>>> license_credit(None) is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_from_url(value)

The spelling (`cc-by-sa-4.0`) a licence or rights-statement URI names, or `None`.

Creative Commons licence URLs (`creativecommons.org/licenses/by-sa/4.0/`, with
or without a jurisdiction, `deed` page or `www`), the public-domain tools
(`/publicdomain/mark/1.0/` -> `pdm-1.0`, `/publicdomain/zero/1.0/` ->
`cc0-1.0`) and rightsstatements.org URIs (`/vocab/InC/1.0/` ->
`rs-inc-1.0`). A licence element outside `by`/`nc`/`nd`/`sa`, or a URI
that is none of these, gives `None`: it is never guessed at.

```pycon
>>> license_from_url("http://creativecommons.org/licenses/by-nc-nd/4.0/")
'cc-by-nc-nd-4.0'
>>> license_from_url("https://creativecommons.org/publicdomain/zero/1.0/deed.en")
'cc0-1.0'
>>> license_from_url("http://rightsstatements.org/vocab/NoC-NC/1.0/")
'rs-noc-nc-1.0'
>>> license_from_url("http://creativecommons.org/licenses/by-xx/4.0/") is None
True
>>> license_from_url("Pixabay License") is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.license_jurisdiction(value)

The jurisdiction port of a ported Creative Commons licence URI, upper-cased, or `None`.

[`license_from_url()`](#illustration.licensing.license_from_url) drops it on purpose (a port is the same licence for a
permission check), but a credit names it: `CC BY 3.0 DE`.

```pycon
>>> license_jurisdiction("http://creativecommons.org/licenses/by/3.0/de/")
'DE'
>>> license_jurisdiction("https://creativecommons.org/licenses/by/3.0/")  # unported
>>> license_jurisdiction("http://creativecommons.org/licenses/by/2.0/en-gb/legalcode")
'EN-GB'
>>> license_jurisdiction("http://rightsstatements.org/vocab/InC/1.0/") is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### illustration.licensing.licenses_named(text)

The canonical codes (as [`normalize_license()`](#illustration.licensing.normalize_license) spells them) of every
Creative Commons / public-domain licence that `text` names.

Unlike [`mentions_license()`](#illustration.licensing.mentions_license) (“does this text talk about rights at
all?”), this says *which* licence a credit line identifies, so an audit can
tell “names CC BY-SA” from “names some other licence” or “just says ©”.
Long forms are folded first (“Creative Commons Attribution-ShareAlike” ->
`by-sa`); versions are ignored, as in [`normalize_license()`](#illustration.licensing.normalize_license).

```pycon
>>> sorted(licenses_named("Alice / CC BY-SA 4.0, via Wikimedia Commons"))
['by-sa']
>>> sorted(licenses_named("Creative Commons Attribution-NonCommercial 4.0"))
['by-nc']
>>> sorted(licenses_named("Rembrandt / Public domain; CC0 1.0"))
['cc0', 'pdm']
>>> licenses_named("© Jane Doe"), licenses_named(None)
(set(), set())
```

* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### illustration.licensing.mentions_license(attribution)

Whether `attribution` appears to name a licence or rights status.

A soft, presentation-side audit signal for
[`illustration.schema.check_attributions()`](illustration.schema.html.md#illustration.schema.check_attributions) — CC BY / CC BY-SA require
the licence to be identified in the credit, and some providers’ raw
attribution text (notably Wikimedia Commons’ `extmetadata.Attribution`,
illustration#22) is sometimes just the author’s name with no licence
mentioned at all, even when the file’s `license`/`license_url` fields
are populated and correct. This never changes what a licence *is* — it
only flags text that does not visibly say what it is, for a caller to
review or fall back on `author`/`license`/`license_url` themselves.

```pycon
>>> mentions_license("Alice / CC BY-SA 4.0, via Wikimedia Commons")
True
>>> mentions_license("Public domain, via Wikimedia Commons")
True
>>> mentions_license("EliziR")            # illustration#22: bare author name
False
>>> mentions_license("Use freely, credit ACME")  # custom wording, no licence named
False
>>> mentions_license(None)
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### illustration.licensing.normalize_license(value)

Fold a provider’s licence spelling onto one canonical, comparable code.

Lower-cases, unifies separators to `-`, strips a trailing version and a
leading `cc-`, then applies [`LICENSE_ALIASES`](#illustration.licensing.LICENSE_ALIASES). Returns `None` for
`None`/blank — an absent licence is never a code.

```pycon
>>> normalize_license("by-sa"), normalize_license("cc0"), normalize_license("CC0 1.0")
('by-sa', 'cc0', 'cc0')
>>> normalize_license("Pexels License"), normalize_license("  BY  ")
('pexels-license', 'by')
>>> normalize_license("public domain"), normalize_license("cc-by-3.0")
('pdm', 'by')
>>> normalize_license("cc-0")  # the version strip would otherwise eat "-0"
'cc0'
>>> normalize_license("")  is None
True
>>> normalize_license("http://creativecommons.org/licenses/by-sa/4.0/")
'by-sa'
>>> normalize_license("http://rightsstatements.org/vocab/InC/1.0/")  # never an open code
'rs-inc'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)
