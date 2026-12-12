import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {renderPhoneStory, phoneSceneDuration, validatePhoneStory} from '../scripts/aurora-phone-story.mjs';

const load = async () => JSON.parse(await fs.readFile(new URL('../content/ai-letter-app/candidate-01.json', import.meta.url), 'utf8'));
const render = manifest => {
  let start = 0;
  const scenes = manifest.scenes.map((scene, index) => {
    const duration = phoneSceneDuration(scene);
    const item = {scene, index, start, duration};
    start += duration;
    return item;
  });
  return renderPhoneStory({manifest, scenes, ambient: ''});
};

test('the letter app story keeps one phone on one stage', async () => {
  const manifest = await load();
  validatePhoneStory(manifest);
  const {markup, timeline} = render(manifest);
  assert.equal(markup.match(/class="ps-phone"/g).length, 1);
  assert.equal(markup.match(/<section /g).length, 1);
  assert.ok(markup.includes('열람권은 없앨가싶어'), 'quoted typos must survive');
  assert.ok(timeline[0].startsWith('tl.') && timeline.some(line => line.startsWith('gsap.set("#ps-head-0"')), 'first frame is drawn before playback');
  assert.doesNotMatch(timeline.join(''), /NaN|undefined|Infinity/);
});

test('rejects unknown parts, unsent drafts and mixed scenes', async () => {
  const bad = async change => { const manifest = await load(); change(manifest); return () => validatePhoneStory(manifest); };
  assert.throws(await bad(m => { m.scenes[1].phoneStory.cues.find(c => c.do === 'show').parts = ['<b>']; }), /unknown part/);
  assert.throws(await bad(m => { m.scenes[0].phoneStory.cues = m.scenes[0].phoneStory.cues.filter(c => c.do !== 'send'); }), /never sent/);
  assert.throws(await bad(m => { delete m.scenes[2].phoneStory; }), /every body scene/);
  assert.throws(await bad(m => { m.phoneApp = 'nope'; }), /Unknown phoneApp/);
});

test('escapes message text', async () => {
  const manifest = await load();
  manifest.scenes[0].phoneStory.cues[0].text = '<script>';
  assert.ok(!render(manifest).markup.includes('<script>'));
});
