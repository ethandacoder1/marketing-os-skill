# Creative

Code first. Renders are local and free; every renderer runs without API keys. Choose the cheapest engine that meets the brief:

| Need | `engine` | Aspect |
| --- | --- | --- |
| Show a working feature on the real site | `demo-video` | 16:9 |
| Motion piece, vertical ad, data story | `html-motion` (read the `product-launch-motion` technique first) | 9:16, 16:9, 1:1, 4:5 |
| Something that is not a website (phone app, shop, event, product) | `html-motion` around the owner's screenshots, photos or clips | any |
| Tips, how-to, listicle | `carousel` | 4:5 |
| Human scene | owner footage; generated media is not built in | |

## Social ads (9:16) are cut for retention
- 15-22 s, 230-260 wpm, a visual change about every 0.4 s, every cut on a spoken word. Demos (16:9) may breathe.
- Frame 0 is already moving, with sound and a caption. Hook of ten words or fewer that names the most surprising thing the product does.
- A second hook around 10 s: drop the music out, then hit. New color world each beat. Word-by-word captions, big words on the hits.
- Show the product doing something (gameplay, grading, a flip), not a list of screens. Film real gameplay; do not claim times a script played.
- End on one line and one button. Never hold the end card past two seconds.

## Voice, music, effects
1. **Voice:** optional. Captions with music work, and need nothing extra. For a voice, put one narration take in the campaign folder as `take.wav`
   and name it in scene.json: the owner's own recording, or a text-to-speech service whose terms allow ads for this audience. The owner supplies
   the file or runs the service; never ask for its key. Check every word with a local transcript. Re-record or splice; do not wave it through.
2. **Music and effects:** CC0, or licensed for ads, with the license recorded in rights.json. About one effect per second at most, each on
   something visible, under the voice.
3. **Mix:** `python -I mos/render/soundtrack.py <folder>`, in an environment with numpy and faster-whisper (this step only). Read the word list it prints and key cuts and cues to it.
   `tempo`/`gap` set ad pace; `place: true` sets each line at its own `at` for a demo.

## Steps
1. Work in `workspaces/<id>/assets/<campaign>/`. Look at the real page first, and note unproven claims on it: "#1", user counts,
   testimonials. Hide them in recordings (`hide` in scenes.json); never repeat them.
2. Read writing.md, then write `scene.json`: business_id, campaign_id, engine, aspect, duration_sec, fps, shots [{start, end, type, text, evidence}], caption,
   alt_text, cta_url with UTMs, max_paid_usd 0, publish false. Every word seen or heard must be in it; the renderer refuses other text.
   `evidence` lets a number through when that number is in the source; every other claim needs `claim-add`.
3. `demo-video`: also write `scenes.json`; each voice line and card text must appear in a shot. To edit a field: click, press
   `Control+End`, then type without `into`, or the text lands mid-word.
   `html-motion`: write `film.html` (async `READY`, pure `seek(t)`, `data-fit` on text, local files only). examples/hello-ad/
   is a complete one that renders as it is.
   `carousel`: the template needs only scene.json.
   Set `product_ref` to the product commit you filmed, so `drift` can say when the footage is out of date.
4. `creative-check`, `creative-render`, `creative-qc`.
5. **Look at `out/sheet.png`, and at full-size frames wherever something is clicked, typed or flipped. Listen, or transcribe.** QC cannot see a
   mirrored card, a half-typed word or a cropped button; all three passed QC during development. Fix and repeat.
6. Write `rights.json`: one row per input file, plus `font:`, `voice:` and `music:` rows.
7. `creative-package <id> <campaign> --reviewed "<what you saw and heard>"` stages it for the owner's signature.
8. Make the posting kit and covers (growth.md, "Posting kit") and deliver them with the video.

**Use the real product.** Default to the signed-in app, never homepage mockups. `app-login <id>` opens a window for the owner to sign in;
`creative-capture <id> <campaign> --script <file>.json` shoots it read-only. Use a showcase account or demo data the owner agreed to, list
private names under `private`, and mask account UI. Public pages need no sign-in: `"signed_in": false`. For a demo or development copy running on
this computer, set `local_app = "http://localhost:<port>"` in business.toml and use it as `base`; writes are stopped there too, since a
development copy often talks to the live database. A capture exception (`capture_posts`, `capture_posts_once`) is the owner's to grant,
one exact URL at a time; remove a one-time exception as soon as it is used. Say on screen when footage shows paid features.

Screenshots otherwise come from the owner's public pages with sample material. Never record real customer data. Original work only.
Never run `video-shotcraft/publish/`: it posts to live accounts. `video-talkcraft` is excluded (noncommercial license).
