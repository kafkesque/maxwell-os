# BUNDLE 17 / 40 — `cluster_37465`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_37465.json`.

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

cluster_id: cluster_37465
band: 2
number of passages below: 2

[PASSAGE 1] source: Visual and Multimodal Communication Applying the Relevance Principle (Charles Forceville) (z-library.sk, 1lib.sk, z-lib.sk).md
complete (such as the full version of “he went to the bank”: “Simon Lewis went to a financial institution situated at 32 Tottenham Court Road in London between 2.00 and 2.30 on 18 May 1999,” Carston 2002: 29) require further processing work. All utterances, that is, are linguis- tically underdetermined. What is done to develop “he went to the bank” into “Simon Lewis went to a financial institution . . .” begins by tracing “he went to the bank” to its underlying “logical form.” Sperber and Wilson state that “it is in virtue of its logical form that a conceptual representation is involved in logical processes and enters into relations such as contradiction or implica- tion with other conceptual representations” (Sperber and Wilson 1995: 72). Carston elucidates: Having identified a particular acoustic (or visual) stimulus as linguistic, this system [i.e., the parser or language perception module in the brain, ChF] executes a series of deterministic grammatical computations, or mappings, resulting in an output representation, which is the semantic representation, or logical form, of the sen- tence or phrase employed in the utterance. It is a structured string of concepts, with certain logical and causal properties, but it is seldom, if ever, fully propo- sitional. It is a kind of template or schema for a range of possible propositions, rather than itself being a particular proposition. As a “schema,” it is a formula that contains slots to be filled; what may go into a given slot may be partially constrained by a procedure which specifies how to go about filling it. Such a for- mula necessarily requires the second type of cognitive process, pragmatic infer- ence to develop it into the proposition the speaker intended to express (2002: 57).

[PASSAGE 2] source: Visual and Multimodal Communication Applying the Relevance Principle (Charles Forceville) (z-library.sk, 1lib.sk, z-lib.sk).md
what may go into a given slot may be partially constrained by a procedure which specifies how to go about filling it. Such a for- mula necessarily requires the second type of cognitive process, pragmatic infer- ence to develop it into the proposition the speaker intended to express (2002: 57). Logical forms, then, are the output of linguistic decoding. The logical form of “he went to the bank” could be formulated as “some person(s) relocated [in a specific manner, using a specific mode of transport, under specific circumstances] [from a specific place] toward a specific place.” This is the “tem- plate” of which “he went to the bank” is one possible manifestation (“they moved to the mall” is another one). In RT it is crucial that the logical form is a “syntactically structured string of concepts with some slots, or free variables, indicating where certain contextual values (in the form of concepts) must be supplied” (Carston 2002: 64, emphasis mine, ChF). Many linguists have R e l e va n c e T h e or y — B a s i c s [ 43 ] 4

---

Return ONLY the JSON object described in rule 6. Nothing else.