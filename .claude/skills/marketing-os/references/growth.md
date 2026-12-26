# Organic growth, social, leads, outreach

**Campaign:** one audience, one problem, one offer, one conversion action. UTMs on every link: source, medium, campaign, content.

**Social:** 2-3 strong posts a week per business beats daily filler. Repurpose one asset into native formats, each written for its platform.

## Text posts and a calendar
1. Pick one goal per post: `reach`, `trust`, `talk` or `sale`. At most half may sell. Run `learn` first: repeat what won, test one new thing.
2. Write `campaigns/<campaign>/posts.json`: `{"posts": [{"id", "platform", "date", "time", "text", "goal", "why", ...}]}`, with optional `first_comment`,
   `image` and `alt_text`. Platforms: linkedin, x, facebook, instagram (needs an image), threads, bluesky, google-business. `why` is one line for
   the owner: what this post is for. Dates are real and ahead; times are the customers' time.
3. Write each post by writing.md, for its platform. The first line has to work alone. Links go to the project's own site with utm_source=<platform>, utm_medium and utm_campaign=<campaign>.
4. `posts-check`, then `mos-qa`, then `posts-kit <id> <campaign>`: one `posts.txt` to copy from and a `calendar.ics`. Send the owner both.
   If Buffer is connected, offer drafts there instead (connections.md).

**Organic:** find relevant discussions, directories and partners in permitted sources. Log URL, date, fit and why joining helps.
Replies must be useful without a link and disclose affiliation. No mass scraping, fake engagement or automated comments and DMs.

## Posting kit (every video gets one)
The owner uploads by hand; `kit` checks and packages everything they need.
1. `drift <id>`: has the product changed since the video or the recorded facts? If so, re-check them, update `product.toml`, re-film what moved.
2. Re-check limits, AI labels and best posting times on the platforms' own help pages. Update `config/platforms.json` with the date when one moved.
3. Write `assets/<campaign>/post/post-kit.txt` in the layout of `examples/post-kit.txt` (layout only, all new words), one section for each of the
   project's `platforms`. One plain text file. A second cut, such as a wide demo, gets its own section with its own campaign name.
4. Write `post/covers.html`, one `<section class="still" id="tiktok-cover">` per image, from the video's real screens. Six words or fewer, readable
   at thumbnail size, and words inside the middle 3:4 for Instagram. `covers <id> <campaign>`, then look at them.
5. `kit <id> <campaign>` refuses wrong prices, dates, links, limits, sizes and unproven claims. Fix the text, not the rule.
6. Send the owner the video, `post-kit.txt` and the covers together.

What moves results: the first line and the cover; a caption that says what the viewer gets; a pinned question worth answering; one short link to
a page that works without signup. Say which features are paid, and never present demo scores as a student's.

## Learning from results
When the owner gives links or numbers: `posted <id> <campaign> <platform> <url> --hook "<first line>"`, then
`post-result <id> <url> '{"views": 0, "shares": 0}'` with only what they read off the app. `learn <id>` compares hooks within one platform, and says
"insufficient data" until three posts pass 500 views. Then it names an opening to `keep` only when its lead is more than luck would explain, and one
thing to `test_next`. Before writing the next batch, run it and say what you are keeping and what you are testing. Change one thing at a time.
If the owner's posted words differ from your draft, that is a `voice-edit`.

## Leads
The outreach module must be on. Open the company's own contact page and save it with `evidence-add <id> lead <url> <file>`. Then `lead-add` with
domain, company, contact, role, evidence_id, fit and confidence. The address must appear on that page: a guessed address is refused. One lead per
domain. Keep only what outreach needs. `lead-erase` deletes a person and blocks them; `leads-purge` applies the 180-day limit.

## Outreach
1. `outreach-draft` checks a one-to-one email that cites something real on their page. It needs the owner's sender name and postal address in
   `business.toml [outreach]`, an honest subject and a plain way to opt out.
2. The owner sends it themselves and tells you. Record it with `outreach-log <id> <domain> sent`.
3. Record `replied`, `bounced` or an opt-out at once (`suppress`). Any of them ends the sequence and cancels what was staged.
4. At most three emails per company, four days apart, ten a day.

A signal is a hypothesis about their business, never a claim of loss. No invented compliments.
