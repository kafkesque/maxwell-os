# BUNDLE 22 / 40 — `cluster_39196`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_39196.json`.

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

cluster_id: cluster_39196
band: 2
number of passages below: 2

[PASSAGE 1] source: [Ga_kowski,_Artur__Kopytowska,_Monika_Weronika]_C(z-lib.org).md
proposals to develop a 156 Giovanni Gobber categorial grammar (Rigotti 1979). In this contribution, an attempt is made to highlight the relationship between Ajdukiewicz’s model and the Husserlian tradition, so that an approach to syntax is brought to light that can be hardly reconciled with mainstream formal descriptions of language. 2 Syntax as a Calculus: First Attempts in Categorial Grammar Let us first consider the label “categorial grammar” as it is has been used in linguistics. The word “category” denotes a class of expressions that can have similar syntactic behavior, e.g. in the “category” of nouns several expressions can be found, like Margaret, the former British Prime Minister, the iron lady, etc. Elements of this category can combine with elements like drank or drank whisky to form a coherent whole. In categorial grammar the combination of expressions into larger well-formed expressions is taken into account and described by means of a formal calculus. Categorial grammar contains a calculus that can function in two ways: it can be used as an analytical procedure combining parts into a whole (e.g. John, learned, English are three parts that can combine to give a whole expression John learned English), or as a model equivalent to a phrase structure grammar that develops a whole into its parts: in this way, a structural description of an expression like John learned English is given the status of a sentence. Categorial grammars are useful tools for language processing and they allow the assumption that there is no fundamental theoretical difference between artificial languages and natural languages. In Ajdukiewicz’s method, expressions are assigned to classes and each class is given an index according to their syntactic function.

[PASSAGE 2] source: [Ga_kowski,_Artur__Kopytowska,_Monika_Weronika]_C(z-lib.org).md
Categorial Grammar 157 q –– p When it combines with an expression Y of the class p we have a syntactically well-formed formula XY. Its well-formedness results from a calculus similar to the simplification of a fraction by multiplication (e.g. 2/3 x 3 = 2), i.e. q p q p This elegant and original way of representing what was called die syntaktische Konnexität had later become known to Yehoshua Bar-Hillel, a brilliant Carnap’s scholar, who took up this idea in a paper published in 1953. In fact, Bar-Hillel proposed a systematic application of the calculus as a decision procedure concerning the well-formedness of natural language expressions. English expressions had been taken into account in this application and the whole machinery of the “quasi-arithmetical notation” was then used to represent how syntax is made manifest in a well-formed expression. Let us consider how a roughly sketched categorial grammar works as an analytical tool. In English, the position of an element marks the syntactic function of that element, e.g. in declarative sentences a subject usually precedes the verb and an object follows the verb. In a sentence like John loves Mary the subject is John and Mary is the object of the verb. If the two nouns are given the index n then the verb has the index s n n (n) [n] The calculus can proceed as follows: the (n) index on the left of the denominator combines with the n index of the subject and the [n] index on the right of the denominator combines with the n of the object. The fractionary index is then simplified and this operation gives a value that is denoted by the symbol s representing the class of sentences to which the whole expression John loves Mary belongs.

---

Return ONLY the JSON object described in rule 6. Nothing else.