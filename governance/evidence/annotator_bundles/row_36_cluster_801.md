# BUNDLE 36 / 40 — `cluster_801`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_801.json`.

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

cluster_id: cluster_801
band: 2
number of passages below: 2

[PASSAGE 1] source: A Philosophy of Visual Metaphor in Contemporary Art (Mark Staff Brandl) (z-library.sk, 1lib.sk, z-lib.sk).md
The carnival as trope can best be seen as replaced by the trope as carnival. Borrowing a phrase from Morson in his essay "Tolstoy's Absolute Language" wherein he describes the novel in Bakhtin's eyes, we might say that all visual tropes "are framed by an implicit 'for instance.' "^58 ^ As we see, the works of various contemporary artists can be enlighteningly elucidated by looking into the philosophical applications of their visual metaphors. These include, but are not limited to, tropes of resistance in Mira Schor's art^59 ^ as assessed via Julia Kristeva^60 ^, especially in Schor's recent paintings on top of and correcting biased newspaper headlines. Equally illuminating can be uncovering the metonymies of Hans Georg Gadamer's ideas of "the limits of method" and "the circle of understanding," with the constituent "fusion of horizons"^61 ^ as attained in artist duo Alex Meszmer and Reto Müller's "democratic art" in their Transitory Museum of Pfyn, Switzerland;^62 ^ and the complex communal similes of interaction analogous to John Dewey's "double loops of learning"^63 ^ in Raoul Deal's interdisciplinary, intercultural community art, such as his recent United Migrant Opportunity Services mural project in Milwaukee, Wisconsin^64 ^. Dewey proposed that learning is more than the often-prevailing view described as "error and then correction." He believed learning to be a reiterating process of testing, learning, correction, and then re-testing, after modification of the underlying goal, which can be, and generally is, altered, thus seeing it as two loops of correction. Similarly, the philosopher of hermeneutics, Gadamer proposes that understanding is accomplished by coming to a situation with preconceptions, testing these and then necessarily altering one's judgment, resulting in ever-repeating circles through which one then deepens the comprehension of any whole through knowledge of its parts encountered in subjective yet open investigation.

[PASSAGE 2] source: A Philosophy of Visual Metaphor in Contemporary Art (Mark Staff Brandl) (z-library.sk, 1lib.sk, z-lib.sk).md
syntheses, but rather opportunities for even more productive conflict. Such struggle is subversive and liberating. Finally, Bakhtin's use of the carnival as metaphor is attractive, albeit perhaps too often cited. It is embodied in a delightful and culturally specific form in the wall murals (and accompanying festivals) of the Colectivo. Updated carnival. Art can, in such applications, undermine the dominant conventions and rules through jesting and unruliness, yet be deadly serious as well. In our time such festivities as Mardi Gras or Fastnacht often have disappeared, been commercialized beyond use, or have degenerated into exploitative, sexist, drunken sprees. Michael Hardt and Antonio Negri envision plurality itself as a potential carnivalesque arena of liberation in their book Multitude: War and Democracy in the Age of Empire, one resistant to neoliberal globalization and homogenization.^56 ^ The spirit of the carnival lives on in the creation, enjoyment, and artistic application of tropes, especially visual ones in art. Raman Selden describes the this spirit as "collective and popular; hierarchies are turned on their heads ... opposites are mingled ... the sacred is profaned. The 'jolly relativity' of all things is proclaimed."^57 ^ The carnival as trope can best be seen as replaced by the trope as carnival. Borrowing a phrase from Morson in his essay "Tolstoy's Absolute Language" wherein he describes the novel in Bakhtin's eyes, we might say that all visual tropes "are framed by an implicit 'for instance.' "^58 ^

---

Return ONLY the JSON object described in rule 6. Nothing else.