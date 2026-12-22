"""The provider plugin contract: :class:`RetrievalSource`.

Each image-search provider is a small subclass implementing a few hooks; the
base class supplies the uniform behaviour (canonical→native translation,
pagination to satisfy ``n``, HTTP with a descriptive User-Agent, credential
checking, per-item normalization that never lets one bad item fail the search).
Adding a provider touches only a new subclass + one registration — never the
façade (open-closed).

A subclass declares class attributes (``name``, ``endpoint``, ``query_param``,
``page_param``, ``per_page_param``, ``max_per_page``, ``min_per_page``,
``param_map``, ``info``)
and implements three hooks: :meth:`_items`, :meth:`_normalize`, and
(if the provider needs a key) :meth:`_auth_headers`.

See ``illustration/providers/openverse.py`` for the canonical example.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from types import MappingProxyType
import re
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from illustration.config import HTTP_TIMEOUT, MAX_PAGES, user_agent
from illustration.credentials import check_requirements, resolve_api_key
from illustration.errors import ProviderError, RateLimitError
from illustration.schema import MEDIA_TYPES, ImageResult, MediaResult
from illustration.translation import make_param_translator

__all__ = ["RetrievalSource", "SourceInfo"]


@dataclass(frozen=True)
class SourceInfo:
    """Static, human-facing metadata about a source (for discovery + the gate)."""

    name: str
    description: str = ""
    requires_key: bool = False
    homepage: str | None = None
    default_cacheable: bool = True
    license_note: str = ""
    rate_limit: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    #: What the source returns: ``"image"`` or ``"video"`` (one of
    #: :data:`illustration.schema.MEDIA_TYPES`). A provider that serves both from
    #: different endpoints is two sources, e.g. ``pexels`` and ``pexels_video``,
    #: so each subclass stays single-endpoint.
    media_type: str = "image"

    def __post_init__(self):
        from illustration.schema import MEDIA_TYPES

        if self.media_type not in MEDIA_TYPES:
            raise ValueError(
                f"source {self.name!r}: media_type must be one of {MEDIA_TYPES}, "
                f"got {self.media_type!r}"
            )

    def to_dict(self) -> dict:
        from dataclasses import asdict

        return asdict(self)


def per_page_for(source: "RetrievalSource", n: int) -> int:
    """The page size to ask ``source`` for when ``n`` results are wanted.

    At least ``min_per_page`` (Pixabay rejects a smaller page), at most
    ``max_per_page``, ideally ``n``. The one definition of the clamp: the
    template method and the schema export both call it, so the TS twin's
    fixture pins this function rather than a copy of its formula.

    >>> class S:
    ...     min_per_page, max_per_page = 3, 50
    >>> per_page_for(S(), 1), per_page_for(S(), 10), per_page_for(S(), 500)
    (3, 10, 50)
    """
    return max(source.min_per_page, min(n, source.max_per_page))


class RetrievalSource(ABC):
    """Abstract base for a pure image-search provider.

    Subclasses set the class attributes below and implement :meth:`_items` and
    :meth:`_normalize` (and :meth:`_auth_headers` if the provider needs a key).
    :meth:`search` and :meth:`raw_search` are **template methods — do not
    override them**: they enforce credential checks, canonical→native
    translation, pagination (capped by ``MAX_PAGES``), and per-item normalization
    that skips rather than fails on a malformed item. Override a hook, not the
    template, so a provider can never silently lose those guarantees.
    """

    #: Registry key, e.g. ``"openverse"``. Required.
    name: str = ""
    #: Search endpoint URL. Required.
    endpoint: str = ""
    #: Native name of the free-text query parameter.
    query_param: str = "q"
    #: Native name of the page-number parameter.
    page_param: str = "page"
    #: Native name of the results-per-page parameter.
    per_page_param: str = "page_size"
    #: Hard cap on results per page this provider allows.
    max_per_page: int = 20
    #: Floor on results per page this provider allows. Default 1 (no floor);
    #: raise it for a provider that *rejects* a small page (Pixabay's documented
    #: minimum is 3), so ``search(q, n=1)`` asks for a page the API accepts and
    #: the extra rows are trimmed by the ``n`` slice rather than 400-ing.
    min_per_page: int = 1
    #: Constant native params sent on every request (e.g. an API mode/format).
    fixed_params: Mapping[str, Any] = MappingProxyType({})
    #: Whether this API asks for (and its CORS preflight accepts) an
    #: ``Api-User-Agent`` header. A browser cannot set ``User-Agent``, and an
    #: extra non-simple header makes it preflight, which a source that does not
    #: list the header refuses; so the TS twin sends it to flagged sources only.
    api_user_agent: bool = False
    #: Canonical→native parameter spec (see :mod:`illustration.translation`).
    #: Immutable empty default so subclasses never share one mutable dict.
    param_map: Mapping[str, Any] = MappingProxyType({})
    #: Other hosts of the SAME API this source may call through ``_get(url=...)`` (a
    #: lookup that lives on a sibling host, e.g. an asset store). Empty by default: a
    #: request goes only to :attr:`endpoint`'s host, because the key rides on it. Set
    #: it only for a source that sends no key (or whose key is valid on those hosts).
    extra_hosts: frozenset = frozenset()
    #: Static metadata (a per-instance one is synthesized in __init__ if unset).
    info: SourceInfo = SourceInfo(name="")

    def __init__(self, *, session: Any = None):
        # `session` lets callers/tests inject a requests.Session (or a stub).
        self._session = session
        if not self.info.name:  # never leave a nameless shared SourceInfo sentinel
            self.info = SourceInfo(name=self.name)
        if self.info.media_type not in MEDIA_TYPES:
            raise ValueError(
                f"source {self.name!r}: media_type must be one of {MEDIA_TYPES}, "
                f"got {self.info.media_type!r}"
            )
        self._translate = make_param_translator(
            self.param_map, on_unsupported="ignore", source_name=self.name
        )

    # -- public API ----------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        n: int = 10,
        api_key: "str | None" = None,
        native_params: "Mapping[str, Any] | None" = None,
        **canonical: Any,
    ) -> list[ImageResult]:
        """Search ``query`` and return up to ``n`` normalized :class:`ImageResult`.

        ``canonical`` are façade-canonical filters (see the façade ``search`` and
        the design doc §2); each is translated to the provider's native param via
        ``param_map``, degrading gracefully where unsupported. ``native_params``
        are raw provider-native params (the escape hatch) merged last, overriding
        translated ones.
        """
        if not query:
            raise ValueError("query must be a non-empty string")
        check_requirements(self.name, api_key=api_key)
        key = resolve_api_key(self.name, api_key=api_key)

        native, _dropped = self._translate(canonical)
        if native_params:
            native.update(native_params)

        results: list[ImageResult] = []
        per_page = per_page_for(self, n)
        page = 1
        carry: dict = {}
        while len(results) < n and page <= MAX_PAGES:
            params = {
                **self.fixed_params,
                **native,
                **self._query_params(query, page=page, per_page=per_page),
                **carry,
            }
            response = self._get(params, api_key=key)
            items = self._items(response)
            if not items:
                break
            for item in items:
                normalized = self._safe_normalize(item, query=query)
                if normalized is not None:
                    results.append(normalized)
                    if len(results) >= n:
                        break
            if self._is_last_page(
                query, response, page=page, n_items=len(items), per_page=per_page
            ):
                break
            next_params = self._next_page_params(response)
            if next_params is None:
                break  # the response names no next page
            carry = next_params
            page += 1
        return results[:n]

    def raw_search(self, *, api_key: "str | None" = None, **native_params: Any) -> dict:
        """Hit the endpoint with zero translation — the deepest escape hatch.

        ``native_params`` are passed through verbatim as the provider's own
        query parameters; the raw decoded JSON response is returned.
        """
        check_requirements(self.name, api_key=api_key)
        key = resolve_api_key(self.name, api_key=api_key)
        # include fixed_params as a base so raw_search to APIs with mandatory
        # constant params (e.g. action=query) still works; caller params win.
        return self._get({**self.fixed_params, **native_params}, api_key=key)

    def resolve(self, result: MediaResult) -> MediaResult:
        """Complete a shortlisted ``result`` with what needs a second call.

        The default is a no-op: the hit already carries everything. A provider
        overrides it when renditions or a duration take another request (an asset
        manifest, a metadata record) or when a signed rendition URL has expired.
        It is called for the items a caller shortlists or chooses
        (:func:`illustration.resolve`), never per search hit. Never mutates
        ``result``; returns it as it is, or a completed copy.
        """
        return result

    # -- hooks for subclasses ------------------------------------------------

    @abstractmethod
    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        """Extract the list of raw result items from a decoded response."""

    @abstractmethod
    def _normalize(self, item: Mapping[str, Any], *, query: str) -> ImageResult:
        """Map one raw provider item to an :class:`ImageResult`."""

    def _page_params(self, *, page: int, per_page: int) -> dict:
        """Native pagination params for a 1-based ``page``. Override for offset
        models (e.g. Wikimedia's ``gsroffset``). Default is page-number based."""
        return {self.page_param: page, self.per_page_param: per_page}

    def _is_last_page(
        self,
        query: str,
        response: Mapping[str, Any],
        *,
        page: int,
        n_items: int,
        per_page: int,
    ) -> bool:
        """Whether ``page``, which held ``n_items``, ends the results. The default: it came
        back short. Override it for a query whose pages are not of ``per_page`` items."""
        return n_items < per_page

    def _next_page_params(self, response: Mapping[str, Any]) -> "dict | None":
        """Native params the *next* page needs from this ``response``, or ``None`` when it has none.

        The hook for cursor paging (Europeana's ``cursor`` / ``nextCursor``), where the
        next request is named by the last response rather than computed from the page
        number. The default is ``{}``: offset and page-number providers carry nothing.
        """
        return {}

    def _query_params(self, query: str, *, page: int, per_page: int) -> dict:
        """Every param that depends on the *query* — the query itself and paging.

        The default puts ``query`` under :attr:`query_param` and delegates paging
        to :meth:`_page_params`, which is what every simple provider wants.

        It exists as one hook because some APIs change **shape** with the query
        rather than just its value: Wikimedia answers a plain phrase with a
        search generator and a ``Category:…`` with a category-members generator,
        which changes the query param, the paging param and the limit param
        together. Splitting that across two hooks would leave a provider setting
        one half from state left by the other.
        """
        return {
            self.query_param: query,
            **self._page_params(page=page, per_page=per_page),
        }

    def _auth_headers(self, api_key: "str | None") -> dict:
        """HTTP auth headers for this provider (default: none)."""
        return {}

    def _auth_params(self, api_key: "str | None") -> dict:
        """Native query params carrying auth (default: none).

        For providers that take the key as a query param (e.g. Pixabay's
        ``key=``) rather than a header.
        """
        return {}

    # -- internals -----------------------------------------------------------

    def _safe_normalize(
        self, item: Mapping[str, Any], *, query: str
    ) -> "ImageResult | None":
        """Normalize one item, skipping (not failing) on a malformed item."""
        try:
            return self._normalize(item, query=query)
        except Exception:  # one bad item must not sink the whole search
            return None

    def _get(
        self,
        params: Mapping[str, Any],
        *,
        api_key: "str | None" = None,
        url: "str | None" = None,
    ) -> dict:
        """Perform the HTTP GET and return decoded JSON, translating errors.

        ``url`` overrides :attr:`endpoint` (for a lookup on another endpoint of the
        same API, e.g. a :meth:`resolve` call)."""
        import requests  # lazy: keep `import illustration` light

        session = self._session or requests
        headers = {"User-Agent": user_agent(), "Accept": "application/json"}
        headers.update(self._auth_headers(api_key))
        # A None value *removes* a param rather than sending the string "None".
        # That is how a provider suppresses one of its own `fixed_params` for a
        # particular query shape — Wikimedia drops `generator` when asked for
        # exact titles — without every caller having to rebuild the base set.
        merged = {**dict(params), **self._auth_params(api_key)}
        if (
            url
            and urlsplit(url).netloc != urlsplit(self.endpoint).netloc
            and (self._auth_params(api_key) or self._auth_headers(api_key))
        ):
            # extra_hosts are for a source that sends no credential: never a key off-host
            raise ProviderError(
                self.name, f"refusing to send a key to another host: {url}"
            )
        request_params = {k: v for k, v in merged.items() if v is not None}
        if (
            url
            and urlsplit(url).netloc != urlsplit(self.endpoint).netloc
            and urlsplit(url).netloc not in self.extra_hosts
        ):
            # the key rides on the request: it goes only to this API's own host
            raise ProviderError(self.name, f"refusing a request to another host: {url}")
        secrets = _secret_forms(
            str(v)
            for v in (
                api_key,
                *self._auth_params(api_key).values(),
                *self._auth_headers(api_key).values(),
            )
            if v
        )
        failure = None
        try:
            resp = session.get(
                url or self.endpoint,
                params=request_params,
                headers=headers,
                timeout=HTTP_TIMEOUT,
            )
        except Exception as e:  # network/transport failure
            # a transport error quotes the URL, and a key sent as a query param is in it:
            # its text is redacted, and it is raised outside this block, so neither
            # ``__cause__`` nor ``__context__`` holds the raw error
            failure = f"request failed ({type(e).__name__}): {_redact(str(e), secrets)}"
        if failure is not None:
            raise ProviderError(self.name, failure)
        status = getattr(resp, "status_code", None)
        if status == 429:
            raise RateLimitError(self.name, "rate limit exceeded", status=429)
        if status in (401, 403):
            raise ProviderError(
                self.name, "authentication failed (check API key)", status=status
            )
        if status is not None and status >= 400:
            # an error body may echo the request, key included (Europeana's does)
            raise ProviderError(
                self.name, _short_body(resp, secrets=secrets), status=status
            )
        try:
            decoded = resp.json()
        except Exception as e:
            raise ProviderError(self.name, f"response was not valid JSON: {e}") from e
        if not isinstance(decoded, dict):
            # a valid-JSON-but-non-object body (array / null / scalar) would crash
            # _items downstream with a bare AttributeError; surface it informatively
            raise ProviderError(
                self.name,
                f"unexpected response type {type(decoded).__name__} (expected a JSON object)",
                status=status,
            )
        return decoded


def _secret_forms(secrets: "Iterable[str]") -> list[str]:
    """Each secret as sent and as a URL quotes it (a key with ``+``, ``/`` or ``=``
    appears percent-encoded in a request URL), longest first.

    >>> forms = _secret_forms(["a+b/c="])
    >>> {"a+b/c=", "a%2Bb%2Fc%3D", "a%2bb%2fc%3d"} <= set(forms), len(forms[0]) >= len(forms[-1])
    (True, True)
    """
    from urllib.parse import quote, quote_plus

    forms = {
        f
        for s in secrets
        for q in (s, quote(s, safe=""), quote_plus(s), quote(s))
        # a server may echo the escapes in lower case
        for f in (q, re.sub(r"%[0-9A-F]{2}", lambda m: m.group().lower(), q))
    }
    return sorted(forms, key=lambda f: (-len(f), f))


def _redact(text: str, secrets: "Iterable[str]") -> str:
    """``text`` with every secret replaced by ``***``.

    >>> _redact('HTTP 400 {"apikey": "K3Y"} ?wskey=K3Y', ["K3Y"])
    'HTTP 400 {"apikey": "***"} ?wskey=***'
    """
    for secret in secrets:
        text = text.replace(secret, "***")
    return text


def _short_body(resp: Any, limit: int = 200, *, secrets: "Iterable[str]" = ()) -> str:
    """The start of an error body, secrets redacted first (a key cut at ``limit`` would
    leave its head in clear)."""
    text = _redact(getattr(resp, "text", "") or "", secrets)
    text = text.strip().replace("\n", " ")
    return text[:limit] if text else "request failed"
