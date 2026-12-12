import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {withBlogCta} from '../scripts/blog-cta.mjs';
import {assertNarrationFiles, encodeNarration, environmentRate, sceneNarration, validateNarrationAudio} from '../scripts/narration-audio.mjs';

const voiced = (change = {}) => withBlogCta({
  narrationAudio: {cta: {file: 'articles/a/voice/cta.mp3'}},
  scenes: [1, 2].map(n => ({narration: `문장 ${n}.`, narrationAudio: {file: `articles/a/voice/scene-0${n}.wav`}})),
  ...change,
});

test('reels without recordings keep the OpenAI voice at 1.25x', () => {
  assert.equal(environmentRate({}), 1.25);
  assert.equal(environmentRate({SHORTS_TTS_RATE: '1.1'}), 1.1);
  assert.throws(() => environmentRate({SHORTS_TTS_RATE: '9'}), /between 0\.5 and 2/);
  const manifest = withBlogCta({scenes: [{narration: '문장.'}]});
  validateNarrationAudio(manifest);
  for (const scene of manifest.scenes) assert.deepEqual(sceneNarration(manifest, scene), {file: null, rate: 1.25});
  assert.ok(!('narrationAudio' in manifest.scenes.at(-1)));
});

test('recordings play at their own pace, also where the environment asks for 1.25x', () => {
  const manifest = voiced();
  validateNarrationAudio(manifest);
  assert.deepEqual(manifest.scenes.map(scene => sceneNarration(manifest, scene, {defaultRate: 1.25}).rate), [1, 1, 1]);
  manifest.narrationAudio.rate = 1.1;
  manifest.scenes[1].narrationAudio.rate = .9;
  assert.deepEqual(manifest.scenes.map(scene => sceneNarration(manifest, scene).rate), [1.1, .9, 1.1]);
  manifest.scenes[0].narrationAudio.rate = 3;
  assert.throws(() => validateNarrationAudio(manifest), /between 0\.5 and 2/);
});

test('the last shared sentence uses the same recorded voice', () => {
  const manifest = voiced();
  assert.equal(manifest.scenes.at(-1).narrationAudio.file, 'articles/a/voice/cta.mp3');
  assert.throws(() => validateNarrationAudio(voiced({narrationAudio: {}})), /shared blog page/);
  delete manifest.scenes[1].narrationAudio;
  assert.throws(() => validateNarrationAudio(manifest), /Missing: scene 2/);
});

test('recordings stay inside shorts/public and must exist before a paid run', async () => {
  for (const file of ['../../.env.mp3', '/etc/voice.mp3', 'articles/a/voice.ogg']) {
    const manifest = voiced();
    manifest.scenes[0].narrationAudio.file = file;
    assert.throws(() => validateNarrationAudio(manifest), /Narration file must be/);
  }
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'narration-'));
  try {
    const manifest = voiced();
    await fs.mkdir(path.join(root, 'articles/a/voice'), {recursive: true});
    for (const name of ['scene-01.wav', 'cta.mp3']) await fs.writeFile(path.join(root, 'articles/a/voice', name), 'x');
    await fs.writeFile(path.join(root, 'articles/a/voice/scene-02.wav'), '');
    await assert.rejects(assertNarrationFiles(manifest, root), /missing under shorts\/public: articles\/a\/voice\/scene-02\.wav$/);
    await fs.writeFile(path.join(root, 'articles/a/voice/scene-02.wav'), 'x');
    await assertNarrationFiles(manifest, root);
  } finally { await fs.rm(root, {recursive: true, force: true}); }
});

test('the final mp3 is encoded without touching the recording', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'narration-'));
  const calls = [];
  const run = async (...args) => { calls.push(args); };
  try {
    const mp3 = path.join(root, 'a.mp3'), wav = path.join(root, 'a.wav'), output = path.join(root, 'out.mp3');
    await Promise.all([fs.writeFile(mp3, 'mp3'), fs.writeFile(wav, 'wav')]);
    await encodeNarration({source: mp3, output, rate: 1, run});
    assert.equal(await fs.readFile(output, 'utf8'), 'mp3');
    assert.equal(calls.length, 0);
    await encodeNarration({source: wav, output, rate: 1, run});
    assert.ok(calls[0][1].includes('libmp3lame') && !calls[0][1].includes('-filter:a'), 'a 1x wav is still converted');
    await encodeNarration({source: mp3, output, rate: 1.25, run});
    assert.ok(calls[1][1].includes('atempo=1.25'));
    assert.deepEqual([await fs.readFile(mp3, 'utf8'), await fs.readFile(wav, 'utf8')], ['mp3', 'wav']);
  } finally { await fs.rm(root, {recursive: true, force: true}); }
});
