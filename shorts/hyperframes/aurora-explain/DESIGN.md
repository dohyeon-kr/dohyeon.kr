# Aurora Explain

Dark explanation-first HyperFrames theme.

- Near-black canvas with deterministic indigo/cyan/magenta ambient fields.
- Smoked-glass semantic objects, crisp labels, stable bottom captions.
- Existing `diagramSpec.nodes/events` is the editorial contract. The renderer infers browser/datastore/cache/module treatments from stable node IDs and labels; arbitrary HTML is never accepted.
- No presenter asset, presenter overlay, lip sync, pointer tracking, autonomous clock, infinite CSS animation, or random motion.
- Shared blog CTA intent is rendered by a theme-owned smoked-glass CTA.
- Final prepared manifests reuse the same scene renderer and only add prepared audio/media paths.


## Continuous state and error feedback

- For requirement-growth explainers, keep one semantic stage alive and morph diagram nodes in place instead of resetting the scene for every requirement.
- `flow-glow` remains the normal focus cue between semantic objects.
- `glow` may target a non-line diagram node to create a finite local highlight using `effect.color` and optional `radius`.
- `light-leak` renders a finite full-scene overlay. Use it sparingly for exceptional states such as validation failure; it must return to zero opacity.
- When `choreography` contains `camera-error-shake`, the renderer uses the first light-leak/glow target as the focus origin, briefly zooms and shakes the diagram stage, then deterministically returns to rest.
- Error camera motion applies only to the diagram stage. Headline and subtitle/caption zones remain stable so feedback reads as UI state, not an edit glitch.
- No error effect may repeat indefinitely or use wall-clock/random motion.


## Dynamic HyperFrames motion

- Motion-heavy explanation scenes may set `hyperframesMotion.stage = "full-bleed"`. This removes the horizontal stage gutter while headline and caption safe areas stay fixed.
- `cameraTrack` is a sequence, not a single camera command. Each keyframe focuses a diagram node (or center), carries the previous camera state forward, and may increase scale progressively through the scene.
- Prefer progressive depth for expanding requirements: begin around 1.02–1.08, reach 1.3+ as constraints accumulate, and reserve 1.45–1.55 for the strongest implementation/error/policy moments. A final spring-soft pullback may restore context.
- `spring-soft` is critically damped (no visible overshoot), `spring-snappy` is lightly under-damped (felt more than seen), and `spring-bouncy` is the rare stronger physical settle. All three use a deterministic closed-form spring curve and never loop.
- `objectMotions` animate semantic objects independently of diagram geometry. Use `pop` for a new field, `grow` for accumulating requirements, `pulse` for emphasis, and `settle` for a short corrective arrival.
- Do not reset camera framing between focus changes. The feeling should be one continuous camera travelling through a single living interface.
- Full-bleed motion is allowed to visually bleed under the safe-area gutters, but captions/headlines must remain readable and stable.


## Phone that grows with messages (`phoneStory`)

- Use it when the subject is one app changing in response to what somebody typed. Set `phoneApp` on the manifest and `phoneStory` on every body scene; the phone, composer and chat stay on one continuous stage across scenes.
- `phoneStory.cues` anchor to narration beats (`beat`, `offset` in seconds), so typing, sending and screen changes follow the measured speech.
- A manifest names known parts, screens, icon steps and levels. App markup lives in `shorts/scripts/aurora-phone-story.mjs`; arbitrary HTML is still rejected.
- `draw` writes an app's known strokes in order, `layer` moves one known overlay, `headline` swaps the heading mid-scene (`size: big` for one short result), and `composer` hides the chat box so the phone can use that space. App-only styles go in a CSS file named by the app's `css`.
- Recorded narration: give every scene `narrationAudio.file` (mp3 or wav under `shorts/public`) and the shared last page `narrationAudio.cta.file` on the manifest. Recordings play at 1x unless `narrationAudio.rate` says otherwise; reels without files keep the OpenAI voice at 1.25x.
- Bubbles are quotations. Copy them from the source, typos included, and never invent one.
- `holdAfterSeconds` on a scene keeps the last picture on screen after the voice ends.
- Headline, captions and composer stay between y=232 and y=1528 to clear the Reels UI.
