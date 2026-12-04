"""Pexels source — high-quality stock photos, **API key required**.

Pexels (``https://api.pexels.com/v1/search``) is the package's reference *keyed*
provider: it proves the registry is a true drop-in and exercises the credentials
/ ``check_requirements`` path. The key is sent as the **raw** value of the
``Authorization`` header (no ``Bearer`` prefix — a prefix yields 401).

Quirks handled here (from the live-API survey): ``photos[].url`` is the Pexels
web *page*, not the image (the image is under ``photos[].src.*``); there are no
tags and no per-result license (all content is the single Pexels License).
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from illustration.base import RetrievalSource, SourceInfo
from illustration.schema import ImageResult, Rendition, VideoResult

__all__ = ["PexelsSource", "PexelsVideoSource"]

_PEXELS_LICENSE = "Pexels License"
_PEXELS_LICENSE_URL = "https://www.pexels.com/license/"


class PexelsSource(RetrievalSource):
    """Pure-search adapter for the Pexels photo API."""

    name = "pexels"
    endpoint = "https://api.pexels.com/v1/search"
    query_param = "query"
    page_param = "page"
    per_page_param = "per_page"
    max_per_page = 80
    param_map = {
        "orientation": {
            "name": "orientation",
            "choices": {"landscape", "portrait", "square"},
        },
        "size": {"name": "size", "choices": {"large", "medium", "small"}},
        # `safe` is a no-op (the Pexels corpus is curated); `license_type` has no
        # equivalent (single license). Both are explicitly unsupported -> degrade.
        "safe": None,
        "license_type": None,
        "color": "color",  # Pexels supports a named or #hex color
        "content_type": None,  # Pexels is photos only
    }
    info = SourceInfo(
        name="pexels",
        description="Curated high-quality stock photos under the Pexels License.",
        requires_key=True,
        homepage="https://www.pexels.com",
        default_cacheable=True,
        license_note="Single Pexels License (commercial OK); credit photographer + backlink.",
        rate_limit="200/hour, 20,000/month",
        tags=("stock", "photos", "keyed"),
    )

    def _auth_headers(self, api_key: "str | None") -> dict:
        # Raw key, no "Bearer " prefix. check_requirements has already ensured
        # a key is present before we get here.
        return {"Authorization": api_key} if api_key else {}

    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        return response.get("photos") or []

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> ImageResult:
        src = item.get("src") or {}
        photographer = item.get("photographer")
        attribution = (
            f"Photo by {photographer} on Pexels"
            if photographer
            else "Photo from Pexels"
        )
        return ImageResult(
            provider=self.name,
            id=str(item["id"]),
            url=src.get("original") or src.get("large2x") or src.get("large"),
            thumbnail_url=src.get("tiny") or src.get("medium"),
            width=item.get("width"),
            height=item.get("height"),
            title=None,
            description=item.get("alt") or None,
            tags=[],  # Pexels returns no tags
            license=_PEXELS_LICENSE,
            license_url=_PEXELS_LICENSE_URL,
            attribution=attribution,
            source_page_url=item.get("url"),  # the Pexels web page
            author=photographer,
            author_url=item.get("photographer_url"),
            cacheable=True,  # Pexels License permits caching for display
            avg_color=item.get("avg_color"),
            query=query,
            raw=dict(item),
        )


class PexelsVideoSource(PexelsSource):
    """Pure-search adapter for the Pexels video API (``pexels_video``).

    The photo source's auth (raw ``Authorization`` key, the same ``PEXELS_API_KEY``),
    paging and licence; its own endpoint and result. There is no duration filter on
    this endpoint (only on the popular one), so ``min_duration`` / ``max_duration``
    are the façade's post-filter. ``has_audio`` is not in the API and stays ``None``.
    The file links are signed player URLs: each rendition records no expiry, and a
    link is never an identity (the video's ``id`` is).
    """

    name = "pexels_video"
    endpoint = "https://api.pexels.com/v1/videos/search"
    param_map = {
        "orientation": {
            "name": "orientation",
            "choices": {"landscape", "portrait", "square"},
        },
        # large = 4K, medium = Full HD, small = HD (Pexels' own meaning)
        "size": {"name": "size", "choices": {"large", "medium", "small"}},
        "safe": None,
        "license_type": None,
        "color": None,  # not a video filter
        "content_type": None,
    }
    info = SourceInfo(
        name="pexels_video",
        description="Curated stock video under the Pexels License.",
        requires_key=True,
        homepage="https://www.pexels.com/videos/",
        default_cacheable=True,
        license_note="Single Pexels License (commercial OK); credit the videographer + backlink.",
        rate_limit="200/hour, 20,000/month",
        tags=("stock", "video", "keyed"),
        media_type="video",
    )

    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        return response.get("videos") or []

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> VideoResult:
        files = [f for f in item.get("video_files") or [] if f.get("link")]
        renditions = [
            _rendition(f)
            for f in files
            if str(f.get("file_type", "")).startswith("video/")
        ]
        # the best progressive file: the widest (the 4K one when there is one: large);
        # a clip with none falls back to its page
        best = max(renditions, key=lambda r: r.width or 0, default=None)
        user = item.get("user") or {}
        author = user.get("name") or None
        return VideoResult(
            provider=self.name,
            id=str(item["id"]),
            url=best.url if best else item.get("url"),
            thumbnail_url=item.get("image"),
            width=item.get("width"),
            height=item.get("height"),
            duration_s=float(item["duration"])
            if item.get("duration") is not None
            else None,
            fps=best.fps if best else None,
            renditions=renditions,
            poster_url=item.get("image"),
            preview_frames=[
                p["picture"]
                for p in item.get("video_pictures") or []
                if p.get("picture")
            ],
            license=_PEXELS_LICENSE,
            license_url=_PEXELS_LICENSE_URL,
            attribution=f"Video by {author} on Pexels"
            if author
            else "Video from Pexels",
            source_page_url=item.get("url"),
            author=author,
            author_url=user.get("url") or None,
            cacheable=True,  # Pexels License permits caching for display
            query=query,
            raw=dict(item),
        )


def _rendition(file: Mapping[str, Any]) -> Rendition:
    """One ``video_files`` entry: ``quality`` (``sd``/``hd``) is the provider's label."""
    return Rendition(
        url=file["link"],
        mime_type=file.get("file_type"),
        width=file.get("width"),
        height=file.get("height"),
        fps=file.get("fps"),
        quality_label=file.get("quality"),
    )
