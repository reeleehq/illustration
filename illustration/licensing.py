"""Licence-code normalisation — one vocabulary for four provider vocabularies.

Every provider spells the same licence differently: Openverse emits ``by-sa``,
Wikimedia Commons emits ``cc-by-sa-4.0`` (and ``CC BY-SA 4.0`` as the short
name), Pixabay emits ``Pixabay License``. :func:`normalize_license` folds those
spellings onto one canonical code so the licence gate
(:func:`illustration.schema.license_allowlist`) can compare like with like,
instead of silently returning ``[]`` for two of the four built-in sources.

**The safety invariant, and it is the whole reason this module is small and
boring: normalisation may never drop a restriction token.** ``nc``
(non-commercial) and ``nd`` (no-derivatives) are exactly what an allowlist
exists to exclude, so the transform only ever removes things that carry no
permission meaning — a ``cc``/``cc-`` prefix and a trailing version number —
and every other spelling must be listed, by hand, in :data:`LICENSE_ALIASES`.
A code that is not recognised stays as-is and therefore fails the allowlist:
**unknown is not allowed**, in both directions.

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

:func:`display_license` is the inverse-flavoured sibling, for *showing* a
licence rather than comparing it — see its own docstring for why it works on
the recorded spelling rather than the normalised code.
"""

from __future__ import annotations

import re

__all__ = [
    "license_from_url",
    "license_jurisdiction",
    "license_credit",
    "attribution_names_license",
    "normalize_license",
    "display_license",
    "mentions_license",
    "licenses_named",
    "LICENSE_ALIASES",
    "RESTRICTION_TOKENS",
    "CC_CODES",
    "LICENSE_CONDITIONS",
    "license_conditions",
]

#: Whole-code spellings that no mechanical rule can fold, mapped by hand. Kept
#: deliberately short: every entry is a judgement that two strings name the same
#: permissions, and a wrong entry silently widens the gate. Every key must stay
#: *reachable* — ``"cc-0"`` was dead for a release because the version strip ran
#: first and turned it into ``"cc"``, so a CC0 image spelled that way was dropped
#: by the default gate; ``test_every_alias_key_is_reachable`` now pins that.
LICENSE_ALIASES = {
    "cc-zero": "cc0",
    "cc-0": "cc0",
    "zero": "cc0",
    "publicdomain": "pdm",
    "public-domain": "pdm",
    "public-domain-mark": "pdm",
    "pd": "pdm",
    "pdm-owner": "pdm",
    "cc-pdm": "pdm",
    "cc-publicdomain": "pdm",
    # YouTube's Creative Commons option, as yt-dlp reports it: CC BY 3.0.
    "creative-commons-attribution-license-(reuse-allowed)": "by",
}

#: Tokens that *restrict* use. Present only so the guard test can assert that
#: normalisation never removes one; nothing in the transform consults it.
RESTRICTION_TOKENS = frozenset({"nc", "nd", "sampling"})

# A trailing version, e.g. the "-4.0" of "cc-by-sa-4.0". The leading separator is
# required so a code that merely *ends* in a digit (``cc0``) is left alone.
_VERSION_SUFFIX_RE = re.compile(r"[-_ ]v?\d+(?:\.\d+)*$")
# The Creative Commons prefix, which carries no permission meaning of its own.
_CC_PREFIX_RE = re.compile(r"^cc[-_ ]")
_SEPARATORS_RE = re.compile(r"[\s_]+")

# --- licence URIs (Europeana's `rights`, the CC deed URL) --------------------------
#
# A URI names a licence exactly, so it folds onto the same code a provider's own
# spelling does: ``license_from_url`` turns it into the spelling ``cc-by-sa-4.0``
# and :func:`normalize_license` takes it from there, so the one gate sees one
# vocabulary. The invariant holds for URIs too: every restriction token in the path
# is kept (``by-nc-nd`` stays ``by-nc-nd``), and anything not recognised is not
# folded (it stays itself, and unknown is not allowed).
#
# A **rights statement** (rightsstatements.org) is not a licence: ``InC``, ``InC-EDU``,
# ``NoC-NC``, ``NoC-OKLR``, ``CNE`` and the rest say a work is in copyright, or its
# status is unknown, or its use is restricted. Each folds to its own ``rs-<id>`` code,
# which no alias, prefix strip or allowlist entry reaches: **none of them can pass the
# default allowlist**.

# After the version a CC URL may carry only a jurisdiction port (``/de``, ``/nl``,
# ``/en-gb``), ``/legalcode`` and a ``deed`` page (``deed.en``): NEVER another token. A
# loose slot there once read ``by/4.0/nc/`` as plain ``by``, dropping a restriction. The
# port may not itself be a licence element (``nc``, ``nd``, ``sa``) or ``by``. ASCII
# only: a look-alike letter (a long s, a Kelvin sign, full-width digits) is not a match.
_CC_NOT_ELEMENT = r"(?!(?:nc|nd|sa|by)\b)"
_CC_PORT = rf"{_CC_NOT_ELEMENT}[a-z]{{2}}(?:-[a-z]{{2}})?"
_CC_DEED = rf"deed(?:\.{_CC_NOT_ELEMENT}[a-z]{{2,3}}(?:[-_][a-z]{{2,4}})?)?"
_CC_URL_RE = re.compile(
    r"^https?://(?:www\.)?creativecommons\.org/(?P<kind>licenses|publicdomain)/"
    r"(?P<what>[a-z0-9-]+)/(?P<version>[0-9]+(?:\.[0-9]+)*)"
    rf"(?:/(?P<port>{_CC_PORT}))?(?:/legalcode)?/?(?:{_CC_DEED})?/?$",
    re.I | re.A,
)
_RS_URL_RE = re.compile(
    r"^https?://(?:www\.)?rightsstatements\.org/(?:vocab|page)/"
    r"(?P<id>[a-z-]+)/(?P<version>[0-9]+(?:\.[0-9]+)*)/?$",
    re.I | re.A,
)
_CC_ELEMENTS_RE = re.compile(r"^by(?:-(?:nc|nd|sa))*$")
_PUBLICDOMAIN_KINDS = {"mark": "pdm", "zero": "cc0"}

#: Display labels of the rights statements (rightsstatements.org), by lower-cased id.
_RIGHTS_STATEMENT_LABELS = {
    "inc": "In Copyright",
    "inc-edu": "In Copyright - Educational Use Permitted",
    "inc-nc": "In Copyright - Non-Commercial Use Permitted",
    "inc-ruu": "In Copyright - Rights-holder(s) Unlocatable or Unidentifiable",
    "inc-ow-eu": "In Copyright - EU Orphan Work",
    "noc-cr": "No Copyright - Contractual Restrictions",
    "noc-nc": "No Copyright - Non-Commercial Use Only",
    "noc-oklr": "No Copyright - Other Known Legal Restrictions",
    "noc-us": "No Copyright - United States",
    "cne": "Copyright Not Evaluated",
    "und": "Copyright Undetermined",
    "nkc": "No Known Copyright",
}


def license_from_url(value: "str | None") -> "str | None":
    """The spelling (``cc-by-sa-4.0``) a licence or rights-statement URI names, or ``None``.

    Creative Commons licence URLs (``creativecommons.org/licenses/by-sa/4.0/``, with
    or without a jurisdiction, ``deed`` page or ``www``), the public-domain tools
    (``/publicdomain/mark/1.0/`` -> ``pdm-1.0``, ``/publicdomain/zero/1.0/`` ->
    ``cc0-1.0``) and rightsstatements.org URIs (``/vocab/InC/1.0/`` ->
    ``rs-inc-1.0``). A licence element outside ``by``/``nc``/``nd``/``sa``, or a URI
    that is none of these, gives ``None``: it is never guessed at.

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
    """
    text = (value or "").strip()
    if cc := _CC_URL_RE.match(text):
        what, version = cc["what"].lower(), cc["version"]
        if cc["kind"].lower() == "licenses":
            return f"cc-{what}-{version}" if _CC_ELEMENTS_RE.match(what) else None
        code = _PUBLICDOMAIN_KINDS.get(what)
        return f"{code}-{version}" if code else None
    if rs := _RS_URL_RE.match(text):
        return f"rs-{rs['id'].lower()}-{rs['version']}"
    return None


def license_jurisdiction(value: "str | None") -> "str | None":
    """The jurisdiction port of a ported Creative Commons licence URI, upper-cased, or ``None``.

    :func:`license_from_url` drops it on purpose (a port is the same licence for a
    permission check), but a credit names it: ``CC BY 3.0 DE``.

    >>> license_jurisdiction("http://creativecommons.org/licenses/by/3.0/de/")
    'DE'
    >>> license_jurisdiction("https://creativecommons.org/licenses/by/3.0/")  # unported
    >>> license_jurisdiction("http://creativecommons.org/licenses/by/2.0/en-gb/legalcode")
    'EN-GB'
    >>> license_jurisdiction("http://rightsstatements.org/vocab/InC/1.0/") is None
    True
    """
    match = _CC_URL_RE.match((value or "").strip())
    port = match["port"] if match else None
    return port.upper() if port else None


def license_credit(value: "str | None") -> "str | None":
    """How a credit line names a licence: ``CC BY 3.0`` and, for a ported licence, its
    country, ``CC BY 3.0 DE``; a rights statement by its label.

    >>> license_credit("http://creativecommons.org/licenses/by/3.0/de/")
    'CC BY 3.0 DE'
    >>> license_credit("https://creativecommons.org/publicdomain/mark/1.0/")
    'Public Domain Mark 1.0'
    >>> license_credit(None) is None
    True
    """
    name = display_license(value)
    port = license_jurisdiction(value)
    return f"{name} {port}" if name and port else name


#: Conventional human spelling for every canonical permission code
#: :func:`normalize_license` can produce (the six CC by-family combinations,
#: plus the public-domain-flavoured codes: cc0, pdm and pd-usgov). Deliberately does not cover
#: every key of :data:`LICENSE_ALIASES` by name — the *values* of that table
#: are exactly this dict's keys, so it stays reachable the same way
#: ``test_every_alias_key_is_reachable`` pins normalize_license's table.
_DISPLAY_NAMES = {
    "by": "CC BY",
    "by-sa": "CC BY-SA",
    "by-nc": "CC BY-NC",
    "by-nd": "CC BY-ND",
    "by-nc-sa": "CC BY-NC-SA",
    "by-nc-nd": "CC BY-NC-ND",
    "cc0": "CC0",
    "pdm": "Public Domain Mark",
    "pd-usgov": "US Government work (public domain)",
}


#: The canonical codes of an open Creative Commons / public-domain licence: the only
#: ones a result may be cached or downloaded under on a rights-statement source
#: (Europeana). Exported to the TS twin through ``schema/constants.json``.
CC_CODES = frozenset(
    {"by", "by-sa", "by-nc", "by-nd", "by-nc-sa", "by-nc-nd", "cc0", "pdm"}
)

#: What a licence can ask beyond what its code names: code -> the sentence to show beside a
#: credit. Sources and reasons: ``misc/docs/design/license_conditions.md``. A reading aid;
#: the text at the result's ``license_url`` is what binds.
LICENSE_CONDITIONS = {
    "no-standalone-resale": "Do not sell it unaltered, on its own (a print, a poster), or put it on another stock site.",
    "no-standalone-distribution": "Do not pass the unaltered file on, on its own, even for free.",
    "no-trademark-use": "Do not use it as part of a trade mark, a logo, or a trade, business or service name.",
    "no-third-party-marks-on-goods": "If it shows a recognisable trade mark or logo, do not use it commercially on goods or services.",
    "no-misleading-or-offensive-use": "Do not use it in a misleading, offensive or unlawful way, above all if it shows recognisable people.",
    "no-implied-endorsement": "Do not imply that its author, its source, or a person or brand in it endorses you.",
    "no-official-insignia": "Do not use an agency's or a state's insignia, logotype or emblem without its permission.",
    "likeness-permission": "Get permission from an identifiable person before a commercial use.",
    "no-agency-staff-in-promotion": "Do not show the agency's current staff or astronauts, or name them, to promote a product or service.",
}

#: Canonical code -> the conditions that licence sets. What the code itself names (credit,
#: ``sa``, ``nc``, ``nd``) is not repeated here: the allowlist reads it from the code. A
#: cached result keeps the list it was given, so a change here needs a new
#: ``config.SEARCH_CACHE_SCHEMA``.
_CONDITIONS_OF = {
    "cc0": (),
    "pdm": (),
    # in the texts from version 3.0 on; the code names no version, so older ones get it too
    **{
        code: ("no-implied-endorsement",)
        for code in ("by", "by-sa", "by-nc", "by-nd", "by-nc-sa", "by-nc-nd")
    },
    "pexels-license": (
        "no-standalone-resale",
        "no-trademark-use",
        "no-misleading-or-offensive-use",
        "no-implied-endorsement",
    ),
    "pixabay-license": (
        "no-standalone-resale",
        "no-standalone-distribution",
        "no-trademark-use",
        "no-third-party-marks-on-goods",
        "no-misleading-or-offensive-use",
    ),
}


def license_conditions(value: "str | None") -> "list[str] | None":
    """The conditions a licence sets beyond what its code names, as
    :data:`LICENSE_CONDITIONS` codes; ``None`` when they are not known.

    >>> license_conditions("Pixabay License")[0], license_conditions("CC0 1.0")
    ('no-standalone-resale', [])
    >>> license_conditions("rs-inc-1.0") is license_conditions(None) is None  # not known, not "none"
    True
    """
    conditions = _CONDITIONS_OF.get(normalize_license(value))
    return None if conditions is None else list(conditions)


def conditions_after(
    conditions: "list[str] | None", old: "str | None", new: "str | None"
) -> "list[str] | None":
    """What a result asks once its licence ``old`` is found to be ``new``.

    ``conditions`` is what it asked before. The new licence's conditions replace the old
    one's; what the source added of its own accord stays, and so does its "not known" of a
    licence whose conditions are known. The same licence, however spelled, changes nothing.

    >>> conditions_after([], "cc0", "by"), conditions_after([], "cc0", "rs-inc-1.0")
    (['no-implied-endorsement'], None)
    >>> conditions_after(["no-official-insignia"], "pd", "by")
    ['no-implied-endorsement', 'no-official-insignia']
    >>> conditions_after(None, "pd", "cc0") is None
    True
    """
    if normalize_license(old) == normalize_license(new):
        return conditions
    before, after = license_conditions(old), license_conditions(new)
    if after is None or (conditions is None and before is not None):
        return None
    return after + [
        c for c in conditions or () if c not in (before or ()) and c not in after
    ]


def normalize_license(value: "str | None") -> "str | None":
    """Fold a provider's licence spelling onto one canonical, comparable code.

    Lower-cases, unifies separators to ``-``, strips a trailing version and a
    leading ``cc-``, then applies :data:`LICENSE_ALIASES`. Returns ``None`` for
    ``None``/blank — an absent licence is never a code.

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
    """
    if not value or not value.strip():
        return None
    value = license_from_url(value) or value  # a licence URI names its code
    code = _SEPARATORS_RE.sub("-", value.strip().lower())
    if code in LICENSE_ALIASES:  # before the version strip, which eats "cc-0"'s "-0"
        return LICENSE_ALIASES[code]
    code = _VERSION_SUFFIX_RE.sub("", code)
    if code in LICENSE_ALIASES:  # alias before de-prefixing (e.g. "cc-pdm")
        return LICENSE_ALIASES[code]
    code = _CC_PREFIX_RE.sub("", code)
    return LICENSE_ALIASES.get(code, code) or None


def display_license(value: "str | None") -> "str | None":
    """The conventional human spelling of a licence, for on-screen credit.

    Unlike :func:`normalize_license` (a canonical code for *comparison*, with
    the version stripped by design), this is for *display* — a credit line, a
    video description, an attribution card — and works on the **recorded**
    spelling rather than the normalised one, because the version is
    information a normalised code deliberately drops and a credit arguably
    should keep: ``cc-by-sa-4.0`` and a hypothetical ``cc-by-sa-3.0`` compare
    equal under :func:`normalize_license` but are not the same licence to name
    on screen.

    Recognised Creative Commons / public-domain codes (the same vocabulary
    :func:`normalize_license` produces) get the conventional spelling —
    ``"by-sa"`` → ``"CC BY-SA"``, ``"cc0"`` → ``"CC0"``, ``"pdm"`` →
    ``"Public Domain Mark"`` — with the recorded version appended if the input
    carried one. This is presentation only: an input that does not resolve to
    a known permission code is returned as recorded (whitespace collapsed,
    case and version kept), never reinterpreted — it must still fail :func:`normalize_license`'s consumers
    (e.g. :func:`illustration.schema.license_allowlist`) exactly as before.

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
    """
    if not value or not value.strip():
        return None
    value = license_from_url(value) or value  # a licence URI names its spelling
    raw = _SEPARATORS_RE.sub("-", value.strip().lower())
    if raw.startswith("rs-"):  # a rights statement: its own label, never a CC name
        statement = _VERSION_SUFFIX_RE.sub("", raw)[3:]
        if statement in _RIGHTS_STATEMENT_LABELS:
            return _RIGHTS_STATEMENT_LABELS[statement]
    if raw in LICENSE_ALIASES:
        # A whole-code alias carries no version: check it *before* the version
        # strip, which would read "cc-0" as code "cc" at version "0" -- the
        # same trap normalize_license documents.
        return _DISPLAY_NAMES[LICENSE_ALIASES[raw]]
    version_match = _VERSION_SUFFIX_RE.search(raw)
    version = (
        version_match.group(0).lstrip("-_ ").lstrip("v") if version_match else None
    )
    base = _VERSION_SUFFIX_RE.sub("", raw)
    code = normalize_license(base)
    if code in _DISPLAY_NAMES:
        name = _DISPLAY_NAMES[code]
        return f"{name} {version}" if version else name
    # Not a recognised CC/PD code: present the provider's own spelling as
    # recorded (whitespace collapsed), rather than inventing a CC-style name
    # for something that isn't one. Verbatim, not re-cased and not
    # version-stripped: "GFDL 1.3", "MIT", "PD-US-expired", "CC BY-SA 3.0 DE"
    # are already human spellings, and re-casing or dropping the version
    # would lose exactly the information a credit line needs.
    return " ".join(value.split())


# Loose signal words that a piece of free text is *naming* a licence /
# rights status, rather than just crediting an author. Deliberately broad
# (word-boundary matched, case-insensitive). Note which way the error runs: a
# *false positive* here ("© Jane Doe" counts as a mention) is what lets a
# licence-less credit through an audit, so this generic signal is only the
# fallback in :func:`illustration.schema.check_attributions` -- for the CC BY
# family, which legally requires the licence to be named, that audit asks
# :func:`licenses_named` for the *specific* licence instead.
_LICENSE_MENTION_RE = re.compile(
    r"©|\b(cc0|cc|creative\s+commons|public\s+domain|copyright|licen[cs]e|"
    r"all\s+rights\s+reserved)\b",
    re.IGNORECASE,
)


def mentions_license(attribution: "str | None") -> bool:
    """Whether ``attribution`` appears to name a licence or rights status.

    A soft, presentation-side audit signal for
    :func:`illustration.schema.check_attributions` — CC BY / CC BY-SA require
    the licence to be identified in the credit, and some providers' raw
    attribution text (notably Wikimedia Commons' ``extmetadata.Attribution``,
    illustration#22) is sometimes just the author's name with no licence
    mentioned at all, even when the file's ``license``/``license_url`` fields
    are populated and correct. This never changes what a licence *is* — it
    only flags text that does not visibly say what it is, for a caller to
    review or fall back on ``author``/``license``/``license_url`` themselves.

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
    """
    return bool(attribution) and bool(_LICENSE_MENTION_RE.search(attribution))


# Long-form Creative Commons element names -> the short tokens of a code.
_CC_LONG_FORMS = (
    (re.compile(r"creative[\s-]+commons", re.I), "cc"),
    (re.compile(r"attribution", re.I), "by"),
    (re.compile(r"share[\s-]?alike", re.I), "sa"),
    (re.compile(r"non[\s-]?commercial", re.I), "nc"),
    (re.compile(r"no[\s-]?deriv(?:ative)?s?", re.I), "nd"),
)
# A CC code as written in running text: "CC BY-SA 4.0", "cc-by-nc-nd",
# "CC0", "CC Zero", "CC PDM". The by-family elements must follow "by".
_CC_CODE_IN_TEXT_RE = re.compile(
    r"\bcc[-\s]*(by(?:[-\s]+(?:nc|nd|sa)\b)*|0|zero|pdm)\b", re.I
)
_PUBLIC_DOMAIN_RE = re.compile(r"\bpublic[\s-]+domain\b", re.I)


def licenses_named(text: "str | None") -> "set[str]":
    """The canonical codes (as :func:`normalize_license` spells them) of every
    Creative Commons / public-domain licence that ``text`` names.

    Unlike :func:`mentions_license` ("does this text talk about rights at
    all?"), this says *which* licence a credit line identifies, so an audit can
    tell "names CC BY-SA" from "names some other licence" or "just says ©".
    Long forms are folded first ("Creative Commons Attribution-ShareAlike" ->
    ``by-sa``); versions are ignored, as in :func:`normalize_license`.

    >>> sorted(licenses_named("Alice / CC BY-SA 4.0, via Wikimedia Commons"))
    ['by-sa']
    >>> sorted(licenses_named("Creative Commons Attribution-NonCommercial 4.0"))
    ['by-nc']
    >>> sorted(licenses_named("Rembrandt / Public domain; CC0 1.0"))
    ['cc0', 'pdm']
    >>> licenses_named("© Jane Doe"), licenses_named(None)
    (set(), set())
    """
    if not text:
        return set()
    for pattern, short in _CC_LONG_FORMS:
        text = pattern.sub(short, text)
    codes = {
        normalize_license("cc-" + re.sub(r"[-\s]+", "-", m.group(1)))
        for m in _CC_CODE_IN_TEXT_RE.finditer(text)
    }
    if _PUBLIC_DOMAIN_RE.search(text):
        codes.add("pdm")
    return {c for c in codes if c}


def _by_family(code: "str | None") -> str:
    """``"by-sa-3.0-de"`` -> ``"by-sa"``: the permission elements a credit
    line has to identify; ``""`` outside the CC BY family."""
    elements = []
    for token in (code or "").split("-"):
        if token not in ("by", "nc", "nd", "sa"):
            break
        elements.append(token)
    return "-".join(elements) if elements[:1] == ["by"] else ""


def attribution_names_license(
    attribution: "str | None",
    license: "str | None",
    *,
    license_url: "str | None" = None,
) -> bool:
    """Whether ``attribution`` identifies ``license`` well enough to render.

    The one rule, shared by :func:`illustration.schema.check_attributions`
    (the audit) and the providers that compose credits (illustration#48), so
    the two cannot disagree. For the CC BY family the credit must name *that*
    licence (:func:`licenses_named`) or contain ``license_url``: "© Jane Doe",
    "Public domain", or a different CC code do not count. For any other
    licence the looser :func:`mentions_license` signal is used.

    >>> attribution_names_license("Jane Doe / CC BY-SA 4.0", "cc-by-sa-4.0")
    True
    >>> attribution_names_license("© Jane Doe", "cc-by-sa-4.0")
    False
    >>> attribution_names_license("CC BY Jane", "cc-by-nc-4.0")  # drops NC
    False
    """
    family = _by_family(normalize_license(license))
    if family:
        if license_url and attribution and license_url in attribution:
            return True
        return family in {_by_family(c) for c in licenses_named(attribution)}
    return mentions_license(attribution)
