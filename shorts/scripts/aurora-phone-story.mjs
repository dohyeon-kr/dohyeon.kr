// Aurora stage in which one phone grows as chat messages arrive.
// Manifests only name known parts and screens; markup stays owned by the theme.
import {captionsFromBeatTimings, estimatedBeatTimings} from './caption-alignment.mjs';
import {EARTH_FONT, EARTH_GUIDE, EARTH_INK} from './hanja-writing-shapes.mjs';
import {DEFAULT_TTS_RATE} from './narration-audio.mjs';

// Measured at the default 1.25x; slower narration stretches the estimate with it.
const ESTIMATED_CHARS_PER_SECOND = 8.2;
const escapeHtml = value => String(value ?? '')
  .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
const STAGE_FADE = 'linear-gradient(180deg,#000 0,#000 88%,transparent 100%)';
const t3 = value => Number(value).toFixed(3);

const icon = (body, size, color) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
const TICKET = '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2M13 17v2M13 11v2"/>';
const FEATHER = '<path d="M12.67 19a2 2 0 0 0 1.416-.588l6.154-6.172a6 6 0 0 0-8.49-8.49L5.586 9.914A2 2 0 0 0 5 11.328V18a1 1 0 0 0 1 1z"/><path d="M16 8 2 22M17.5 15H9"/>';

// Overlays share the capture's pixel grid, so ink and glyphs land exactly on the photographed board.
const capture = body => `<svg class="hw-overlay" viewBox="0 0 923 2006" aria-hidden="true">${body}</svg>`;
const ink = (id, paths, dy = 0) => `<g transform="translate(0 ${dy})">${paths.map((d, n) => `<path id="${id}-${n}" class="hw-ink" pathLength="1000" d="${d}"/>`).join('')}</g>`;
const shot = name => `<img src="media/${name}.webp" alt=""/>`;

export const PHONE_APPS = {
  'hanja-writing': {
    assetDir: 'articles/hanja-writing-app',
    css: 'hanja-writing.css',
    assets: ['first-version', 'trace', 'score-28', 'score-blank', 'score-94', 'toss-read', 'first-stroke',
      ...['dap', 'je', 'chong'].flatMap(name => [`${name}-before`, `${name}-after`])].map(name => `${name}.webp`),
    parts: ['guide', 'font', 'board-ink'],
    levels: [],
    icons: [],
    // Strokes that a `draw` cue writes one after another.
    strokes: {earth: EARTH_INK.map((_, n) => `hw-earth-${n}`), one: ['hw-one-0']},
    screens: {
      first: shot('first-version'),
      trace: shot('trace') + capture(ink('hw-earth', EARTH_INK)),
      'score-28': shot('score-28'),
      // The same capture with its board emptied, so both glyphs can move under the handwriting.
      overlap: shot('score-blank') + capture(`<g data-part="guide"><g class="hw-guide" transform="translate(47 759) scale(.8096) translate(0 900) scale(1 -1)">${EARTH_GUIDE.map(d => `<path d="${d}"/>`).join('')}</g></g><g data-part="font"><path class="hw-font" d="${EARTH_FONT}"/></g><g data-part="board-ink">${EARTH_INK.map(d => `<path class="hw-ink hw-ink--done" transform="translate(0 28)" d="${d}"/>`).join('')}</g>`),
      'score-94': shot('score-94'),
      toss: shot('toss-read'),
      ...Object.fromEntries(['dap', 'je', 'chong'].flatMap(name => [`${name}-before`, `${name}-after`]).map(name => [name, shot(name)])),
      stroke: shot('first-stroke') + capture(ink('hw-one', ['M152 1168 C300 1150 560 1140 795 1113'])),
    },
  },
  'ne-saenggak': {
    assetDir: 'articles/ai-letter-app',
    css: 'ne-saenggak.css',
    assets: ['nanum-myeongjo-subset.woff2', 'first-stamp.webp', 'mailbox-in-app.webp', 'app-final.webp',
      ...[0, 1, 2, 3].map(n => `home-${n}.webp`), ...[1, 2, 3, 4].map(n => `icon-${n}.webp`)],
    parts: ['head', 'ticket', 'title', 'tagline', 'card', 'ticket-button', 'mailbox', 'read'],
    levels: ['home-0', 'home-1', 'home-2', 'home-3'],
    icons: ['icon-1', 'icon-2', 'icon-3', 'icon-4'],
    screens: {
      // Redrawn from the 2026-12-09 build captures (docs/126 and docs/137 in the app repository).
      app: `<div class="ps-app"><div class="pa-head" data-part="head"><span class="pa-word my">네 생각</span></div><div style="position:absolute;left:0;right:0;top:46px;height:60px"><span class="pa-ticket" data-part="ticket">${icon(TICKET, 16, '#314b85')}열람권 0장</span></div><div class="pa-title my" data-part="title">받은 편지</div><div class="pa-tag" data-part="tagline">생각날 때마다 쓰는 편지</div><div class="pa-card" data-part="card"><i></i><img src="media/first-stamp.webp" alt=""/><b class="my">아직 안 읽은 편지 1통</b><p>12월 9일 오후 2:03에 도착했어요.</p><small>12월 10일 오후 2:03부터 무료로 열 수 있어요.</small><span class="pa-btn" data-part="ticket-button">${icon(FEATHER, 18, '#fff')}편지 쓰고 열람권 받기</span></div><div class="pa-mailbox" data-part="mailbox"><img src="media/mailbox-in-app.webp" alt=""/><b class="my">안 읽은 편지 1통</b><p><span>12월 9일 오후 4:22 도착</span><strong>편지 열기</strong></p></div><div class="pa-read" data-part="read"><b class="my">읽은 편지</b><span>한 번 연 편지는 언제든 꺼내 읽어요.</span></div></div>`,
      letter: `<div class="ps-app"><div class="pa-head"><span class="pa-word my">네 생각</span></div><span class="pa-back">‹ 받은 편지로</span><div class="pa-letter"><small>나에게 온 편지</small><b class="my">2026년 12월 9일</b><img src="media/first-stamp.webp" alt=""/><hr/><p class="my">퇴근길에 붕어빵 가게가 다시 문을\n열었더라.\n\n작년 겨울에 네가 팥부터 먹던 게\n생각났어. 다음에 같이 가자.</p></div><span class="pa-example">예시로 쓴 편지예요</span></div>`,
      home: [0, 1, 2, 3].map(n => `<img id="ps-home-${n}" src="media/home-${n}.webp" alt=""${n ? ' style="opacity:0"' : ''}/>`).join(''),
      icon: `<img src="media/home-0.webp" alt=""/><div class="ps-icons">${[1, 2, 3, 4].map(n => `<img id="ps-icon-${n}" src="media/icon-${n}.webp" alt=""${n === 1 ? ' style="opacity:1"' : ''}/>`).join('')}</div><span class="ps-iconname">네 생각</span>`,
      final: '<img src="media/app-final.webp" alt=""/>',
    },
  },
};

const CUES = new Set(['type', 'send', 'clear-bubbles', 'show', 'remove', 'hide', 'screen', 'blank', 'level', 'icon', 'camera', 'phone', 'glow', 'finale', 'finale-out', 'idle', 'clock', 'draw', 'layer', 'headline', 'composer']);

export const isPhoneStory = scene => Boolean(scene?.phoneStory);

export function validatePhoneStory(manifest) {
  const scenes = manifest.scenes.filter(scene => !scene.commonPage);
  if (!scenes.some(isPhoneStory)) return;
  if (!scenes.every(isPhoneStory)) throw new Error('phoneStory must cover every body scene so the phone never resets.');
  const app = PHONE_APPS[manifest.phoneApp];
  if (!app) throw new Error(`Unknown phoneApp: ${manifest.phoneApp}`);
  let pending = null;
  for (const [index, scene] of scenes.entries()) {
    const where = `Scene ${index + 1} phoneStory`;
    if (scene.narration !== scene.beats.map(beat => beat.text).join(' ')) throw new Error(`${where}: beats must reproduce the narration.`);
    for (const cue of scene.phoneStory.cues ?? []) {
      if (!CUES.has(cue.do)) throw new Error(`${where}: unknown cue ${cue.do}`);
      if (!(cue.beat === 'end' || (Number.isInteger(cue.beat) && cue.beat >= 0 && cue.beat < scene.beats.length))) throw new Error(`${where}: invalid beat ${cue.beat}`);
      if (['show', 'remove', 'hide'].includes(cue.do) && !cue.parts.every(part => app.parts.includes(part))) throw new Error(`${where}: unknown part in ${cue.parts}`);
      if (cue.do === 'screen' && !app.screens[cue.name]) throw new Error(`${where}: unknown screen ${cue.name}`);
      if (cue.do === 'level' && !app.levels[cue.value]) throw new Error(`${where}: unknown level ${cue.value}`);
      if (cue.do === 'icon' && !app.icons[cue.value - 1]) throw new Error(`${where}: unknown icon ${cue.value}`);
      if (cue.do === 'draw' && !app.strokes?.[cue.name]) throw new Error(`${where}: unknown strokes ${cue.name}`);
      if (cue.do === 'layer' && !app.parts.includes(cue.part)) throw new Error(`${where}: unknown part ${cue.part}`);
      if (cue.do === 'type') {
        if (pending) throw new Error(`${where}: "${pending}" was never sent.`);
        pending = cue.text;
      }
      if (cue.do === 'send') {
        if (!pending) throw new Error(`${where}: nothing to send.`);
        pending = null;
      }
    }
  }
  if (pending) throw new Error(`phoneStory: "${pending}" was never sent.`);
}

export function phoneSceneDuration(scene, rate = DEFAULT_TTS_RATE) {
  const prepared = Number(scene.audioDurationSeconds);
  if (prepared > 0) return Math.max(2.2, prepared + .28);
  return Math.max(2.2, speechEstimate(scene, rate) + Number(scene.holdAfterSeconds ?? 0) + .28);
}
const speechEstimate = (scene, rate = DEFAULT_TTS_RATE) => scene.narration.replace(/\s/g, '').length / (ESTIMATED_CHARS_PER_SECOND * rate / DEFAULT_TTS_RATE);

export function renderPhoneStory({manifest, scenes, ambient}) {
  const app = PHONE_APPS[manifest.phoneApp];
  const tl = [];
  // gsap does not render zero-time sets until the playhead moves, so the very first frame needs them applied directly.
  const set = (target, props, at) => at <= 0 ? tl.push(`gsap.set(${JSON.stringify(target)}, ${JSON.stringify(props)});`) : tl.push(`tl.set(${JSON.stringify(target)}, ${JSON.stringify(props)}, ${t3(at)});`);
  const to = (target, props, duration, at, ease = '"power3.out"') => tl.push(`tl.to(${JSON.stringify(target)}, Object.assign(${JSON.stringify(props)}, {duration:${t3(duration)}, ease:${ease}}), ${t3(at)});`);
  const spring = '"back.out(1.5)"';
  const heads = [], clocks = [], drafts = [], bubbles = [], captions = [];
  let live = [], openDraft = null, idleFrom = null, currentScreen = null, finale = '';

  const swap = (list, prefix, markup, at, gap = .16) => {
    const id = `${prefix}-${list.length}`;
    if (list.length) to(`#${prefix}-${list.length - 1}`, {opacity: 0, y: -14}, .2, at, '"power2.in"');
    list.push(markup(id));
    if (at <= .01) set(`#${id}`, {opacity: 1}, 0);
    else { set(`#${id}`, {y: 18}, at); to(`#${id}`, {opacity: 1, y: 0}, .36, at + gap); }
  };
  const showHead = (text, size, at, gap) => swap(heads, 'ps-head', id => `<h1 id="${id}" class="ps-head${size === 'big' ? ' ps-head--big' : text.split('\n').length > 2 ? ' ps-head--tall' : ''}">${escapeHtml(text)}</h1>`, at, gap);
  const showClock = (time, note, at) => swap(clocks, 'ps-clock', id => `<div id="${id}" class="ps-clock"><span>${escapeHtml(time)}</span>${note ? `<em>${escapeHtml(note)}</em>` : ''}</div>`, at);
  const stopIdle = at => {
    if (idleFrom === null) return;
    let on = true;
    for (let t = idleFrom; t < at - .02; t += .5) { set('#ps-idle', {opacity: on ? 1 : 0}, t); on = !on; }
    set('#ps-idle', {opacity: 0}, at);
    idleFrom = null;
  };

  for (const {scene, index, start, duration, rate} of scenes) {
    const timings = scene.beatTimings ?? estimatedBeatTimings(scene.beats, speechEstimate(scene, rate));
    const story = scene.phoneStory;
    if (story.headline) showHead(story.headline, '', start);
    if (story.clock) showClock(story.clock, story.clockNote, start);
    else if (story.clock === '' && clocks.length) to(`#ps-clock-${clocks.length - 1}`, {opacity: 0}, .2, start);

    const cueTime = cue => Math.max(0, start + (cue.beat === 'end' ? timings.at(-1).endSeconds : timings[cue.beat].startSeconds) + Number(cue.offset ?? 0));
    for (const cue of story.cues ?? []) {
      const at = cue.atStart ? start : cueTime(cue);
      if (at >= start + duration) throw new Error(`Scene ${index + 1}: cue ${cue.do} starts after the scene ends.`);
      switch (cue.do) {
        case 'type': {
          stopIdle(at);
          const id = `ps-draft-${drafts.length}`;
          const chars = [...cue.text];
          const prefilled = Number(cue.prefilled ?? 0);
          const step = Number(cue.seconds ?? .6) / Math.max(1, chars.length - prefilled);
          drafts.push(`<div id="${id}" class="ps-draft">${chars.map((ch, n) => `<span id="${id}-${n}" class="ps-ch" data-layout-allow-overlap>${escapeHtml(ch)}<i id="${id}-c${n}" class="ps-caret"></i></span>`).join('')}</div>`);
          const lines = Number(cue.lines ?? 1);
          if (lines > 1) { to('.ps-composer', {height: 112 + (lines - 1) * 56}, .25, at - .05); to('.ps-bubbles', {y: -(lines - 1) * 56}, .25, at - .05); }
          set(`#${id}`, {opacity: 1}, at);
          to('.ps-composer-focus', {opacity: 1}, .15, at);
          for (const n of chars.keys()) {
            const when = n < prefilled ? at : at + (n - prefilled + 1) * step;
            set(`#${id}-${n}`, {opacity: 1}, when);
            if (n >= prefilled - 1) set(`#${id}-c${n}`, {opacity: 1}, when);
            if (n >= prefilled - 1 && n < chars.length - 1) set(`#${id}-c${n}`, {opacity: 0}, at + (n - prefilled + 2) * step);
          }
          openDraft = {id, text: cue.text, lines, bubbleLines: Number(cue.bubbleLines ?? lines)};
          break;
        }
        case 'send': {
          const bubbleId = `ps-bubble-${bubbles.length}`;
          bubbles.push(`<div id="${bubbleId}" class="ps-bubble">${escapeHtml(openDraft.text)}</div>`);
          const height = 50 + openDraft.bubbleLines * 56;
          if (cue.stack) for (const item of live) { item.y -= height + 18; to(`#${item.id}`, {y: item.y}, .32, at); }
          else dismiss(at);
          set(`#${openDraft.id}`, {opacity: 0}, at);
          to('.ps-composer-focus', {opacity: 0}, .25, at);
          if (openDraft.lines > 1) { to('.ps-composer', {height: 112}, .25, at); to('.ps-bubbles', {y: 0}, .25, at); }
          set('.ps-send', {scale: .82}, at); to('.ps-send', {scale: 1}, .35, at + .04, spring);
          set(`#${bubbleId}`, {y: 96, scale: .86}, at);
          to(`#${bubbleId}`, {opacity: 1}, .1, at);
          to(`#${bubbleId}`, {y: 0, scale: 1}, .36, at, spring);
          live.push({id: bubbleId, y: 0});
          openDraft = null;
          break;
        }
        case 'clear-bubbles': dismiss(at); break;
        case 'glow':
          to('.ps-glow', {opacity: 1}, .16, at); to('.ps-glow', {opacity: 0}, .6, at + .2, '"power2.inOut"'); break;
        case 'show': cue.parts.forEach((part, n) => {
          const target = `[data-part="${part}"]`; const when = at + n * Number(cue.stagger ?? .14);
          set(target, {y: 26, scale: .96}, when); to(target, {opacity: 1}, .16, when); to(target, {y: 0, scale: 1}, .42, when, spring);
        }); break;
        case 'hide': cue.parts.forEach(part => to(`[data-part="${part}"]`, {opacity: 0}, .25, at, '"power2.in"')); break;
        case 'remove': cue.parts.forEach((part, n) => {
          const target = `[data-part="${part}"]`; const when = at + n * Number(cue.stagger ?? .3);
          to(target, {rotation: -4, x: -5}, .06, when); to(target, {rotation: 4, x: 5}, .07, when + .06); to(target, {rotation: -3, x: -3}, .06, when + .13);
          to(target, {scale: 0, rotation: 8, x: 0, y: -6}, .3, when + .2, '"back.in(1.8)"'); to(target, {opacity: 0}, .12, when + .4);
        }); break;
        case 'screen':
          if (currentScreen && currentScreen !== cue.name) to(`#ps-screen-${currentScreen}`, {opacity: 0}, cue.cut ? .01 : .12, cue.cut ? at : at + .24);
          set(`#ps-screen-${cue.name}`, {zIndex: scenes.length * 10 + tl.length}, at);
          if (cue.slide) { set(`#ps-screen-${cue.name}`, {x: 536, opacity: 1}, at); to(`#ps-screen-${cue.name}`, {x: 0}, .36, at); }
          else if (cue.cut) set(`#ps-screen-${cue.name}`, {opacity: 1}, at);
          else to(`#ps-screen-${cue.name}`, {opacity: 1}, .22, at);
          currentScreen = cue.name; break;
        case 'blank': to(`#ps-screen-${currentScreen}`, {opacity: 0}, .35, at, '"power2.inOut"'); currentScreen = null; break;
        case 'level':
          to(`#ps-home-${cue.value}`, {opacity: 1}, .12, at);
          to('.ps-zoom', {scale: Number(cue.scale) * 1.025}, .09, at); to('.ps-zoom', {scale: Number(cue.scale)}, .26, at + .09); break;
        case 'icon':
          to(`#ps-icon-${cue.value}`, {opacity: 1}, .1, at);
          to('.ps-icons', {scale: .9}, .08, at); to('.ps-icons', {scale: 1}, .34, at + .08, '"back.out(2)"'); break;
        case 'camera':
          if (Number(cue.seconds) === 0) set('.ps-zoom', {x: cue.x, y: cue.y, scale: cue.scale}, at);
          else to('.ps-zoom', {x: cue.x, y: cue.y, scale: cue.scale}, Number(cue.seconds ?? .6), at, '"power3.inOut"'); break;
        case 'phone':
          if (Number(cue.seconds) === 0) set('.ps-phone', {x: cue.x, y: cue.y, scale: cue.scale}, at);
          else to('.ps-phone', {x: cue.x, y: cue.y, scale: cue.scale}, Number(cue.seconds ?? .6), at, '"power3.inOut"'); break;
        case 'finale': {
          finale = `<div class="ps-finale">${cue.rows.map((row, n) => `${n ? `<svg id="ps-finale-line" width="12" height="104" viewBox="0 0 12 104" aria-hidden="true"><line x1="6" y1="4" x2="6" y2="100" stroke="#54dcff" stroke-width="5" stroke-linecap="round" stroke-dasharray="2 14"/></svg>` : ''}<div id="ps-finale-${n}"><time>${escapeHtml(row.time)}</time><p>${escapeHtml(row.text)}</p>${row.icon ? `<img src="media/${app.icons[row.icon - 1]}.webp" alt=""/>` : ''}</div>`).join('')}</div>`;
          set('.ps-finale', {opacity: 1}, at);
          set('.ps-stage', {height: 880, maskImage: 'none', webkitMaskImage: 'none'}, at); to('.ps-composer', {opacity: 0}, .2, at);
          cue.rows.forEach((_, n) => { const when = at + n * Number(cue.stagger ?? .7); set(`#ps-finale-${n}`, {opacity: 0, y: 26}, at); to(`#ps-finale-${n}`, {opacity: 1, y: 0}, .4, when); });
          set('#ps-finale-line', {opacity: 0}, at); to('#ps-finale-line', {opacity: 1}, .3, at + Number(cue.stagger ?? .7) - .25); break;
        }
        case 'finale-out': to('.ps-finale', {opacity: 0}, .25, at); to('.ps-composer', {opacity: 1}, .3, at + .3); to('.ps-stage', {height: 764}, .6, at); set('.ps-stage', {maskImage: STAGE_FADE, webkitMaskImage: STAGE_FADE}, at); break;
        case 'clock': showClock(cue.time, cue.note, at); break;
        case 'headline': showHead(cue.text, cue.size, at, .2); break;
        case 'draw': {
          const strokes = app.strokes[cue.name];
          // GSAP rounds pixel values, so a stroke is 1000 units long instead of 1.
          // `drawn` starts the first stroke partway, so the opening frame already shows writing.
          const drawn = Number(cue.drawn ?? 0), step = Number(cue.seconds ?? 1.2) / strokes.length;
          strokes.forEach((id, n) => {
            const when = at + n * step;
            set(`#${id}`, {opacity: 1, strokeDashoffset: n ? 1000 : Math.round(1000 * (1 - drawn))}, when);
            to(`#${id}`, {strokeDashoffset: 0}, step * .86, when, '"power1.inOut"');
          });
          break;
        }
        case 'layer': {
          const props = Object.fromEntries(['x', 'y', 'opacity'].filter(key => cue[key] != null).map(key => [key, cue[key]]));
          if (Number(cue.seconds) === 0) set(`[data-part="${cue.part}"]`, props, at);
          else to(`[data-part="${cue.part}"]`, props, Number(cue.seconds ?? .5), at, '"power3.inOut"');
          break;
        }
        // Without the chat box the phone may use the space down to the caption.
        case 'composer':
          if (at <= 0) { set('.ps-composer', {opacity: cue.show ? 1 : 0}, 0); set('.ps-stage', {height: cue.show ? 764 : 880}, 0); break; }
          to('.ps-composer', {opacity: cue.show ? 1 : 0}, .25, at);
          to('.ps-stage', {height: cue.show ? 764 : 880}, .5, at, '"power3.inOut"');
          break;
        case 'idle': idleFrom = at; to('.ps-composer-focus', {opacity: 1}, .3, at); break;
      }
    }
    const cues = scene.beatTimings?.length || !scene.captions?.length ? captionsFromBeatTimings(scene.beats, timings, {phraseLevel: true}) : scene.captions;
    cues.forEach((cue, n) => {
      const id = `ps-caption-${index}-${n}`;
      const next = cues[n + 1]?.startSeconds;
      const from = start + Math.max(0, cue.startSeconds);
      // Hold each line until the next one unless there is a real pause.
      const end = next != null && next - cue.endSeconds < .6 ? next : cue.endSeconds + .25;
      captions.push(`<p id="${id}" class="ax-caption">${escapeHtml(cue.text)}</p>`);
      set(`#${id}`, {opacity: 1}, from);
      set(`#${id}`, {opacity: 0}, start + Math.min(duration - .03, end));
    });
  }
  const total = scenes.reduce((sum, item) => sum + item.duration, 0);
  stopIdle(total);
  function dismiss(at) {
    for (const item of live) { to(`#${item.id}`, {y: item.y - 60, scale: .92}, .24, at, '"power2.in"'); to(`#${item.id}`, {opacity: 0}, .2, at); }
    live = [];
  }
  tl.unshift(`tl.fromTo(".ps .ax-orb--a", {scale:.92}, {scale:1.22, x:260, y:-60, duration:${t3(total)}, ease:"sine.inOut"}, 0);`);

  const screens = Object.entries(app.screens).map(([name, body]) => `<div id="ps-screen-${name}" class="ps-screen ps-${name}screen">${body}</div>`).join('');
  const markup = `<section id="phone-story" class="clip ax-scene ps" data-start="0.000" data-duration="${t3(total)}" data-track-index="1">${ambient}<div class="ps-heads">${heads.join('')}</div><div class="ps-clocks">${clocks.join('')}</div><div class="ps-stage" data-layout-allow-overflow><div class="ps-phone" data-layout-allow-overflow><div class="ps-view" data-layout-allow-overflow><div class="ps-zoom" data-layout-allow-overflow>${screens}</div></div><div class="ps-glow"></div></div></div>${finale}<div class="ps-bubbles" data-layout-allow-overflow data-layout-allow-overlap>${bubbles.join('')}</div><div class="ps-composer" data-layout-allow-overlap><div class="ps-composer-focus"></div><span id="ps-idle" class="ps-idle"></span>${drafts.join('')}<span class="ps-send">${icon('<path d="M12 19V5M5 12l7-7 7 7"/>', 42, '#03121b')}</span></div><div class="ax-caption-zone">${captions.join('')}</div></section>`;
  return {markup, timeline: tl};
}
