# BUNDLE 03 / 40 — `cluster_17081`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_17081.json`.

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

cluster_id: cluster_17081
band: 2
number of passages below: 2

[PASSAGE 1] source: Legal Guide for the Visual Artist Tad Crawford; M. J. Bogatin liber3.epub
an intern or student is, in fact, an employee under the FLSA. In short, this test allows courts to examine the economic reality of the intern-employer relationship to determine which party is the primary beneficiary of the relationship. Courts have identified the following seven factors as part of the test: 1. The extent to which the intern and the employer clearly understand that there is no expectation of compensation. Any promise of compensation, express or implied, suggests that the intern is an employee---and vice versa. 2. The extent to which the internship provides training that would be similar to that which would be given in an educational environment, including the clinical and other hands-on training provided by educational institutions. 3. The extent to which the internship is tied to the intern's formal education program by integrated coursework or the receipt of academic credit. 4. The extent to which the internship accommodates the intern's academic commitments by corresponding to the academic calendar. 5. The extent to which the internship's duration is limited to the period in which the internship provides the intern with beneficial learning. 6. The extent to which the intern's work complements, rather than displaces, the work of paid employees while providing significant educational benefits to the intern. 7. The extent to which the intern and the employer understand that the internship is conducted without entitlement to a paid job at the conclusion of the internship. If the internship does not meet these criteria, then the intern is an employee and subject to minimum wage laws and payroll withholding requirements. As previously described, the failure to pay minimum wages and withhold properly can violate both state and federal laws and subject the employing firm to substantial liability in the event the employment is discovered by the authorities.

[PASSAGE 2] source: Legal Guide for the Visual Artist Tad Crawford_ M. J. Bogatin liber3.md
an intern or student is, in fact, an employee under the FLSA. In short, this test allows courts to examine the economic reality of the intern-employer relationship to determine which party is the primary beneficiary of the relationship. Courts have identified the following seven factors as part of the test: 1. The extent to which the intern and the employer clearly understand that there is no expectation of compensation. Any promise of compensation, express or implied, suggests that the intern is an employee—and vice versa. 2. The extent to which the internship provides training that would be similar to that which would be given in an educational environment, including the clinical and other hands-on training provided by educational institutions. 3. The extent to which the internship is tied to the intern’s formal education program by integrated coursework or the receipt of academic credit. 4. The extent to which the internship accommodates the intern’s academic commitments by corresponding to the academic calendar. 5. The extent to which the internship’s duration is limited to the period in which the internship provides the intern with beneficial learning. 6. The extent to which the intern’s work complements, rather than displaces, the work of paid employees while providing significant educational benefits to the intern. 7. The extent to which the intern and the employer understand that the internship is conducted without entitlement to a paid job at the conclusion of the internship. If the internship does not meet these criteria, then the intern is an employee and subject to minimum wage laws and payroll withholding requirements. As previously described, the failure to pay minimum wages and withhold properly can violate both state and federal laws and subject the employing firm to substantial liability in the event the employment is discovered by the authorities.

---

Return ONLY the JSON object described in rule 6. Nothing else.