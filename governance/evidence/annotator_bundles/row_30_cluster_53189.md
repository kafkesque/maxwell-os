# BUNDLE 30 / 40 — `cluster_53189`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_53189.json`.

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

cluster_id: cluster_53189
band: 2
number of passages below: 2

[PASSAGE 1] source: Digital Art, Third edition (World of Art).azw3
the Basque region (2002), the robotically controlled searchlights could be manipulated by visitors over the Internet. Vectorial Elevation stands in the tradition of early computer-controlled outdoor light installations such as Otto Piene's (b. 1928) Olympic Rainbow (1972) and the laser sculptures of Norman Ballard (b.1950) and Joy Wulke (b. 1948). A very different approach to an architectural exploration of space in its connection to light as a structural element, are the installations of Austrian-born artist Erwin Redl (b. 1963). Redl's light projects are yet another example of work that uses the digital medium in a very minimal way and makes the subtlety of this use the focus of the work itself. For several years, Redl has created large-scale, site-specific installations from LED lights. These installations often present themselves as enormous 'curtains' consisting of a vast number of strings of the small LEDs. At times, the lights have been programmed to change colour slowly, adding yet another layer to the construction of space. Redl's Matrix series (since 2000) \[73\], in particular, seems to translate virtual space into a physical one: virtual space would not be visible and accessible without the screen's grid of light, which is an essential element of this space's construction. Matrix transposes the grids and planes of virtual space into physical environments, allowing users a direct visceral [experience] of an essentially immaterial space. The interplay between virtual and physical structures and architectures has also been the focus of the works created by Asymptote, a New York--based architectural office founded by Hani Rashid and Lise-Anne Couture in 1987. Asymptote's Fluxspace series is a study in different forms of intersections between the virtual and actual, striving to fuse the different qualities of both realms and translating features of the digital medium into actual space. keep

[PASSAGE 2] source: Digital Art, Third edition (World of Art).azw3
the same virtual environment simultaneously. The cyclists can see virtual representations of themselves and each other in the projection (bottom), and can verbally communicate if they come close enough. keep width_75 width_60 width_75 70\. Rafael Lozano-Hemmer, with Will Bauer and Susie Ramsay, Displaced Emperors (Relational Architecture #2), 1997 keep width_85 71\. Rafael Lozano-Hemmer, Vectorial Elevation (Relational Architecture #4), 2002. In this work, which was shown in Mexico (1999) and then in the Basque region (2002), the robotically controlled searchlights could be manipulated by visitors over the Internet. Vectorial Elevation stands in the tradition of early computer-controlled outdoor light installations such as Otto Piene's (b. 1928) Olympic Rainbow (1972) and the laser sculptures of Norman Ballard (b.1950) and Joy Wulke (b. 1948).

---

Return ONLY the JSON object described in rule 6. Nothing else.