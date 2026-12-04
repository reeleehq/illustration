"""Tests for licence-code normalisation and the gate it feeds (offline, free).

Two halves, and the second is the one that matters. The first checks that the
four provider vocabularies fold onto one code. The second checks the safety
invariant in the other direction: normalisation must never turn a restricted
licence into an allowed one. A permissive bug here ships someone else's
non-commercial photograph into a commercial video.
"""

import pytest

from illustration.config import DFLT_LICENSE_ALLOWLIST
from illustration.licensing import (
    LICENSE_ALIASES,
    RESTRICTION_TOKENS,
    display_license,
    mentions_license,
    normalize_license,
)
from illustration.providers.openverse import OpenverseSource
from illustration.providers.pexels import PexelsSource
from illustration.providers.pixabay import PixabaySource
from illustration.providers.wikimedia import WikimediaSource
from illustration.schema import ImageResult, license_allowlist


# --- normalisation ----------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        # Openverse already speaks the canonical dialect
        ("by-sa", "by-sa"),
        ("cc0", "cc0"),
        ("pdm", "pdm"),
        # Wikimedia's `License` and its `LicenseShortName` fallback
        ("cc-by-sa-4.0", "by-sa"),
        ("CC BY-SA 4.0", "by-sa"),
        ("cc-by-3.0", "by"),
        ("CC0 1.0", "cc0"),
        ("public domain", "pdm"),
        ("PD", "pdm"),
        # single-licence providers
        ("Pixabay License", "pixabay-license"),
        ("Pexels License", "pexels-license"),
        # whitespace / case / separators
        ("  BY  ", "by"),
        ("CC_BY_SA_4.0", "by-sa"),
        # absent stays absent — an unlicensed hit is never a code
        (None, None),
        ("", None),
        ("   ", None),
    ],
)
def test_normalize_license(raw, expected):
    assert normalize_license(raw) == expected


def test_unknown_code_is_left_alone_not_guessed():
    # Unrecognised means "not allowed", which requires the code to survive
    # unchanged rather than being coerced toward something familiar.
    assert normalize_license("PD-US-expired") == "pd-us-expired"
    assert normalize_license("some-bespoke-museum-terms") == "some-bespoke-museum-terms"


# --- display (issue #24) ----------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        # Wikimedia's dialect -- version survives, it's the whole point
        ("cc-by-sa-4.0", "CC BY-SA 4.0"),
        ("CC BY-SA 4.0", "CC BY-SA 4.0"),
        ("cc-by-3.0", "CC BY 3.0"),
        ("CC0 1.0", "CC0 1.0"),
        # Openverse's canonical-looking dialect -- no version was recorded
        ("by-sa", "CC BY-SA"),
        ("cc0", "CC0"),
        ("pdm", "Public Domain Mark"),
        # public-domain spellings
        ("pd", "Public Domain Mark"),
        ("public domain", "Public Domain Mark"),
        # restrictions display too -- this is presentation, not a gate
        ("cc-by-nc-nd-4.0", "CC BY-NC-ND 4.0"),
        ("by-nc", "CC BY-NC"),
        # single-licence providers: not a CC/PD code, shown as recorded
        ("Pixabay License", "Pixabay License"),
        ("Pexels License", "Pexels License"),
        # whole-code aliases: the trailing "-0" of "cc-0" is not a version
        ("cc-0", "CC0"),
        ("cc-zero", "CC0"),
        ("cc-pdm", "Public Domain Mark"),
        # unrecognised codes keep their recorded case AND version
        ("GFDL 1.3", "GFDL 1.3"),
        ("MIT", "MIT"),
        ("PD-US-expired", "PD-US-expired"),
        ("pd-old-70", "pd-old-70"),
        ("CC BY-SA 3.0  DE", "CC BY-SA 3.0 DE"),
        # absent stays absent
        (None, None),
        ("", None),
    ],
)
def test_display_license(raw, expected):
    assert display_license(raw) == expected


def test_display_license_never_launders_an_unrecognised_code_into_valid():
    # display_license must never change what normalize_license/license_allowlist
    # think of a code -- it only ever changes how it is shown.
    for raw in ("PD-US-expired", "some-bespoke-museum-terms"):
        shown = display_license(raw)
        assert shown is not None
        # still fails the gate exactly as before, unaffected by display_license
        # having been called
        assert license_allowlist(
            [ImageResult(provider="p", id="1", url="u", license=raw)]
        ) == []


def test_every_alias_key_displays_as_its_canonical_name():
    # Drift guard on the *keys* of LICENSE_ALIASES, not just its values:
    # "cc-0" was displayed as "Cc" because display_license stripped its "-0"
    # as a version before consulting the alias table.
    from illustration.licensing import _DISPLAY_NAMES

    for alias, code in LICENSE_ALIASES.items():
        assert display_license(alias) == _DISPLAY_NAMES[code], alias


def test_display_license_keys_are_normalize_license_values():
    # _DISPLAY_NAMES is only useful if every canonical code normalize_license
    # can actually produce has a spelling -- catch drift between the two
    # tables the same way test_every_alias_key_is_reachable catches drift in
    # LICENSE_ALIASES.
    from illustration.licensing import _DISPLAY_NAMES

    produced_codes = {normalize_license(v) for v in LICENSE_ALIASES.values()} | {
        "by", "by-sa", "by-nc", "by-nd", "by-nc-sa", "by-nc-nd",
    }
    missing = produced_codes - set(_DISPLAY_NAMES)
    assert not missing, f"canonical code(s) with no display spelling: {missing}"


# --- mentions_license (illustration#22) --------------------------------------


@pytest.mark.parametrize(
    "attribution,expected",
    [
        ("Alice / CC BY-SA 4.0, via Wikimedia Commons", True),
        ("Public domain, via Wikimedia Commons", True),
        ("Joost Evers / Anefo / CC0, via Wikimedia Commons", True),
        ("Rembrandt / Public domain, via Wikimedia Commons", True),
        ("Copyright 2020 Jane Doe, all rights reserved", True),
        ("© Jane Doe", True),
        # illustration#22's real fixture: bare author names, no licence
        ("EliziR", False),
        ("Norman Bruderhofer", False),
        ("Roger Carvell", False),
        # custom wording that still names no licence
        ("Use freely, credit ACME", False),
        (None, False),
        ("", False),
    ],
)
def test_mentions_license(attribution, expected):
    assert mentions_license(attribution) is expected


# --- the safety invariant ---------------------------------------------------

RESTRICTED = [
    "by-nc",
    "by-nd",
    "by-nc-sa",
    "by-nc-nd",
    "cc-by-nc-4.0",
    "cc-by-nd-4.0",
    "CC BY-NC-SA 3.0",
    "cc-by-nc-nd-4.0",
    "sampling",
    "nc-sampling+",
]


@pytest.mark.parametrize("raw", RESTRICTED)
def test_normalisation_never_drops_a_restriction_token(raw):
    normalized = normalize_license(raw)
    present = {t for t in RESTRICTION_TOKENS if t in raw.lower().split("-")}
    assert present, f"fixture {raw!r} carries no restriction token to preserve"
    assert present <= set(normalized.split("-"))


@pytest.mark.parametrize("raw", RESTRICTED)
def test_restricted_licences_never_pass_the_default_gate(raw):
    r = ImageResult(provider="p", id="1", url="u", license=raw)
    assert license_allowlist([r]) == []


def test_no_alias_maps_a_restricted_code_onto_a_permissive_one():
    # The alias table is the one place a human judgement could widen the gate.
    for source, target in LICENSE_ALIASES.items():
        restricted = {t for t in RESTRICTION_TOKENS if t in source.split("-")}
        assert not restricted, f"alias {source!r} -> {target!r} launders a restriction"


# --- the gate, against what the providers actually emit ---------------------


def _hits(source, session, payload, **kw):
    return source(session=session({1: payload})).search("harbour", n=1, **kw)


def test_every_builtin_providers_own_vocabulary_passes_the_default_gate(
    make_session, openverse_payload, wikimedia_payload, pixabay_payload, pexels_payload
):
    """The #13 regression: two of four providers used to gate to []."""
    openverse = _hits(OpenverseSource, make_session, openverse_payload)
    wikimedia = _hits(WikimediaSource, make_session, wikimedia_payload)
    pixabay = _hits(PixabaySource, make_session, pixabay_payload, api_key="k")
    pexels = _hits(PexelsSource, make_session, pexels_payload, api_key="k")
    for name, hits in [
        ("openverse", openverse),
        ("wikimedia", wikimedia),
        ("pixabay", pixabay),
        ("pexels", pexels),
    ]:
        assert hits, f"{name} fixture produced no hits"
        assert license_allowlist(hits) == hits, (
            f"{name} emits {hits[0].license!r}, which the default allowlist drops"
        )


def test_default_allowlist_entries_are_written_in_canonical_form():
    # Entries are normalised on use, so a non-canonical spelling would still
    # work — but it would read as a second dialect in the SSOT.
    for entry in DFLT_LICENSE_ALLOWLIST:
        assert normalize_license(entry) == entry


def test_every_alias_key_is_reachable():
    """No alias entry may be dead code — a dead one is a silently-dropped licence.

    ``"cc-0": "cc0"`` was unreachable: the trailing-version strip ran before the
    alias lookup and turned ``cc-0`` into ``cc``, so a CC0 image spelled that way
    failed the default gate. The table is where a human records "these two
    strings name the same permissions"; an entry that never fires records
    nothing, and the failure direction is invisible (fewer hits, no error).
    """
    unreachable = {
        key: (target, normalize_license(key))
        for key, target in LICENSE_ALIASES.items()
        if normalize_license(key) != target
    }
    assert not unreachable, (
        "alias key(s) never fire — {key: (intended, actual)}: "
        f"{unreachable}. Check the transform's step order in normalize_license."
    )


# --- licence URIs (illustration#36) -------------------------------------------

_CC = "http://creativecommons.org"
_RS = "http://rightsstatements.org/vocab"

#: URI -> the canonical code it must fold to (every spelling a deed or a record uses)
_URI_CODES = {
    f"{_CC}/licenses/by/4.0/": "by",
    f"{_CC}/licenses/by/3.0/de/": "by",  # a jurisdiction port
    f"https://www.creativecommons.org/licenses/by-sa/4.0/deed.en": "by-sa",
    f"{_CC}/licenses/by-nc/4.0": "by-nc",  # no trailing slash
    f"{_CC}/licenses/by-nd/2.5/": "by-nd",
    f"{_CC}/licenses/by-nc-sa/4.0/": "by-nc-sa",
    f"{_CC}/licenses/by-nc-nd/4.0/": "by-nc-nd",
    f"{_CC}/licenses/BY-SA/4.0/": "by-sa",
    f"{_CC}/publicdomain/zero/1.0/": "cc0",
    f"{_CC}/publicdomain/zero/1.0/deed.nl": "cc0",
    f"{_CC}/publicdomain/mark/1.0/": "pdm",
}

#: rightsstatements.org ids: none may fold onto an open code
_RIGHTS_STATEMENTS = ["InC", "InC-EDU", "InC-NC", "InC-RUU", "InC-OW-EU", "NoC-CR",
                      "NoC-NC", "NoC-OKLR", "NoC-US", "CNE", "UND", "NKC"]  # fmt: skip


@pytest.mark.parametrize("uri, code", _URI_CODES.items())
def test_licence_uris_fold_onto_the_canonical_code(uri, code):
    assert normalize_license(uri) == code


@pytest.mark.parametrize("uri, code", _URI_CODES.items())
def test_licence_uris_agree_with_the_providers_own_spelling(uri, code):
    # the same licence reached by URI and by Commons' spelling is one code to the gate
    from illustration.licensing import license_from_url

    assert normalize_license(license_from_url(uri)) == code


@pytest.mark.parametrize("name", _RIGHTS_STATEMENTS)
@pytest.mark.parametrize("scheme", ["http", "https"])
def test_no_rights_statement_ever_passes_the_default_allowlist(name, scheme):
    uri = f"{scheme}://rightsstatements.org/vocab/{name}/1.0/"
    code = normalize_license(uri)
    assert code == f"rs-{name.lower()}"
    assert code not in DFLT_LICENSE_ALLOWLIST
    hit = ImageResult(provider="p", id="1", url="u", license=uri, license_url=uri)
    assert license_allowlist([hit], allow=DFLT_LICENSE_ALLOWLIST) == []
    # not even when the caller's allowlist names a spelling of an open code
    assert license_allowlist([hit], allow={"cc0", "pdm", "by", "by-sa"}) == []


def test_uri_restrictions_survive_and_fail_the_default_gate():
    for uri, code in _URI_CODES.items():
        hit = ImageResult(provider="p", id="1", url="u", license=uri)
        passes = bool(license_allowlist([hit]))
        assert passes == (code in DFLT_LICENSE_ALLOWLIST), uri
    for restricted in ("by-nc", "by-nd", "by-nc-sa", "by-nc-nd"):
        assert any(c == restricted for c in _URI_CODES.values())  # the table covers each


@pytest.mark.parametrize(
    "uri",
    [
        f"{_CC}/licenses/by-xx/4.0/",  # an element that is not a licence element
        f"{_CC}/licenses/sa/4.0/",  # not by-family
        f"{_CC}/licenses/by-nc-by/4.0/x/y",
        f"{_CC}/publicdomain/other/1.0/",
        "https://example.org/licenses/by/4.0/",  # not the CC host
        f"{_CC}/licenses/by/",  # no version
        "http://rightsstatements.org/",
    ],
)
def test_unrecognised_uris_are_not_folded_and_fail_the_gate(uri):
    from illustration.licensing import license_from_url

    assert license_from_url(uri) is None
    assert normalize_license(uri) not in DFLT_LICENSE_ALLOWLIST
    assert license_allowlist([ImageResult(provider="p", id="1", url="u", license=uri)]) == []


def test_uri_display_names():
    assert display_license(f"{_CC}/licenses/by-sa/4.0/") == "CC BY-SA 4.0"
    assert display_license(f"{_CC}/licenses/by-nc-nd/3.0/") == "CC BY-NC-ND 3.0"
    assert display_license(f"{_CC}/publicdomain/zero/1.0/") == "CC0 1.0"
    assert display_license(f"{_CC}/publicdomain/mark/1.0/") == "Public Domain Mark 1.0"
    assert display_license(f"{_RS}/InC/1.0/") == "In Copyright"
    assert display_license(f"{_RS}/NoC-NC/1.0/") == "No Copyright - Non-Commercial Use Only"
    assert display_license(f"{_RS}/CNE/1.0/") == "Copyright Not Evaluated"


def test_every_rights_statement_label_is_reachable():
    # a label that no URI reaches would record nothing (same drift guard as the aliases)
    from illustration.licensing import _RIGHTS_STATEMENT_LABELS

    reached = {display_license(f"{_RS}/{n}/1.0/") for n in _RIGHTS_STATEMENTS}
    assert reached == set(_RIGHTS_STATEMENT_LABELS.values())


@pytest.mark.parametrize(
    "uri",
    [  # restrictions hidden after the version (review of #36): none may fold to an open code
        f"{_CC}/licenses/by/4.0/nc/",
        f"{_CC}/licenses/by/4.0/nc-nd/",
        f"{_CC}/licenses/by/4.0/deed.nc-nd",
        f"{_CC}/licenses/by-sa/4.0/nd/deed.en",
        f"{_CC}/publicdomain/zero/1.0/nc/",
        f"{_CC}/licenses/by/4.0/-nc",
        f"{_CC}/licenses/by/4.0/by-nc/",
        f"{_CC}/licenses/by/4.0/\nnc",
        f"{_CC}/licenses/by/4.0/ nc",
        "http://creativecommons.org.evil.example/licenses/by/4.0/",
        "http://user@creativecommons.org/licenses/by/4.0/",
        f"{_CC}/licenses/by/4.0/?x=1",
        f"{_CC}/licenses/by/4.0/#nc",
        f"{_CC}/licenses/by/%6Ec/4.0/",
        "http://creativecommonſ.org/licenses/by/4.0/",  # long s
        f"{_CC}/publicdomain/mar\u212a/1.0/",  # Kelvin sign
        f"{_CC}/licenses/by/４.0/",  # full-width digit
    ],
)
def test_restrictions_after_the_version_and_lookalikes_never_fold_open(uri):
    from illustration.licensing import license_from_url

    assert license_from_url(uri) is None
    assert normalize_license(uri) not in DFLT_LICENSE_ALLOWLIST
    assert normalize_license(uri) not in {"by", "by-sa", "cc0", "pdm"}
    assert license_allowlist([ImageResult(provider="p", id="1", url="u", license=uri)]) == []
    assert display_license(uri) not in {"CC BY", "CC BY 4.0", "CC0 1.0", "CC BY-SA 4.0"}


@pytest.mark.parametrize(
    "uri, code",
    [
        (f"{_CC}/licenses/by/4.0/legalcode", "by"),
        (f"{_CC}/licenses/by-sa/3.0/de/legalcode", "by-sa"),
        (f"{_CC}/licenses/by-nc/3.0/de/", "by-nc"),
        (f"{_CC}/licenses/by/2.0/en-gb/", "by"),
        (f"{_CC}/licenses/by-sa/4.0/deed.zh-hans", "by-sa"),
    ],
)
def test_real_ports_legalcode_and_deed_pages_still_fold(uri, code):
    assert normalize_license(uri) == code
