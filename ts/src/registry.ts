/**
 * The source registry, mirroring `illustration.registry`: the open-closed seam.
 *
 * The built-in sources (four image, three video) are registered at import. Adding a provider means
 * exporting it on the Python side (so its record and fixtures exist), writing its
 * hooks module under `providers/`, and calling `registerSource` — the façade is
 * untouched.
 */

import { UnknownSourceError } from './errors';
import { CONSTANTS } from './generated/constants';
import { openverse } from './providers/openverse';
import { pexels } from './providers/pexels';
import { pixabay } from './providers/pixabay';
import { wikimedia } from './providers/wikimedia';
import { europeanaVideo, pexelsVideo, wikimediaVideo } from './providers/video';
import type { RetrievalSource } from './source';

const REGISTRY = new Map<string, RetrievalSource>();

export function registerSource(source: RetrievalSource): RetrievalSource {
  REGISTRY.set(source.name, source);
  return source;
}

export function getSource(name: string): RetrievalSource {
  const source = REGISTRY.get(name);
  if (!source) throw new UnknownSourceError(name, listSources());
  return source;
}

/** Registered source names, in registration order. */
export function listSources(): string[] {
  return Array.from(REGISTRY.keys());
}

/** The sources a bare `search(q)` fans out to for `media`: `DFLT_SOURCES` (images) or
 *  `DFLT_VIDEO_SOURCES` on the Python side, filtered to registered, falling back to every
 *  registered source of that media when none of the configured ones is (`[]` for none). */
export function defaultSources(media: 'image' | 'video' = 'image'): string[] {
  const configured = media === 'image' ? CONSTANTS.defaults.sources : CONSTANTS.defaults.video_sources;
  const ofMedia = listSources().filter((name) => getSource(name).record.info.media_type === media);
  const defaults = configured.filter((name) => ofMedia.includes(name));
  return defaults.length > 0 ? defaults : ofMedia;
}

for (const source of [openverse, wikimedia, pexels, pixabay, wikimediaVideo, pexelsVideo, europeanaVideo]) {
  registerSource(source);
}
