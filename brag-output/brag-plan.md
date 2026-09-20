# Brag Plan: StudyForesight

## What is this app?
Upload any document — PDF, DOCX, a photo of your notes, even an audio recording — and StudyForesight turns it into spaced-repetition flashcards plus an AI tutor that answers questions and cites the exact page it got the answer from.

## The angle
This product is dressed as a **handmade study desk**, not a SaaS dashboard. Every surface in the real app is cream ruled notebook paper with a red margin line, hole punches, index cards held by paper clips, yellow sticky notes fixed with tape, and a chalkboard-green section. The type is handwritten (Kalam / Patrick Hand).

So the video does not animate abstract "AI" imagery. **The video is a desk.** Paper slides, cards get dealt, a sticky note gets taped down, a source citation gets stamped. The brag is that something this technically serious (pgvector RAG, SM-2 scheduling, cited retrieval) looks and feels like your own notebook.

The single strongest flex is the citation line — `Source: Cognitive Psychology Notes.pdf — p. 14`. Every AI study tool claims answers. This one shows its page number.

## Hook (first 2-3 seconds)
Cream notebook paper rules itself in, hole punches down the left edge. `Study Smarter` writes on in handwritten ink — then a yellow sticky note **slams** down rotated -1.5°, a strip of tape across its top, carrying `Not Harder.` with the app's real red highlight stripe struck through it.

It's the actual hero of the actual landing page, and it earns the next 20 seconds because it looks handmade in a category that never does.

## Key moments (the middle)
- **The drop zone accepting a real file.** The dashed upload zone highlights navy, `Cognitive Psychology Notes.pdf` lands, and the status chip walks `PENDING → PROCESSING → Ready` — the real states the real app polls for.
- **Three index cards dealt onto the paper, one at a time**, paper clips attached, the front one carrying the real flashcard copy: `Q: What is the SM-2 algorithm?`
- **The cited answer.** Question types into the worksheet card, the navy-bordered AI block opens, key terms get the yellow highlighter, and then the source line **stamps** in with a page number.
- **The grade row.** `Again / Hard / Good / Easy` — a cursor taps `Good`, the card flies off, the due counter ticks down. This is SM-2 actually running.

## Outro / punchline
The desk clears. One giant yellow sticky note tapes itself to the centre of the paper: `StudyForesight`, and under it the landing page's own closing line — `Start remembering.`

## User flow worth showing
Taken straight from the real app (`pages/Documents.tsx`, `pages/Flashcards.tsx`, `features/landing/ChatPreview.tsx`):

1. **Entry** — drag a file onto the drop zone (`PDF, DOCX, TXT, PNG, JPG, MP3, WAV — up to 50 MB`), watch it process to `Ready`.
2. **Key action** — ask the tutor a question about it and get an answer with a highlighted key term and a cited source page.
3. **Result** — review the generated flashcard and grade it `Good`; the due count drops.

Scenes 2-5 are this flow. Only Scene 1 and Scene 6 are marketing frames around it.

## Tone
- Preset: `app-store`
- Creative direction: a warm handmade study-desk product film — paper, tape and ink doing the job of a slick SaaS promo
- Interpretation: clean, feature-forward, confident. Reveals are crisp slides and deals, never chaotic. Motion is physical (paper slides, cards land, tape presses, stamps hit) rather than digital (no glitch, no neon, no scale-bounce). Title case, medium weight, generous space. Nothing winks at the camera — the product is treated as completely real, because it is.

## Format: landscape — 1920x1080
## Duration: 21.6s target

## Visual identity (from the project)
Pulled from `frontend/src/features/shared/retroTokens.ts` and `frontend/src/index.css` `:root`.

- Background: `#faf9f0` (cream paper); panel surface `#f5f3e8`; index card `#fffef8`
- Accent: `#1a3a5c` (navy — active states, AI voice) and `#c0392b` (marker red — numbers, emphasis)
- Text: `#1c1410` (ink), secondary `#3d2c22` (ink light), muted `#8a7f6e`
- Sticky notes: yellow `#fef08a`, pink `#fda4af`, blue `#bae6fd`
- Chalkboard: `#1e3320` with chalk text `rgba(240,238,220,0.95)`
- Rule line: `rgba(147,197,253,0.4)` · Red margin: `rgba(239,68,68,0.35)` · Tape: `rgba(254,240,138,0.75)` · Paper clip: `#94a3b8`
- Highlight stripe: `rgba(239,68,68,0.55)` · Graph paper grid: `rgba(99,102,241,0.12)` at 24px
- Display font: Kalam (handwritten, 700) — headlines and flashcard fronts
- Body font: Patrick Hand (handwritten) — body, labels, captions
- Strongest visual element: notebook paper — cream + 32px blue rules + red margin line at 51px + hole punches down the left edge. Then the taped sticky note.

## Share copy (draft)
Upload a PDF, a lecture recording, or a photo of your notes — StudyForesight turns it into flashcards and an AI tutor that cites the exact page. Built to look like your notebook, not a dashboard.

## Audio direction
- Role: warm bed with motion-matched paper and card accents
- Music: `happy-beats-business-moves-vol-11-by-ende-dot-app.mp3` (114.84 BPM, 87.6s — plenty of headroom)
- Music treatment: start at 0.0s so the 1.60s strong cue lands on the sticky-note slam. Sit the bed low under the SFX layer. Short fade-in over the first ~0.4s, fade out across the final ~1.2s of the outro so `Start remembering.` gets quiet air.
- Music cue guidance: preset read from `assets/music/cues/happy-beats-business-moves-vol-11-by-ende-dot-app.music-cues.md`. Target strong cues: **1.60s** (sticky-note slam), **3.70s** (file drops into zone), **5.80s** (`Ready` chip), **8.96s / 9.50s** (index cards landing), **12.65s** (AI answer block opens), **17.91s** (cursor taps `Good`), **20.02s** (outro sticky tapes down). Beat grid is 0.5225s; sequential text reveals must snap to **every other beat (~1.05s)**, never every beat.
- Audio-reactive treatment: subtle — let the bed's energy add a faint breath to the paper's drop shadow and the sticky notes' rest angle. No waveform bars, no pulsing glow. Paper does not glow.
- SFX posture: moderate, strictly motion-matched, physical. Paper slides for surfaces, card-place for each flashcard, a soft click for the cursor tap, a dry stamp-like hit for the citation. Nothing synthetic or sci-fi.
- Audio-coupled moments: the typed question (soft key ticks), each index card landing (card place), the file dropping in, the `Ready` chip, the citation stamp, the cursor tap on `Good`, the outro tape press.
- Restraint rule: this is `app-store`, not `chaotic`. No riser, no whoosh stack, no impact on every cut. At most one accent per visual event, and the citation stamp must be the loudest single moment in the video — it is the product's whole argument.

## Storyboard

### Scene 1 — Hook: Study Smarter, Not Harder — 3.2s (0.0-3.2)
Cream notebook paper fills frame; 32px blue rules draw in, red margin line at left, hole punches appear down the left edge. `Study Smarter` writes on in Kalam ink at ~64px. At **1.60s** a yellow sticky note (`#fef08a`) slams in rotated -1.5° with a tape strip across its top, carrying `Not Harder.` in Kalam with the real red highlight stripe (`rgba(239,68,68,0.55)`) struck through at 22% height. Both lines hold together to 3.2s.
Reading holds: `Study Smarter` settled 0.9-1.6 (0.7s) then continues visible to 3.2 — total read time well past floor. `Not Harder.` settled 1.75-3.2 (1.45s) vs 0.8s floor. Comfortable.
As built, two more real Hero elements are pinned to the right half so the frame reads as a desk rather than a web page with a wide margin: a blue sticky (`Upload PDFs, DOCX, audio, images…`) and a pink one (`remember to review chapter 4!!`). Both are decorative set dressing that settles at 0.34s / 0.50s, before the headline.
Sequential/interaction: yes — two-stage headline; ink line first, then the sticky slams as the second beat.
Audio intent: warm, inviting, immediately establishes "this is paper." The slam is the first real accent.
Audio-coupled idea: soft paper settle under the rules drawing in; one dry tape/paper press on the sticky slam at 1.60s.
Music: warm bed from 0.0s, quick fade-in.
Transition mood: clean → Scene 2

### Scene 2 — Drop in anything — 4.0s (3.2-7.2)
The real upload drop zone from `pages/Documents.tsx`: dashed border on `#f5f3e8`, navy circular icon. A cursor drags a file in; at **3.70s** the zone highlights — border to navy `#1a3a5c`, background `rgba(26,58,92,0.05)`, scale 1.005, label flips to `Drop to upload`. The file `Cognitive Psychology Notes.pdf` lands as a row. Its status chip walks `PENDING` → `PROCESSING` (with the real 3s-poll feel) → and at **5.80s** snaps to a green `Ready`.
On-screen text: heading `Drop in anything.` (held 4.2-7.2). Support line, small Patrick Hand: `PDF · DOCX · TXT · PNG · JPG · MP3 · WAV — up to 50 MB` (the app's real accepted-formats string, held ≥1.4s).
Reading holds: `Drop in anything.` 3 words, settled ~3.0s. Support line is a scannable list, settled ~1.6s. Chip labels are 1 word each, ~0.7s each but they are state feedback rather than required reads.
Sequential/interaction: yes — simulate the drag-and-drop, then the chip state walk PENDING → PROCESSING → Ready as three distinct arrivals.
Audio intent: the satisfying thunk of handing work over to something competent.
Audio-coupled idea: paper slide as the file drags in; a soft placement on the drop at 3.70s; one small affirmative tick on `Ready` at 5.80s.
Music: bed continues, unducked.
Transition mood: smooth wipe → Scene 3

### Scene 3 — AI-generated flashcards — 4.4s (7.2-11.6)
Heading, Kalam: `AI-generated flashcards.` Three index cards (`#fffef8`, 1px `#e0d9c8`, ruled with the 23/24px blue repeating gradient, drop shadow `3px 4px 12px rgba(0,0,0,0.1)`) are **dealt onto the paper one at a time** at **7.91s, 8.96s, 10.01s** — every other beat, 1.05s apart. They land fanned at -2°, -7°, +6°. A paper clip (`#94a3b8`) hooks over the top of the front card as it settles. As built, cards 2 and 3 are **blank ruled cards** — the deck's edges. They carry no copy at all, because any text on them sits under the front card and reads as buried fragments.
The front card carries the real flashcard copy: eyebrow `FLASH CARD #1`, then `Q: What is the` **`SM-2`** `algorithm?` (SM-2 in marker red `#c0392b`, 700), a dashed divider, then `A: Spaced repetition scheduling that optimises long-term memory.` in navy.
Reading holds: only the front card is a required read and it settles by 10.2s, holding 1.4s+ with the Q line short and the A line supporting. Cards 2 and 3 are rotated behind and carry no required text.
Sequential/interaction: yes — three cards arriving one by one, each on its own beat, each with a card-place sound.
Audio intent: tactile and generous — the feeling of a deck being made for you.
Audio-coupled idea: one card-place accent per arrival (three total), lightly varied so it doesn't read as a loop; a tiny metallic tick for the paper clip.
Music: bed continues; the card arrivals sit on the grid so they feel scored, not snapped.
Transition mood: slide → Scene 4

### Scene 4 — Ask anything. Get cited answers. — 4.8s (11.6-16.4)
The worksheet card from `features/landing/ChatPreview.tsx`: index card with the red margin line at 48px. Heading above: `Ask anything. Get cited answers.`
`You` avatar (yellow circle) then the question **types in** over ~1.3s: `What is the difference between short-term and long-term memory?`
At **12.65s** the AI block opens beneath it — `rgba(250,249,240,0.8)` panel with a 3px navy left border, `StudyForesight AI` label in navy. The answer writes in, trimmed to one readable line with the two key terms wearing the real yellow highlighter (`rgba(254,240,138,0.8)`): `Short-term memory holds 7±2 items; long-term memory stores indefinitely.`
Then at ~15.3s the source line **stamps** in below, slightly rotated, in Patrick Hand at 0.75 opacity: `Source: Cognitive Psychology Notes.pdf — p. 14`. It holds to 16.4s.
Reading holds: question types 11.7-13.0 then stays visible — skimmable, and it is the setup not the payload. Answer settled 13.4-16.4 (3.0s) for ~10 words — meets the 0.3s/word floor. Source line settled 15.5-16.4 (0.9s) past its 0.8s floor, and it is short and high-contrast. **Keep the answer to ≤10 words** — do not restore the full landing-page sentence, it will not read in this window.
Sequential/interaction: yes — simulate typing the question character by character, then the answer block, then the citation stamp as three distinct beats.
Audio intent: this is the argument. The stamp is the loudest, driest, most confident sound in the film.
Audio-coupled idea: soft key ticks under the typing (quiet, not a mechanical keyboard); a low settle as the AI panel opens at 12.65s; one dry stamp hit on the citation.
Music: bed dips very slightly under the typing so the key ticks read, then returns for the stamp.
Transition mood: smooth wipe → Scene 5

### Scene 5 — Spaced repetition, running — 2.4s (16.4-18.8)
The grade row slides up under the card: four buttons `Again` `Hard` `Good` `Easy` (the app's real SM-2 grades). A cursor moves to `Good` and at **17.91s** taps it — button depresses, the front card flies off to the upper right, and the next card slides up into its place. A small counter in the corner ticks `Due today 24 → 23`. (Built as 24→23 rather than 12→11: Kalam draws `1` as a bare vertical stroke, so `11` read as a quote mark on screen.)
Reading holds: the four grade labels arrive together as one scannable row, settled ~1.3s before the tap — they read as a set, not four sequential reads. The counter tick is reinforcement, not a required read.
Sequential/interaction: yes — simulate the cursor tap on `Good`; card exit and replacement is the consequence.
Audio intent: crisp, decisive, a little satisfying. The sound of progress.
Audio-coupled idea: one small UI click on the tap; a card slide as the graded card leaves and the next arrives; a faint tick on the counter.
Music: bed continues, lifting slightly into the outro.
Transition mood: clean → Scene 6

### Scene 6 — Outro: Start remembering. — 2.8s (18.8-21.6)
The cards and chrome clear off. The notebook paper stays. At **20.02s** one large yellow sticky note tapes itself down at centre, rotated -1.5°, tape strip across the top: `StudyForesight` in Kalam 700, and beneath it the landing page's own closing line `Start remembering.` in Patrick Hand. Small and muted under that: `Free plan available · No credit card required` (the real CTA subline). Everything holds still to 21.6s.
Reading holds: `StudyForesight` settled 20.2-21.6 (1.4s). `Start remembering.` settled ~20.4-21.6 (1.2s) past its 0.8s floor. Subline is fine print, not a required read.
Sequential/interaction: yes — sticky lands, then tape presses, then the tagline writes in just after.
Audio intent: warm landing, then quiet. Let the last beat breathe.
Audio-coupled idea: one tape press on the sticky at 20.02s. Nothing after it.
Music: bed fades out across the final ~1.2s so the card ends in near silence.
Transition mood: hold to black / final frame

**Music mood for this video:** upbeat-warm, restrained — a confident product bed, not a hype reel.
**Audio summary:** A warm 114 BPM bed runs the full 21.6s with every major visual event landing on a real strong cue; a physical SFX layer of paper slides, three dealt cards, soft key ticks and one dry citation stamp carries the product's texture, and the bed fades out under `Start remembering.` so the film ends on quiet paper.
