# Hyperframes Composition Brief: StudyForesight

## Objective
Create a short launch-style brag video for StudyForesight — an AI study platform that turns any uploaded document into spaced-repetition flashcards and a source-citing AI tutor.

## Output
- Composition directory: `brag-output/composition/`
- Rendered video: `brag-output/brag.mp4`
- Format: landscape — 1920x1080
- Duration: 21.6s

## Source Material
- Project root: `/Users/alexpicard/studyforesight`
- Primary files read:
  - `frontend/src/pages/Landing.tsx` (page composition order)
  - `frontend/src/features/landing/Hero.tsx` (hero headline, sticky notes, hole punch, index card, paper clip)
  - `frontend/src/features/landing/HowItWorks.tsx` (three steps, chalkboard section)
  - `frontend/src/features/landing/Features.tsx` (feature copy)
  - `frontend/src/features/landing/ChatPreview.tsx` (worksheet chat card, cited answer)
  - `frontend/src/features/landing/CTA.tsx` (closing copy)
  - `frontend/src/features/shared/retroTokens.ts` + `frontend/src/index.css` (`:root`) — exact palette
  - `frontend/src/pages/Documents.tsx` (upload drop zone, accepted formats, status polling)
  - `frontend/src/pages/Flashcards.tsx` (SM-2 grade buttons)
- Product name: **StudyForesight**
- Tagline / strongest claim: `Study Smarter, Not Harder.` — but the real flex is the citation: `Source: Cognitive Psychology Notes.pdf — p. 14`
- Key UI moments to recreate: the notebook-paper hero with the taped yellow sticky note; the file drop zone with its status chip; ruled index cards dealt onto paper with a paper clip; the worksheet chat card with a navy-bordered AI answer, yellow highlighter on key terms, and a stamped source citation; the SM-2 grade row.
- Copy that must appear verbatim:
  - `Study Smarter`
  - `Not Harder.`
  - `Drop to upload`
  - `PDF · DOCX · TXT · PNG · JPG · MP3 · WAV — up to 50 MB`
  - `Ready`
  - `FLASH CARD #1`
  - `Q: What is the SM-2 algorithm?`
  - `A: Spaced repetition scheduling that optimises long-term memory.`
  - `AI-generated flashcards.`
  - `Ask anything. Get cited answers.`
  - `What is the difference between short-term and long-term memory?`
  - `StudyForesight AI`
  - `Source: Cognitive Psychology Notes.pdf — p. 14`
  - `Again` `Hard` `Good` `Easy`
  - `Upload PDFs, DOCX, audio, images…` / `remember to review chapter 4!!` (Hero set dressing)
  - `StudyForesight`
  - `Start remembering.`
  - `Free plan available · No credit card required`

## Creative Direction
- Tone preset: `app-store`
- Creative direction: a warm handmade study-desk product film — paper, tape and ink doing the job of a slick SaaS promo
- Interpretation: clean, feature-forward, confident. Crisp slides and deals; no chaos. **Motion must be physical, not digital** — paper slides, cards land and settle, tape presses, a stamp hits. No glitch, no neon, no scale-bounce, no tech-y glow. Title case, medium weight, generous space. The product is treated as completely real.
- Angle: This product is dressed as a handmade study desk, not a SaaS dashboard. Every surface in the real app is cream ruled notebook paper with a red margin line, hole punches, index cards held by paper clips, and yellow sticky notes fixed with tape. So the video *is* a desk. The brag is that something this technically serious — pgvector RAG, SM-2 scheduling, cited retrieval — looks and feels like your own notebook.
- Hook: notebook paper rules itself in, `Study Smarter` writes on in handwritten ink, then a taped yellow sticky note slams down carrying `Not Harder.` with the app's real red highlight stripe.
- Outro / punchline: one giant yellow sticky tapes itself to the centre of the paper — `StudyForesight` / `Start remembering.`
- Avoid:
  - Generic SaaS language
  - Abstract filler visuals
  - Unrelated visual redesign
  - Any digital/sci-fi motion vocabulary — this is paper and ink
  - Glowing paper

## Visual Identity
Exact values from `frontend/src/features/shared/retroTokens.ts` and `frontend/src/index.css` `:root`.

- Background: `#faf9f0` (cream paper); panel `#f5f3e8`; index card `#fffef8`; graph paper `#f8f7ee`
- Text: `#1c1410` (ink); secondary `#3d2c22`; muted `#8a7f6e`
- Accent: `#1a3a5c` (navy — active states, AI voice); `#c0392b` (marker red — numbers, emphasis)
- Sticky notes: yellow `#fef08a` (text `#1c1410`), pink `#fda4af` (text `#7f1d1d`), blue `#bae6fd` (text `#1e3a5f`)
- Chalkboard: `#1e3320` / light `#243d29`, chalk heading `rgba(240,238,220,0.95)`
- Rule line `rgba(147,197,253,0.4)` at 32px · Red margin `rgba(239,68,68,0.35)` at x=51px · Tape `rgba(254,240,138,0.75)` border `rgba(200,175,60,0.4)` · Paper clip `#94a3b8` · Card border `#e0d9c8`
- Highlight stripe `rgba(239,68,68,0.55)` · Highlighter `rgba(254,240,138,0.8)` · Graph grid `rgba(99,102,241,0.12)` at 24px
- Card shadow: `3px 4px 12px rgba(0,0,0,0.1), 0 0 0 1px rgba(0,0,0,0.04)` · Sticky shadow: `2px 3px 8px rgba(0,0,0,0.15), 0 1px 0 rgba(255,255,255,0.5) inset` · Stamp shadow: `2px 3px 0 rgba(0,0,0,0.18)`
- Display font: **Kalam** (700) — headlines, flashcard fronts. Body font: **Patrick Hand** — body, labels, captions. Both are Google Fonts; the app's own `:root` falls back to a system sans stack, so bundle the fonts locally if the renderer allows, otherwise fall back to a system stack and keep the handwritten feel via the paper, tape and rotation rather than via a substitute novelty font.
- Visual references from the project: notebook paper (cream + 32px blue rules + red margin + hole punches down the left edge), taped sticky notes at ±1.5-4°, ruled index cards with paper clips, dashed upload drop zone with navy circular icon, worksheet chat card with red margin line and navy-bordered AI block.

## Storyboard
Use the storyboard in `brag-output/brag-plan.md` as the creative contract.

Scene summary:
1. **Hook — Study Smarter, Not Harder** — 3.2s (0.0-3.2) — paper rules in, `Study Smarter` writes on, taped yellow sticky slams in at 1.60s with `Not Harder.` and the red highlight stripe. Both lines must be readable.
2. **Drop in anything** — 4.0s (3.2-7.2) — real drop zone; cursor drags a file; zone highlights navy + `Drop to upload` at 3.70s; `Cognitive Psychology Notes.pdf` lands; chip walks `PENDING → PROCESSING → Ready`, snapping green at 5.80s. Must read: `Drop in anything.` and the accepted-formats line.
3. **AI-generated flashcards** — 4.4s (7.2-11.6) — three ruled index cards dealt one at a time at 7.91 / 8.96 / 10.01s (every other beat), fanned -2°/-7°/+6°, paper clip hooks the front card. Cards 2 and 3 are blank ruled cards (the deck's edges) — copy on them would sit under the front card. Front card must read: `FLASH CARD #1`, the `SM-2` question (SM-2 in marker red), the answer line.
4. **Ask anything. Get cited answers.** — 4.8s (11.6-16.4) — worksheet card; question types in over ~1.3s; navy AI block opens at 12.65s; answer writes in with yellow highlighter on the two key terms; source line **stamps** in at ~15.3s. **Keep the answer to ≤10 words** — the full landing-page sentence will not read in this window.
5. **Spaced repetition, running** — 2.4s (16.4-18.8) — `Again Hard Good Easy` row slides up as one scannable set; cursor taps `Good` at 17.91s; card flies off, next slides in, `Due today 24 → 23` ticks (24→23, not 12→11: Kalam's `1` is a bare stroke and `11` read as a quote mark).
6. **Outro — Start remembering.** — 2.8s (18.8-21.6) — desk clears; large yellow sticky tapes down at centre at 20.02s with `StudyForesight` / `Start remembering.` / fine-print CTA subline. Holds still to 21.6s.

Per-scene reading holds are specified in `brag-plan.md` and must be respected — every required line clears its floor (short label ≥0.8s settled; sentence ≥0.3s/word). Keep entrances snappy (0.3-0.6s) and then hold.

## Audio
- Audio role: warm bed with motion-matched paper and card accents
- Audio arc: warm bed from 0.0s under a physical SFX layer; slight dip under the Scene 4 typing so the key ticks read; the citation stamp is the peak; bed fades out across the final ~1.2s so `Start remembering.` lands in near silence.
- Music: `happy-beats-business-moves-vol-11-by-ende-dot-app.mp3` (114.84 BPM, 87.6s)
- Music treatment: start 0.0s, volume ~0.32, short fade-in over ~0.4s, fade out over the last ~1.2s. Bed sits under the SFX layer throughout.
- Music cue guidance: bundled preset at `<skill-dir>/assets/music/cues/happy-beats-business-moves-vol-11-by-ende-dot-app.music-cues.json` (also `.md`). Strong cues to target: **1.60s** (sticky slam), **3.70s** (file drop), **5.80s** (`Ready`), **8.96 / 9.50s** (card landings), **12.65s** (AI block opens), **17.91s** (tap `Good`), **20.02s** (outro sticky). Beat grid spacing 0.5225s — **sequential text must snap to every other beat (~1.05s), never every beat.** Lock 2-3 strong cues; treat the rest as bias only and prefer readability wherever they conflict.
- Audio-reactive treatment: subtle — let bed RMS add a faint breath to the paper's drop shadow depth and the sticky notes' rest angle/presence. **No waveform or equalizer visuals, no pulsing glow, and paper must never glow.** If extraction is unavailable, skip it and note it rather than blocking the render.
- Audio-coupled moments:
  - Scene 1, 1.60s — sticky-note slam (physical tape/paper press)
  - Scene 2, 3.70s — file dropping into the zone; 5.80s — `Ready` chip confirm
  - Scene 3, 7.91 / 8.96 / 10.01s — three index cards landing, one accent each
  - Scene 4, 11.7-13.0s — per-character typing ticks (quiet); 12.65s — AI panel opening; ~15.3s — citation stamp (the video's loudest moment)
  - Scene 5, 17.91s — cursor tap on `Good`; ~18.1s — graded card sliding away
  - Scene 6, 20.02s — tape press as the outro sticky lands; nothing after it
- SFX selection guidance: physical and warm, matched to the gesture. Because the aesthetic is paper on a desk, **prefer the warm `impact/impactWood_*` family over the bright `casino/card-place-*` family for the three repeated card landings** — `card-place-*` and most `card-slide-*` are high high-frequency risk and get hissy when repeated. Suggested set (Hyperframes may adjust after the animation exists):
  - sticky slam → `impact/impactSoft_medium_001.ogg` @ ~0.70 (low HF risk, warm)
  - file drop → `interface/drop_002.ogg` @ ~0.65 (warm)
  - `Ready` chip → `interface/bong_001.ogg` @ ~0.55 (low HF risk, warm, 0.12s)
  - three cards → `impact/impactWood_light_000.ogg` / `_002.ogg` / `_004.ogg` @ ~0.60 / 0.58 / 0.56 (warm, 0.27s — reads as card-on-desk)
  - typing → `keyboard/keypress-*.wav` randomized across the set @ ~0.22
  - AI panel opens → `impact/impactSoft_medium_000.ogg` @ ~0.55
  - citation stamp → `impact/impactWood_medium_000.ogg` @ ~0.85 (the peak — reads as a rubber stamp)
  - tap `Good` → `ui/click2.ogg` @ ~0.65 (low HF risk)
  - graded card slides off → `casino/card-slide-1.ogg` @ ~0.50 (the only medium-risk card sound)
  - outro sticky → `impact/impactBell_heavy_004.ogg` @ ~0.55 (warm, 0.30s)
- SFX analysis guidance: `<skill-dir>/assets/sfx/sfx-analysis.md` / `.json`. Prefer low/medium HF risk for anything repeated. The citation stamp must remain the loudest single cue; the outro must not exceed it.
- Exact SFX choice: Hyperframes should confirm filenames, timestamps, density, and volume against the implemented animation.
- Audio files: copy the chosen music and SFX into `brag-output/composition/assets/`.

## Hyperframes Instructions
Load the composition-building Hyperframes domain skills — `hyperframes-core` (composition contract + `data-*` timing), `hyperframes-animation` (motion), `hyperframes-creative` (design spec, beats, audio-reactive), `hyperframes-keyframes` (seek-safe keyframes), and `hyperframes-cli` (lint/check/render). /brag is its own workflow: do not enter the `hyperframes` entry-point intent interview and do not route into its generic promo / launch-video workflow. Prefer native Hyperframes conventions over anything in `/brag`.

Requirements:
- Show at least one real UI, copy, or visual element from the source project. (This brief specifies many — the drop zone, the flashcard, the cited answer, and the grade row are all real.)
- Keep all text readable in the final render; honour the per-scene reading holds in `brag-plan.md`.
- Keep the video within 15-25 seconds (target 21.6s).
- Include the planned music/SFX layer.
- Treat `/brag` audio notes as guidance, not a fixed cue sheet. Confirm SFX after the visual animation exists.
- Treat music cue metadata as optional timing hints; ignore cues that hurt readability, pacing, or the product story.
- Major reveals may move toward nearby strong cues within ~0.15s; smaller entrances may align to nearby beats within ~0.10s. Use 2-3 strong-cue locks, marked `// beat-locked`. Mark sequential reveals `// beat-grid`.
- Use SFX to support motion and interaction; restraint over density.
- Honour the music fade-out and the Scene 4 dip.
- Wire at least one visual element to per-frame audio data for a subtle audio-reactive treatment, per `hyperframes-creative`. Avoid waveform/equalizer visuals, particles, strobing, or heavy pulsing.
- Use local assets for audio and any runtime dependencies; never absolute paths.
- Run `hyperframes check` before render — it is brag's single gate.
