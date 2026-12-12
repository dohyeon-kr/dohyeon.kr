// Narration can come from recorded files instead of the OpenAI voice.
// Files are per scene so captions, beats and scene lengths keep using the same clock.
import fs from 'node:fs/promises';
import path from 'node:path';

export const DEFAULT_TTS_RATE = 1.25;
// A recording already has its own pace, so it plays as it was made unless the manifest says otherwise.
export const FILE_NARRATION_RATE = 1;
const FORMATS = new Set(['.mp3', '.wav']);

const checkedRate = (value, label) => {
  const rate = Number(value);
  if (!Number.isFinite(rate) || rate < .5 || rate > 2) throw new Error(`${label} must be between 0.5 and 2. Received: ${value}`);
  return rate;
};

export const environmentRate = (env = process.env) => checkedRate(env.SHORTS_TTS_RATE || DEFAULT_TTS_RATE, 'SHORTS_TTS_RATE');
const isNarrated = scene => Boolean(scene.narration?.trim());

/** Where one scene's voice comes from and how fast it plays. Scene beats reel beats the voice's default. */
export function sceneNarration(manifest, scene, {defaultRate = DEFAULT_TTS_RATE} = {}) {
  const own = scene.narrationAudio ?? {};
  const file = own.file ?? null;
  const rate = own.rate ?? manifest.narrationAudio?.rate ?? (file ? FILE_NARRATION_RATE : defaultRate);
  return {file, rate: checkedRate(rate, 'narrationAudio.rate')};
}

/** Expects the manifest after withBlogCta, so the shared last page is checked too. */
export function validateNarrationAudio(manifest) {
  const narrated = manifest.scenes.filter(isNarrated);
  for (const scene of narrated) {
    const {file} = sceneNarration(manifest, scene);
    if (file === null) continue;
    if (typeof file !== 'string' || path.isAbsolute(file) || path.normalize(file).startsWith('..')) throw new Error(`Narration file must be a path inside shorts/public: ${file}`);
    if (!FORMATS.has(path.extname(file).toLowerCase())) throw new Error(`Narration file must be .mp3 or .wav: ${file}`);
  }
  const missing = narrated.filter(scene => !scene.narrationAudio?.file);
  if (missing.length && missing.length < narrated.length) {
    const names = missing.map(scene => scene.commonPage ? 'the shared blog page (narrationAudio.cta.file)' : `scene ${manifest.scenes.indexOf(scene) + 1}`);
    throw new Error(`Recorded narration must cover the whole reel or the voice changes midway. Missing: ${names.join(', ')}`);
  }
}

/** Fails before any paid call when a recording has not been delivered yet. */
export async function assertNarrationFiles(manifest, publicRoot) {
  const absent = [];
  for (const scene of manifest.scenes.filter(isNarrated)) {
    const {file} = sceneNarration(manifest, scene);
    if (file && !(await fs.stat(path.join(publicRoot, file)).catch(() => null))?.size) absent.push(file);
  }
  if (absent.length) throw new Error(`Narration files are missing under shorts/public: ${absent.join(', ')}`);
}

/** Writes the scene's final mp3. The source recording is never moved or removed. */
export async function encodeNarration({source, output, rate, run}) {
  if (rate === 1 && path.extname(source).toLowerCase() === '.mp3') return fs.copyFile(source, output);
  await run('ffmpeg', ['-y', '-i', source, ...(rate === 1 ? [] : ['-filter:a', `atempo=${rate}`]),
    '-vn', '-codec:a', 'libmp3lame', '-q:a', '2', output]);
}
