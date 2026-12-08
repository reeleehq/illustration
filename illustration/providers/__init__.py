"""Built-in provider sources, registered on import.

Importing :mod:`illustration` imports this package, which instantiates and
registers each built-in :class:`~illustration.base.RetrievalSource`. A
third-party provider registers itself the same way:
``illustration.register_source(MySource())``.

(This subpackage is named ``providers`` rather than ``sources`` so it does not
shadow the public :data:`illustration.sources` registry view.)
"""

from __future__ import annotations

from illustration.providers.europeana import EuropeanaVideoSource
from illustration.providers.internet_archive import InternetArchiveVideoSource
from illustration.providers.loc import LocVideoSource
from illustration.providers.openverse import OpenverseSource
from illustration.providers.pexels import PexelsSource, PexelsVideoSource
from illustration.providers.nasa import NasaVideoSource
from illustration.providers.pixabay import PixabaySource, PixabayVideoSource
from illustration.providers.wikimedia import WikimediaSource, WikimediaVideoSource
from illustration.registry import register_source

__all__ = [
    "EuropeanaVideoSource",
    "InternetArchiveVideoSource",
    "LocVideoSource",
    "NasaVideoSource",
    "OpenverseSource",
    "PexelsSource",
    "PexelsVideoSource",
    "PixabaySource",
    "PixabayVideoSource",
    "WikimediaSource",
    "WikimediaVideoSource",
]

# Register the built-ins (idempotent: re-registering overwrites the same key).
register_source(EuropeanaVideoSource())
register_source(InternetArchiveVideoSource())
register_source(LocVideoSource())
register_source(NasaVideoSource())
register_source(OpenverseSource())
register_source(PexelsSource())
register_source(PexelsVideoSource())
register_source(PixabaySource())
register_source(PixabayVideoSource())
register_source(WikimediaSource())
register_source(WikimediaVideoSource())
