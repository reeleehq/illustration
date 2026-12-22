"""Export the Python SSOT as committed JSON for the TypeScript twin (``ts/``).

``illustration`` ships twice: as this Python package and as the npm package
``illustration-search`` (``ts/``), which runs the same ``search()`` in a browser.
The two must agree on the result schema, the rights record, the licence
vocabulary, every provider's request vocabulary, and what each provider's
payload normalises into. None of that is re-authored on the TypeScript side:
this module writes it out as JSON, the TS build generates its types from the
schema and reads the registries as data, and its parity tests replay the
fixtures below and assert the same output byte for byte.

What lands in ``<out_dir>``:

- ``image-result.schema.json`` — :class:`~illustration.schema.ImageResult` as
  JSON Schema (the codegen input for the Zod type).
- ``media-result.schema.json`` — the discriminated union of
  :class:`~illustration.schema.ImageResult` and
  :class:`~illustration.schema.VideoResult` (``oneOf`` plus a ``media_type``
  discriminator mapping). ``image-result.schema.json`` stays the image contract
  on its own, and is what the TS twin generates from.
- ``sources.json`` — one record per registered source: endpoint, parameter
  names, paging caps, fixed params, auth style, canonical→native parameter
  names, and its :class:`~illustration.base.SourceInfo`.
- ``constants.json`` — ``RIGHTS_FIELDS``, the licence alias and condition tables, the default
  allowlist, façade defaults, credential lookups, and licence-normalisation
  cases (input → canonical code) the TS port must reproduce.
- ``fixtures/<source>.expected.json`` — derived from the hand-authored
  ``fixtures/<source>.payload.json`` (shared with ``conftest.py``): the
  normalised results, canonical→native translations for a fixed set of filter
  combinations, query/paging params, and the per-page clamp.

``tests/test_schema_export.py`` pins the committed directory to a fresh export,
so a schema or provider change that forgets to run ``illustration export-schema``
fails CI here, before the TS side can drift.

>>> from illustration.schema_export import CANONICAL_REQUEST_CASES
>>> all(isinstance(case, dict) for case in CANONICAL_REQUEST_CASES)
True
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from illustration.base import RetrievalSource, per_page_for
from illustration.config import (
    DFLT_LICENSE_ALLOWLIST,
    DFLT_N,
    DFLT_SOURCES,
    DFLT_VIDEO_SOURCES,
    HTTP_TIMEOUT,
    MAX_PAGES,
)
from illustration.credentials import (
    PROVIDER_CONSOLE_URLS,
    PROVIDER_ENV_VARS,
    credential_name,
)
from illustration.facade import _CANONICAL_PARAMS
from illustration.licensing import (
    CC_CODES,
    LICENSE_CONDITIONS,
    _CONDITIONS_OF,
    conditions_after,
    _DISPLAY_NAMES,
    LICENSE_ALIASES,
    _RIGHTS_STATEMENT_LABELS,
    RESTRICTION_TOKENS,
    attribution_names_license,
    display_license,
    license_conditions,
    license_from_url,
    license_jurisdiction,
    licenses_named,
    mentions_license,
    normalize_license,
)
from illustration.providers.wikimedia import COMMONS_RESTRICTIONS, WikimediaSource
from illustration.providers.wikimedia import _conditions as _commons_conditions
from illustration.registry import get_source, list_sources
from illustration.schema import (
    _MEDIA_ADAPTER,
    RIGHTS_FIELDS,
    ImageResult,
)

__all__ = [
    "export_schema",
    "CANONICAL_REQUEST_CASES",
    "QUERY_CASES",
    "COMMONS_QUERY_CASES",
    "LICENSE_CASES",
    "LICENSE_URL_CASES",
    "ATTRIBUTION_CASES",
    "FIXTURE_QUERY",
]

#: The query every fixture is normalised under (it lands in ``ImageResult.query``).
FIXTURE_QUERY = "stormy harbour"

#: Filter combinations every source translates in its fixture. Chosen to hit
#: every canonical parameter, every ``choices`` guard (a valid and an invalid
#: value), a boolean coercion in both states, and the empty case.
CANONICAL_REQUEST_CASES: tuple[Mapping[str, Any], ...] = (
    {},
    {
        "orientation": "landscape",
        "size": "large",
        "safe": True,
        "license_type": "commercial",
        "color": "blue",
        "content_type": "photo",
    },
    {"orientation": "portrait", "size": "medium", "content_type": "illustration"},
    {"orientation": "square", "size": "small", "content_type": "vector"},
    {"safe": False},
    {"orientation": "diagonal", "size": "huge", "content_type": "hologram"},
    {"license_type": "all-cc", "color": "#ff0000"},
)

#: ``(query, page, per_page)`` triples every source builds query params for.
#: The ``Category:`` and ``File:`` forms exercise Wikimedia's routing; the
#: others are plain paging.
QUERY_CASES: tuple[tuple[str, int, int], ...] = (
    ("stormy harbour", 1, 10),
    ("stormy harbour", 3, 5),
    ("Category:Ships at dusk", 1, 20),
    ("File:Stormy Harbour.jpg|File:Dusk Pier.jpg", 1, 10),
)

#: The same for the Commons sources only: what a lookup by exact titles sends.
COMMONS_QUERY_CASES: tuple[tuple[str, int, int], ...] = (
    ("file:stormy_harbour.jpg| Dusk  Pier.jpg |File:Stormy Harbour.jpg|", 1, 1),
    ("File:a.jpg|Image:b.jpg|file :c.jpg|File:A.jpg", 1, 5),
    # Commons does not capitalise Georgian; "ß" has no one-letter capital.
    ("File:\u10d0. \u10de.jpg|File:\u00dfa.jpg|File:SSa.jpg", 1, 5),
    (
        "File:Cafe\u0301.jpg|File:Caf\u00e9.jpg|File:a\u00a0b.jpg|File:a\u0085b.jpg",
        1,
        5,
    ),
    ("File:|||", 1, 5),
    ("|".join(f"File:Pier {k}.jpg" for k in range(60)), 1, 2),
    ("|".join(f"File:Pier {k}.jpg" for k in range(60)), 2, 2),
)

#: ``n`` values whose per-page clamp every source records.
PER_PAGE_CASES: tuple[int, ...] = (1, 3, 10, 50, 500)

#: Licence spellings the TS ``normalizeLicense`` must fold identically.
LICENSE_CASES: tuple[str | None, ...] = (
    None,
    "",
    "   ",
    "by-sa",
    "BY",
    "  BY  ",
    "cc0",
    "CC0 1.0",
    "cc-0",
    "cc-zero",
    "cc-by-sa-4.0",
    "CC BY-SA 4.0",
    "cc-by-nc-nd-2.0",
    "cc_by_3.0",
    "Pexels License",
    "Pixabay License",
    "PD-USGov",
    "public domain",
    "Public Domain Mark",
    "pdm",
    "cc-pdm",
    "sampling+",
    "by-nc",
    "CC-BY-SA-v2.5",
)

_CC = "http://creativecommons.org"
_RS = "http://rightsstatements.org/vocab"

#: Licence and rights-statement URIs the TS ``licenseFromUrl``, ``normalizeLicense``
#: and ``displayLicense`` must read identically: every spelling a deed or a record
#: uses, each rights statement, and the look-alikes and hidden restrictions that
#: must never fold onto an open code.
LICENSE_URL_CASES: tuple[str | None, ...] = (
    None,
    "",
    f"{_CC}/licenses/by/4.0/",
    f"{_CC}/licenses/by/3.0/de/",
    f"{_CC}/licenses/by/3.0/de/deed.en",
    f"{_CC}/licenses/by/2.0/en-gb/legalcode",
    f"{_CC}/licenses/by-nc/2.0/nl",
    "https://www.creativecommons.org/licenses/by-sa/4.0/deed.en",
    f"{_CC}/licenses/by-nc/4.0",
    f"{_CC}/licenses/by-nd/2.5/",
    f"{_CC}/licenses/by-nc-sa/4.0/",
    f"{_CC}/licenses/by-nc-nd/4.0/",
    f"{_CC}/licenses/BY-SA/4.0/",
    f"{_CC}/publicdomain/zero/1.0/",
    f"{_CC}/publicdomain/zero/1.0/deed.nl",
    f"{_CC}/publicdomain/mark/1.0/",
    f"{_CC}/licenses/by/4.0/legalcode",
    f"{_CC}/licenses/by-sa/3.0/de/legalcode",
    f"{_CC}/licenses/by/2.0/en-gb/",
    f"{_CC}/licenses/by-sa/4.0/deed.zh-hans",
    "  http://creativecommons.org/licenses/by/4.0/  ",
    "PD-USGov",
    "pd-usgov",
    *(
        f"{scheme}://rightsstatements.org/vocab/{name}/1.0/"
        for scheme in ("http", "https")
        for name in (
            "InC",
            "InC-EDU",
            "InC-NC",
            "InC-RUU",
            "InC-OW-EU",
            "NoC-CR",
            "NoC-NC",
            "NoC-OKLR",
            "NoC-US",
            "CNE",
            "UND",
            "NKC",
        )
    ),  # fmt: skip
    f"{_CC}/licenses/by-xx/4.0/",
    f"{_CC}/licenses/sa/4.0/",
    f"{_CC}/licenses/by-nc-by/4.0/x/y",
    f"{_CC}/publicdomain/other/1.0/",
    "https://example.org/licenses/by/4.0/",
    f"{_CC}/licenses/by/",
    "http://rightsstatements.org/",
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
    "http://creativecommon\u017f.org/licenses/by/4.0/",  # long s
    f"{_CC}/publicdomain/mar\u212a/1.0/",  # Kelvin sign
    f"{_CC}/licenses/by/\uff14.0/",  # full-width digit
)

#: ``(raw credit, author, licence short name, licence, licence url)`` for the Commons
#: credit composer and the licence-naming rules the TS twin must read identically:
#: the uploader's wording kept or extended, a bare author, "via Wikimedia Commons",
#: non-ASCII neighbours of a CC code, case-folding, the long s.
ATTRIBUTION_CASES: tuple[
    tuple[str | None, str | None, str | None, str | None, str | None], ...
] = (
    (None, None, None, None, None),
    ("", "Alice", "CC BY-SA 4.0", "cc-by-sa-4.0", None),
    (
        "Alice / CC BY-SA 4.0, via Wikimedia Commons",
        "Alice",
        "CC BY-SA 4.0",
        "cc-by-sa-4.0",
        None,
    ),
    ("Use freely, credit ACME", "Bob", "CC BY 4.0", "cc-by-4.0", None),
    ("Use freely, credit ACME", None, None, None, None),
    ("Carol, via Wikimedia Commons", "Carol", "Public domain", "pd", None),
    ("Via Wikimedia Commons", None, "CC0", "cc0", None),
    ("Weiß", "WEISS", "CC BY 4.0", "cc-by-4.0", None),
    ("© Jane Doe", "Jane Doe", "CC BY-SA 4.0", "cc-by-sa-4.0", None),
    ("Jane / CC BY-NC 4.0", "Jane", "CC BY-SA 4.0", "cc-by-sa-4.0", None),
    (
        "Jane, see https://creativecommons.org/licenses/by/4.0",
        "Jane",
        "CC BY 4.0",
        "cc-by-4.0",
        "https://creativecommons.org/licenses/by/4.0",
    ),
    (
        "Jane / Creative Commons Attribution-ShareAlike 4.0",
        "Jane",
        "CC BY-SA 4.0",
        "cc-by-sa-4.0",
        None,
    ),
    ("éCC BY-SA", "Jane", "CC BY-SA 4.0", "cc-by-sa-4.0", None),
    ("CC BY-SAé", "Jane", "CC BY-SA 4.0", "cc-by-sa-4.0", None),
    ("Rembrandt / Public domain; CC0 1.0", "Rembrandt", "CC0 1.0", "cc0", None),
    ("Jane / copyright holder", "Jane", "GFDL 1.3", "gfdl", None),
    ("Jane", "Jane", "GFDL 1.3", "gfdl", None),
    (
        "Jane Doe  /  cc by-nc-nd 3.0 ",
        "Jane Doe",
        "CC BY-NC-ND 3.0",
        "cc-by-nc-nd-3.0",
        None,
    ),
    ("Jane, via Wikimedia", "Jane", "CC BY 4.0", "cc-by-4.0", None),
    ("Jane —via wikimedia commons.", "Jane", "CC BY 4.0", "cc-by-4.0", None),
    ("ſhare-alike CC BY-SA", "Jane", "CC BY-SA 4.0", "cc-by-sa-4.0", None),
)


def _attribution_record(case: tuple) -> dict:
    from illustration.providers.wikimedia import _attribution

    raw, author, short, lic, url = case
    return {
        "raw": raw,
        "author": author,
        "license_short": short,
        "license": lic,
        "license_url": url,
        "composed": _attribution(raw, author, short, license=lic, license_url=url),
        "mentions": mentions_license(raw),
        "named": sorted(licenses_named(raw)),
        "names_license": attribution_names_license(raw, lic or short, license_url=url),
    }


def export_schema(
    out_dir: "str | Path | None" = None,
    *,
    sources: "Iterable[str] | None" = None,
) -> list[Path]:
    """Write the JSON contract under ``out_dir``; return the paths written.

    ``out_dir`` defaults to the ``schema/`` directory of *this checkout* (the
    one holding the hand-authored ``fixtures/*.payload.json``). This is
    repository tooling: with no checkout — an installed wheel, or a directory
    with no payload fixtures — it refuses rather than scattering a partial
    ``schema/`` tree wherever the shell happens to be.

    ``sources`` defaults to every registered source. A source with no
    ``fixtures/<name>.payload.json`` gets no expected-fixture file (its
    registry record is still written), so a provider can be registered before
    its canned payload exists, but the TS parity suite will then have nothing
    to replay for it. A video source is exported like an image one: its
    fixture holds ``VideoResult``\\ s.
    """
    out = _resolve_out_dir(out_dir)
    fixtures_dir = out / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    names = list(sources) if sources is not None else list_sources()

    written = [
        _write(out / "image-result.schema.json", ImageResult.model_json_schema()),
        _write(out / "media-result.schema.json", _media_result_schema()),
        _write(
            out / "sources.json",
            [
                _source_record(
                    get_source(n),
                    ts_twin=(fixtures_dir / f"{n}.payload.json").exists(),
                )
                for n in names
            ],
        ),
        _write(out / "constants.json", _constants()),
    ]
    for name in names:
        payload_path = fixtures_dir / f"{name}.payload.json"
        if not payload_path.exists():
            continue
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
        written.append(
            _write(
                fixtures_dir / f"{name}.expected.json",
                _fixture_record(get_source(name), payload),
            )
        )
    return written


def _media_result_schema() -> dict:
    """The ``ImageResult | VideoResult`` union as JSON Schema, with its discriminator.

    Pydantic's callable discriminator emits a bare ``oneOf``; the mapping is
    added here so a generator (Zod, OpenAPI tooling) can pick the branch from
    ``media_type``. A payload without the tag is an image, so the image branch
    declares ``media_type`` as an optional property defaulting to ``"image"``.
    """
    schema = _MEDIA_ADAPTER.json_schema()
    defs = schema["$defs"]
    defs["ImageResult"]["properties"]["media_type"] = {
        "const": "image",
        "default": "image",
        "type": "string",
    }
    # The tag must be present on the video branch, or an untagged payload
    # matches both branches (and a Zod discriminated union needs the key).
    defs["VideoResult"]["required"] = [*defs["VideoResult"]["required"], "media_type"]
    return {
        "title": "MediaResult",
        **schema,
        "discriminator": {
            "propertyName": "media_type",
            "mapping": {
                "image": "#/$defs/ImageResult",
                "video": "#/$defs/VideoResult",
            },
        },
    }


def _resolve_out_dir(out_dir: "str | Path | None") -> Path:
    if out_dir is not None:
        return Path(out_dir)
    checkout = Path(__file__).resolve().parent.parent / "schema"
    if not any(checkout.glob("fixtures/*.payload.json")):
        raise FileNotFoundError(
            "export-schema is repository tooling: no schema/fixtures/*.payload.json "
            f"next to this package ({checkout}). Run it from a checkout of "
            "reeleehq/illustration, or pass out_dir explicitly."
        )
    return checkout


# --- records ------------------------------------------------------------------


def _source_record(src: RetrievalSource, *, ts_twin: bool) -> dict:
    """Everything about a source that is declared rather than coded.

    ``ts_twin`` says the TS package has a provider for it: true exactly when a
    canned payload fixture exists (the parity suite's input). A source without
    one is Python-only, and the TS registry must not list it (#77).
    """
    return {
        "name": src.name,
        "ts_twin": ts_twin,
        "endpoint": src.endpoint,
        "query_param": src.query_param,
        "page_param": src.page_param,
        "per_page_param": src.per_page_param,
        "max_per_page": src.max_per_page,
        "min_per_page": src.min_per_page,
        "fixed_params": dict(src.fixed_params),
        "api_user_agent": src.api_user_agent,
        "auth": _auth_record(src),
        "params": {
            name: _param_record(src.param_map.get(name)) for name in _CANONICAL_PARAMS
        },
        "info": src.info.to_dict(),
        "env_var": PROVIDER_ENV_VARS.get(credential_name(src.name)),
        "console_url": PROVIDER_CONSOLE_URLS.get(credential_name(src.name)),
    }


def _auth_record(src: RetrievalSource) -> dict:
    """How the key travels, derived from the hooks rather than declared twice."""
    probe = "PROBE-KEY"
    headers = src._auth_headers(probe)
    params = src._auth_params(probe)
    if headers:
        (name, value), *_ = headers.items()
        return {"kind": "header", "name": name, "format": value.replace(probe, "{key}")}
    if params:
        (name, value), *_ = params.items()
        return {
            "kind": "query",
            "name": name,
            "format": str(value).replace(probe, "{key}"),
        }
    return {"kind": "none", "name": None, "format": None}


def _param_record(spec: Any) -> "dict | None":
    """A canonical parameter's native name and guard; ``None`` when unsupported.

    ``coerce`` is a function and cannot be exported; the fixture's request
    cases are what pin its behaviour on the other side.
    """
    if spec is None:
        return None
    if isinstance(spec, str):
        return {"name": spec, "choices": None, "coerce": False}
    if isinstance(spec, Mapping):
        choices = spec.get("choices")
        return {
            "name": spec.get("name"),
            "choices": sorted(choices) if choices is not None else None,
            "coerce": callable(spec.get("coerce")),
        }
    if callable(spec):
        return {"name": None, "choices": None, "coerce": True}
    raise TypeError(f"unexportable param_map spec: {spec!r}")


#: What Commons may write as a file's ``Restrictions``, and what it must not be taken for.
_COMMONS_CASES = [
    ("pd", None),
    ("pd", ""),
    ("pd", "insignia|trademarked"),
    ("by-sa", " Personality | personality"),
    ("pd", "insignia|nazi"),
    ("pd", "constructor"),
    ("pd", ["insignia"]),
    ("pd", 5),
    ("pd", 0),
    ("pd", []),
    ("rs-inc-1.0", "insignia"),
    (None, None),
]

#: A result's conditions, its licence, and the one a ``resolve()`` finds.
_CONDITIONS_AFTER_CASES = [
    ([], "cc0", "rs-inc-1.0"),
    ([], "cc0", "by"),
    (["no-official-insignia"], "pd", "pd"),
    (["no-official-insignia"], "pd", "by"),
    (["no-implied-endorsement"], "by", "cc0"),
    (None, "pd", "pd"),
    (None, "pd", "cc0"),
    (["no-official-insignia"], "PD-USGov", "PD-USGov"),
    ([], "by", "cc-by-4.0"),
    (None, "rs-inc-1.0", "cc0"),
    (None, None, "by"),
]


def _constants() -> dict:
    return {
        "rights_fields": list(RIGHTS_FIELDS),
        "canonical_params": list(_CANONICAL_PARAMS),
        "license_aliases": dict(LICENSE_ALIASES),
        # The display and cacheability tables are data the TS twin reads, not copies (#77).
        "license_display_names": dict(_DISPLAY_NAMES),
        "rights_statement_labels": dict(_RIGHTS_STATEMENT_LABELS),
        "cc_codes": sorted(CC_CODES),
        "license_conditions": dict(LICENSE_CONDITIONS),
        "conditions_of_license": {k: list(v) for k, v in _CONDITIONS_OF.items()},
        "commons_restrictions": dict(COMMONS_RESTRICTIONS),
        "commons_restriction_cases": [
            {
                "license": code,
                "input": marks,
                "conditions": _commons_conditions(code, marks),
            }
            for code, marks in _COMMONS_CASES
        ],
        "conditions_after_cases": [
            {
                "before": before,
                "old": old,
                "new": new,
                "conditions": conditions_after(before, old, new),
            }
            for before, old, new in _CONDITIONS_AFTER_CASES
        ],
        "restriction_tokens": sorted(RESTRICTION_TOKENS),
        "default_license_allowlist": sorted(DFLT_LICENSE_ALLOWLIST),
        "defaults": {
            "n": DFLT_N,
            "sources": list(DFLT_SOURCES),
            "video_sources": list(DFLT_VIDEO_SOURCES),
            "max_pages": MAX_PAGES,
            "http_timeout_s": HTTP_TIMEOUT,
        },
        "provider_env_vars": dict(PROVIDER_ENV_VARS),
        "provider_console_urls": dict(PROVIDER_CONSOLE_URLS),
        "license_normalization_cases": [
            {
                "input": value,
                "output": normalize_license(value),
                "display": display_license(value),
                "conditions": license_conditions(value),
            }
            for value in LICENSE_CASES
        ],
        "attribution_cases": [_attribution_record(c) for c in ATTRIBUTION_CASES],
        "license_url_cases": [
            {
                "input": value,
                "license_from_url": license_from_url(value),
                "normalized": normalize_license(value),
                "display": display_license(value),
                "jurisdiction": license_jurisdiction(value),
            }
            for value in LICENSE_URL_CASES
        ],
    }


def _fixture_record(src: RetrievalSource, payload: Mapping[str, Any]) -> dict:
    """What this package makes of a canned payload and of each request case."""
    expected = []
    for item in src._items(payload):
        result = src._safe_normalize(item, query=FIXTURE_QUERY)
        if result is not None:
            expected.append(result.model_dump(mode="json"))
    requests = []
    for case in CANONICAL_REQUEST_CASES:
        native, dropped = src._translate(case)
        requests.append({"canonical": dict(case), "native": native, "dropped": dropped})
    return {
        "query": FIXTURE_QUERY,
        "expected": expected,
        "requests": requests,
        "query_params": [
            {
                "query": query,
                "page": page,
                "per_page": per_page,
                "params": src._query_params(query, page=page, per_page=per_page),
            }
            for query, page, per_page in (
                *QUERY_CASES,
                *(COMMONS_QUERY_CASES if isinstance(src, WikimediaSource) else ()),
            )
        ],
        "per_page": [
            {"n": n, "per_page": per_page_for(src, n)} for n in PER_PAGE_CASES
        ],
    }


# --- io -------------------------------------------------------------------------


def _write(path: Path, obj: Any) -> Path:
    """Write ``obj`` as deterministic JSON (sorted keys, stable formatting)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path
