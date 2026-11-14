# BUNDLE 29 / 40 — `cluster_51958`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_51958.json`.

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

cluster_id: cluster_51958
band: 2
number of passages below: 2

[PASSAGE 1] source: Info We Trust_Andrews, RJ_liber3.md
200 pounds modern minimum. [•] Value type overview motivated by Kirk (2016) pp. 100--105. [•] Many codes... exist primarily to... Norman (2013) pp. 86--87. [19] Rote learning and drill... Lakoff and Núñez (2000) p. 49. [20] It\'s not the numbers... Rosling et al. (2018) p. 20. [21] S. suffered from.... Rumsey (2016) pp. 120--121. [•] Storytellers of all stripes... Austin (2010) p. 34. [•] To see why encoding is necessary... Hofstadter and Sander (2013) pp. 172, 347. section [: Information Murmurs]

[PASSAGE 2] source: Info_We_Trust_How_to_Inspire_the_World_with_Data.pdf
200 pounds modern minimum. · Value type overview motivated by Kirk (2016) pp. 100-105. · Many codes... exist primarily to... Norman (2013) pp. 86-87. 19 Rote learning and drill... Lakoff and Núñez (2000) p. 49. 20 It's not the numbers... Rosling et al. (2018) p. 20. 21 S. suffered from.... Rumsey (2016) pp. 120-121. · Storytellers of all stripes... Austin (2010) p. 34. · To see why encoding is necessary... Hofstadter and Sander (2013) pp. 172, 347. : Information Murmurs

---

Return ONLY the JSON object described in rule 6. Nothing else.