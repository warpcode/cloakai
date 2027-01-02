---
name: natural-writing
description: Use when drafting, revising, or reviewing articles, docs, copy, or release notes for plain, human-sounding prose free of AI tells, promotional fluff, and chatbot residue.
user-invocable: false
disable-slash-command: true
---

# Natural Writing

Goal: text that says something specific, plainly, in the register the reader expects. Fixing surface tells is not enough. Most tells are symptoms of a deeper problem: nothing concrete to say, so the model pads with significance, adjectives and structure. Fix the cause first.

## Modes

- **Draft**: apply the core rules while writing. Load references only if the text type needs them.
- **Revise**: run `@scripts/scan_tells.py` on the text, then work through the hits using the references. Do not just swap flagged words for synonyms; rewrite the sentence.
- **Review only**: report findings as a table (tell, example quote, why it matters, suggested rewrite). Do not rewrite unless asked.

## Core rules (always apply)

1. **Be specific or cut it.** Replace claims of importance ("plays a pivotal role") with the fact that shows it ("handles 40% of orders"). If no fact exists, delete the sentence.
2. **Use plain verbs.** Prefer "is", "has", "uses" over "serves as", "stands as", "boasts", "features".
3. **No ritual structures.** No reflexive triplets, "not only X but also Y", "it's not X, it's Y", "from X to Y" when X and Y are not ends of a real range.
4. **No closing moral.** Do not end paragraphs with "-ing" clauses that interpret ("…, highlighting its importance"). Do not add "In summary" / "Overall" paragraphs to short texts.
5. **Neutral tone.** No travel-brochure adjectives (vibrant, nestled, rich, breathtaking, renowned) unless quoting.
6. **Attribute or drop.** "Experts say" / "has been described as" needs a named source. Otherwise remove.
7. **Format for the medium.** Prose by default. Bold only for genuine warnings or UI labels. Sentence-case headings. No emoji in headings or bullets.
8. **No chatbot residue.** Remove "Certainly!", "I hope this helps", "Great question", knowledge-cutoff notes, "as an AI", placeholder brackets.
9. **Vary rhythm naturally.** Mix sentence lengths. Repeating a noun is fine; cycling synonyms ("the city… the metropolis… the urban centre") is not.
10. **Keep the author's voice.** When revising someone else's text, change only what is a tell or an error.

## References (load when relevant)

| File | Load when |
|---|---|
| `@references/vocabulary.md` | Word-level tells: AI-favoured words and replacements |
| `@references/content.md` | Inflated significance, promotional tone, vague attribution, hedging, "challenges and future" endings |
| `@references/structure.md` | Sentence and paragraph patterns: triplets, parallelisms, -ing tails, summaries, synonym cycling |
| `@references/formatting.md` | Markdown, bold, headings, lists, em dashes, emoji, quotes, citations/URLs |
| `@references/communication.md` | Chat residue, sycophancy, disclaimers, placeholders, meta-commentary |
| `@references/examples.md` | Before/after rewrites to calibrate output |

## Revision workflow

1. `python3 <skill-dir>/scripts/scan_tells.py [--json] [--] <file>` (omit `<file>` or pass `-` to read stdin; use `--` before dash-prefixed filenames). Exit codes: `0` ok, `1` read error, `2` usage error.
2. Read the density score. Above ~3 hits per 100 words usually means the problem is content, not wording: rewrite from the facts up.
3. Fix in this order: content → structure → vocabulary → formatting → communication residue.
4. Re-scan. Zero hits is not the goal; a word like "crucial" is fine once. Aim for no clusters and no pattern repeated.
5. Read the result aloud (mentally). If a sentence sounds like a press release or an encyclopaedia summary nobody asked for, rewrite it.

## Guardrails

- The scanner is a heuristic. Never treat its output as proof text is AI-written, and never use it to judge a person.
- Do not "launder" text: removing tells from unsourced or invented claims makes them harder to spot, not true. Flag unverified facts instead.
- Match the requested locale spelling (e.g. British English) and the house style if one is given; house style overrides this skill.

## Eval reporting

When running or reporting an eval:

1. Report pass/fail for the eval package separately from findings in any fixture text.
2. Label scanner output or rewrite examples from synthetic fixtures as **test fixture results**, not as repository findings.
3. Do not imply that a fixture problem requires a workspace change.
4. List a repository finding only when the cited text exists in a repository file or the user supplied that text for review.
5. State explicitly whether any repository change is required. If the eval itself is all that was run, say: "No repository changes are required."

## Maintenance Guide

- Run `python3 -m unittest discover -s skills/natural-writing/scripts/tests -p "test_*.py"` after updating `@scripts/scan_tells.py` patterns or CLI flags.
- Re-validate `evals/skills/natural-writing/evals.json` with `python3 scripts/evals.py evals/skills/natural-writing/evals.json` (and `--mode triggers`) after edits.

## Further reading

- [Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing)
