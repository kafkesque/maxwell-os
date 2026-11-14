# BUNDLE 13 / 40 — `cluster_30179`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_30179.json`.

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

cluster_id: cluster_30179
band: 2
number of passages below: 2

[PASSAGE 1] source: The E-Myth Revisited Michael E. Gerber liber3.md
of them are totally [interdependent] , rather than independent of one another.] [That the success of your Business Development Program totally depends on your appreciation of that integration.] [ And that your Prototype is that integration.] [If you understand all of that, then this book has been worth our time.] [If you don't, take off the blindfold, because there's no going around one more time.] [We've got business to attend to.] [There's no time left to trust a dart in the dark.] [We were almost done.] [ Sarah knew it and I knew it.] [ All that was left was to tie the pieces together.] [ To help her to integrate everything we had talked about together.] [ To help her to see how it was all applicable---indeed, essential, to her business All About Pies.] ["I understand what you mean by Hard Systems," she said.] [ "The sign on my shop, the floors, the walls, the display cases, the tables, my people's uniforms, and so forth.] [ In other words, all of the visual elements of my business and the way they all fit together.] [ In fact, when it's all done correctly, the entire business should look like one fully integrated, beautifully designed system.]

[PASSAGE 2] source: The E-Myth Revisited Michael E. Gerber liber3.md
the display cases, the tables, my people's uniforms, and so forth.] [ In other words, all of the visual elements of my business and the way they all fit together.] [ In fact, when it's all done correctly, the entire business should look like one fully integrated, beautifully designed system.] ["I even understand what you mean by Information Systems," she continued.] [ "My ability to extract from the day-to-day operation of my shops (she was already thinking about four shops, rather than one!), how many pies are sold, what kind of pies, the time they were sold, how many customers came in each shop and when, how many bought pies to go, how many slices of pie were sold to eat on the premises, how many of the customers who bought pie to eat on the premises bought a pie to go, and so forth.] [ And I can imagine a good deal more than that I would like to know now that I've begun to think about it.]

---

Return ONLY the JSON object described in rule 6. Nothing else.