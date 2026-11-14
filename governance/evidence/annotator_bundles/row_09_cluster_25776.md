# BUNDLE 09 / 40 — `cluster_25776`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_25776.json`.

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

cluster_id: cluster_25776
band: 2
number of passages below: 2

[PASSAGE 1] source: Saussure_Ferdinand_de_Course_in_General_Linguistics_1959.md
other races use the idiom, this is only because it has been imposed upon them through conquest? No doubt nations often adopt or are forced to submit to the language of their conquerors (e.g. the Gauls after the victory of the Romans) but this does not explain everything. For , instance, even if they had subjugated so many different populations, the Germanic tribes could not have absorbed all of them; we would have to imagine a long period of preliistoric domination and still other unsubstantiated circumstances. ANTHROPOLOGY AND PREHISTORY 223 Consanguinity and linguistic community apparently have no necessary connection, and we cannot draw conclusions from one and apply them to the other; consequently, in the numerous instances where anthropological and linguistic evidence do not agree, it is not necessary to set the two types of evidence in opposition or to choose between them each type retains its own value. ; 2. Ethnic Unity

[PASSAGE 2] source: Saussure_Ferdinand_de_Course_in_General_Linguistics_1959.md
conclusions from one and apply them to the other; consequently, in the numerous instances where anthropological and linguistic evidence do not agree, it is not necessary to set the two types of evidence in opposition or to choose between them each type retains its own value. ; 2. Ethnic Unity What can we learn from the evidence furnished by language? Racial unity alone, a secondary force, is in no way necessary for linguistic community. But there is another type of unity — the only crucial type —which is of infinitely greater importance and which is constituted by the social bond: ethnic unity [ethnisme]. By this I mean a unity based on the multiple relations of religion, civilization, common defense, etc., which spring up even among nations of different races and in the absence of any political bond. Between ethnic unity and language is established the mutual relation mentioned earlier (see p. 20).The social bond tends to create linguistic community and probably imposes certain traits on the common idiom; conversely, linguistic community is to some extent responsible for ethnic unity. In general, ethnic unity always suffices to explain linguistic community. For example, in the early Middle Ages a Romance ethnic unity, in the absence of any political bond, linked nations of the most varied origins. Reciprocally, on the question of ethnic unity, we must first consult language. The information that it provides takes precedence over everything else. Here is one example. In ancient Italy the Etruscans Hved alongside the Latins. If we try to determine what the two nations had in common in the hope of tracing them back to the same origin, we can call up everything that they transmitted (monuments, reUgious rites, political institutions, etc.) and still lack the assurance that language provides immediately.

---

Return ONLY the JSON object described in rule 6. Nothing else.