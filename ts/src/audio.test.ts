import { describe, expect, it } from 'vitest';
import { hasAudioFromCodecs } from './providers/video';

describe('hasAudioFromCodecs (the twin of has_audio_from_codecs)', () => {
  it('is true when any codec list names an audio codec', () => {
    expect(hasAudioFromCodecs(['vp9, opus', 'vp8, vorbis'])).toBe(true);
    expect(hasAudioFromCodecs(['avc1.4D401E, mp4a.40.2'])).toBe(true);
    expect(hasAudioFromCodecs(['vp9', 'vp8, vorbis'])).toBe(true);
  });
  it('is false for video-only lists, null when none says', () => {
    expect(hasAudioFromCodecs(['vp9'])).toBe(false);
    expect(hasAudioFromCodecs([null, '', undefined])).toBeNull();
    expect(hasAudioFromCodecs([])).toBeNull();
  });
});
