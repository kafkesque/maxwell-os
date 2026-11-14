# BUNDLE 32 / 40 — `cluster_56857`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_56857.json`.

**DO THIS ONE FIRST** — band 2 is the highest-value band.

---

You are an expert analyst building an **answer key**. Your output will be used to measure a separate extraction system, so accuracy matters more than completeness: a wrong principle is worse than a missing one.

Read the PASSAGES at the end of this message. Write down the principles those passages actually teach — the general, transferable claims an experienced practitioner would take away and reuse. For each principle, quote the exact sentence(s) from the passages that state or support it.

SIX RULES:

1. GROUND EVERY PRINCIPLE IN A VERBATIM QUOTE. The `quote` field must be copied character-for-character from the passages, 10-40 words, no paraphrasing, no combining two passages. If you cannot quote it, you did not find it: drop the principle. A machine will check every quote against the source text and count a miss as a fabrication.
2. A PRINCIPLE IS GENERAL, NOT A FACT. "Hannibal crossed the Alps in 218 BC" is a fact. "A smaller force can beat a larger one by making the larger one's own momentum the trap" is a principle. Exclude dates, names, statistics, plot, definitions of jargon, and any description of what a document is ABOUT rather than what it teaches.
3. NO ABSTRACTION INFLATION. Do not widen a specific observation into a universal law. Keep the scope the passage claims.
4. NONE IS VALID AND EXPECTED. If the passages are front matter, a table of contents, references, boilerplate, or prose with no transferable claim, return "principles": [] and "none": true. Guessing corrupts the measurement.
5. NO CROSS-PASSAGE SYNTHESIS. Write principles per passage, then remove duplicates. Do not invent a grand principle that no single passage states.
6. OUTPUT JSON ONLY. No preface, no commentary, no markdown fences. Exactly this shape:

{"cluster_id":"<the id given below>","none":false,"principles":[{"name":"short label, 2-6 words","claim":"one sentence stating the principle","quote":"verbatim sentence(s) copied from the passages","passage_index":1}]}

CALIBRATION:
- REJECT (fact): {"name":"Cannae","claim":"Hannibal won at Cannae in 216 BC","quote":"..."}
- ACCEPT (principle): {"name":"Design over decision","claim":"A strategist often constructs a novel response rather than choosing among given options, so strategy work resembles design more than selection.","quote":"many effective strategies are more designs than decisions","passage_index":2}
- ACCEPT (nothing to extract): {"cluster_id":"...","none":true,"principles":[]}


---

PASSAGES

cluster_id: cluster_56857
band: 2
number of passages below: 2

[PASSAGE 1] source: Michael Pollan - How to Change Your Mind - 2018.pdf
Thousands of these stones were smashed by the Spanish, but two hundred are known to survive, and Stamets owns sixteen of them. Most of the surviving stones have been found in the Guatemalan highlands, often when farmers are plowing their fields; some have been dated to at least 1000 B.C. As Stamets carried the heavy stones, one by one, from their cabinet to the coffee table, where he arranged them with great care, he looked like an altar boy, handling them with the sobriety appropriate to irreplaceable sacred objects. It occurred to me Paul Stamets is R. Gordon Wasson's rightful heir. (Wasson, too, collected mushroom stones, some of which I saw at Harvard.) He shares his radically mycocentric cosmology and sees evidence wherever he looks for the centrality of psychoactive mushrooms in culture, religion, and nature. Stamets's laptop is crammed with images of Psilocybes taken not only from nature (he's a superb photographer) but also from cave paintings, North African petroglyphs, medieval church architecture, and Islamic designs, some of which recall the forms of mushrooms or, with their fractal geometric patternings, mushroom experiences. I confess that try as I might, I often failed to find the mushrooms lurking in the pictures. No doubt the mushrooms themselves could help.

[PASSAGE 2] source: Michael Pollan - How to Change Your Mind - 2018.pdf
for having shared the divine mushrooms with R. Gordon Wasson and, in turn, the world. 'From the moment the foreigners arrived,' she told a visitor, 'the saint children lost their purity. They lost their force; the foreigners spoiled them. From now on they won't be any good.' · · · WHEN THE NEXT MORNING I came downstairs, Paul Stamets was in the living room, arranging his collection of mushroom stones on the coffee table. I had read about these artifacts but had never seen or held one, and they were impressive objects: roughly carved chunks of basalt in a variety of sizes and shapes. Some were simple and looked like gigantic mushrooms; others had a tripod or four-footed base, and still others had a figure carved into the stipe (or stem). Thousands of these stones were smashed by the Spanish, but two hundred are known to survive, and Stamets owns sixteen of them. Most of the surviving stones have been found in the Guatemalan highlands, often when farmers are plowing their fields; some have been dated to at least 1000 B.C.

---

Return ONLY the JSON object described in rule 6. Nothing else.