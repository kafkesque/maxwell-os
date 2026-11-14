# BUNDLE 35 / 40 — `cluster_7781`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_7781.json`.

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

cluster_id: cluster_7781
band: 2
number of passages below: 2

[PASSAGE 1] source: Defining Visual Rhetorics (Charles A. Hill, Marguerite Helmers) (z-library.sk, 1lib.sk, z-lib.sk).md
event and to suggest more universal values that attach to the event in the public imagination. It is not unusual for iconic images to be appropriated to new contexts, creating analogies that recall past moments and suggest future possibilities. In this sense, visual images express particulars to evoke the universal. Very specific images such as news and documentary photographs echo in the public consciousness due to their subject matter, their unique composition, or their resemblance to other remembered images. The resonance of a news photo showing fire fighters raising a flag over the ruins of the World Trade Center in 2002 is due, at least in part, to a thematic resemblance to the image of a flag be- 179 180 EDWARDS

[PASSAGE 2] source: Defining Visual Rhetorics (Charles A. Hill, Marguerite Helmers) (z-library.sk, 1lib.sk, z-lib.sk).md
composition, or their resemblance to other remembered images. The resonance of a news photo showing fire fighters raising a flag over the ruins of the World Trade Center in 2002 is due, at least in part, to a thematic resemblance to the image of a flag be- 179 180 EDWARDS ing raised over the scene of a protracted and difficult battle in the war with Japan. Both photographs evoke values of collective effort and victory over threat, with the 2002 photo obviously building on the established rhetorical framework of its 1945 predecessor. An editorial cartoonist’s substitution of the flag in the Iwo Jima image with a baseball bat to comment on a different subject also exploits the existing framework of effort and victory, although ironically. The alteration of elements in the cartoon does not alter the obvious reference of Rosenthal’s Iwo Jima photograph because the compositional elements are both unique and familiar. Remembered and re-presented images transcend their positions in relation to specific events and create larger rhetorical frameworks that revive and reimagine the narratives that constitute cultural myths. Traditional rhetorical studies emanate from discursive texts; a more contemporary view allows for a range of textual possibilities ranging from Presidential speeches to a constellation of “image events” staged by antiglobalization activists.1 Although a single photograph or drawing may seemingly fail to offer the discursive complexity of a speech or a series of enacted visuals, rhetorical theory identifies modes of rhetorical presentation that are as condensed as pictorial images. Constructs such as culture types (Osborn) and ideographs (McGee) promote specific vocabularies of terms that function rhetorically as conditioning agents that guide human behavior and belief (McGee 426).

---

Return ONLY the JSON object described in rule 6. Nothing else.