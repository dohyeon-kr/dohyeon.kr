export const BLOG_CTA_ID = 'blog-cta-v1';
export const BLOG_URL = 'blog.dohyeon.kr';

// `blogUrl` in a manifest changes the address shown in that reel only.
// `narrationAudio` gives the shared sentence the same recorded voice as the rest of the reel.
export function createBlogCta(blogUrl = null, narrationAudio = null) {
  const texts = ['더 자세한 이야기는', '블로그에서 보실 수 있습니다.'];
  return {
    commonPage: BLOG_CTA_ID,
    kind: 'outro', layout: 'outro-minimal', transition: 'blur-dissolve',
    transitionOptions: {durationMs: 600, intensity: 0.5},
    headline: '더 자세한 이야기는\n블로그에서 보실 수 있습니다.',
    subline: '블로그에서 읽기',
    ...(blogUrl ? {ctaUrl: blogUrl} : {}),
    ...(narrationAudio ? {narrationAudio} : {}),
    narration: texts.join(' '),
    beats: texts.map(text => ({text, emphasis: 'mid', delivery: 'normal', pauseAfterMs: 160,
      visualPriority: 'high', keyword: null, visualCue: null})),
    visual: {type: 'none', motif: null, query: null, value: null, xLabel: null, yLabel: null},
    camera: {motion: 'static', target: 'center', intensity: 'subtle', startProgress: 0, endProgress: 1},
    choreography: [], imageQuery: null, image: null, comparisonLeft: null, comparisonRight: null,
  };
}

// Preserve the editorial conclusion; replace only our explicitly marked common page.
export function withBlogCta(manifest) {
  return {...manifest, scenes: [...manifest.scenes.filter(scene => scene.commonPage !== BLOG_CTA_ID), createBlogCta(manifest.blogUrl, manifest.narrationAudio?.cta)]};
}
