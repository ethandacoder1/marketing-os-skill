# Writing that is true and gets read

In blind tests this skill's copy was the one judges would publish, and plain Claude's was the one they enjoyed. Honest and flat still fails: nobody
reads it. Do both, in this order. For anything customers will read: posts, pages, emails, scripts, flyers.

## 1. Know the voice
`voice <id>` returns how the owner writes, their rules and what they changed before.
- Few or no samples? Look for some: their posts, emails, about page, commit messages, in what you already read. Put `---` lines between them and
  `voice-learn <id> <file> --source "<where>"`. Only words they wrote themselves, never yours.
- They changed your draft, or told you what to change? `voice-edit <id> --before @a.txt --after @b.txt --why "<their words>"`, at once and unasked.
- They state a rule ("no exclamation marks"): `voice-rule <id> "<rule>"`. A flagged phrase that really is theirs: `voice-rule <id> "<phrase>" --allow`.
Match the samples' humour, length, openings and plainness. One of their own lines, where it works hardest, beats three quoted.

## 2. Write it alive
Write this draft for one real person who could be looking at something else. Do not restate the brief: a list of the owner's facts is notes, not copy.
- **One idea per piece.** Pick the single most interesting true thing: the odd one, the honest one, the one with a picture in it. The rest waits or goes.
- **Open inside the reader's day**, on a moment they know. Then turn: what changes, how, what to do now. Give them a reason to read the next line.
- **Give a fact its meaning.** "Rye on Fridays only" is a fact. What does it mean for the person reading on a Thursday?
- **Say a thing once.** On a page, each section moves the reader on; if two sections say the same, cut one.
- **End with one easy thing to do**, said the way a person would say it.
- Vary the shape across a set: a question, a tiny story, a how-to, an opinion, a behind-the-counter moment. Three posts built alike read like a robot.
Read it aloud. If you would not send it to a friend, start again from a different idea.

## 3. Take out what is not true, without taking out the life
**Free to use, no proof needed:** jokes and exaggeration nobody could take as fact, opinions said as opinions, questions, invitations, the reader's own
situation ("it's 9pm and the notes are still in your bag"), what people commonly know, sensible tips on using this kind of thing.
**Never made up:** anything about this business that a customer could rely on or repeat. What it does, includes, costs or promises; how something is
made; what happened; who comes, how often, what they said; how it is going; how to book, pay, cancel or return; a memory or a study in the owner's mouth.
Leaving a name out does not make somebody's story yours to tell: no permission, no story.

When a line fails, do not just delete it. **Swap it for something true that does the same job**: a real detail, a question, a joke, the reader's side of it.
A piece that lost its best line needs a new best line. Then read it aloud again.

Two facts disagree (a date and its weekday)? Never pick one silently. Leave the owner's version out of the copy if you can, and tell them first thing.

## 4. Ask for the gold, afterwards
Deliver first. Then name the one to three details only the owner knows that would lift it most, as questions they can answer in ten seconds ("What went
wrong the first morning?"). Keep the answers with `evidence-add`, so the next piece starts richer.
