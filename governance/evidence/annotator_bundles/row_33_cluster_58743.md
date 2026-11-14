# BUNDLE 33 / 40 — `cluster_58743`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_58743.json`.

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

cluster_id: cluster_58743
band: 2
number of passages below: 2

[PASSAGE 1] source: Peter Thiel & Blake Masters - Zero to One Notes on Startups, or How to Build the Future - 2014.pdf
If you're a citizen, you're a part owner of the DMV and your representatives control it, so you should be able to walk in and get what you need. Of course, it doesn't work like that. We the people may 'own' the DMV's resources, but that ownership is merely fictional. The clerks and petty tyrants who operate the DMV, however, enjoy very real possession of their small-time powers. Even the governor and the legislature charged with nominal control over the DMV can't change anything. The bureaucracy lurches ever sideways of its own inertia no matter what actions elected officials take. Accountable to nobody, the DMV is misaligned with everybody. Bureaucrats can make your licensing experience pleasurable or nightmarish at their sole discretion. You can try to bring up political theory and remind them that you are the boss, but that's unlikely to get you better service. Big corporations do better than the DMV , but they're still prone to misalignment, especially between ownership and possession. The CEO of a huge company like General Motors, for example, will own some of the company's stock, but only a trivial portion of the total. Therefore he's incentivized to reward himself through the power of possession rather than the value of ownership. Posting good quarterly results will be enough for him to keep his high salary and corporate jet. Misalignment can creep in even if he receives stock compensation in the name of 'shareholder value.' If that stock comes as a reward for short-term performance, he will find it more lucrative and much easier to cut costs instead of investing in a plan that might create more value for all shareholders far in the future. Unlike corporate giants, early-stage startups are small enough that founders usually have both ownership and possession.

[PASSAGE 2] source: Peter Thiel & Blake Masters - Zero to One Notes on Startups, or How to Build the Future - 2014.pdf
why executives who manage companies and directors who govern them have separate roles to play; it's also why founders' and investors' claims on a company are formally defined. You need good people who get along, but you also need a structure to help keep everyone aligned for the long term. To anticipate likely sources of misalignment in any company, it's useful to distinguish between three concepts: · Ownership: who legally owns a company's equity? · Possession: who actually runs the company on a day-to-day basis? · Control: who formally governs the company's affairs? A typical startup allocates ownership among founders, employees, and investors. The managers and employees who operate the company enjoy possession. And a board of directors, usually comprising founders and investors, exercises control. In theory, this division works smoothly. Financial upside from part ownership attracts and rewards investors and workers. Effective possession motivates and empowers founders and employees-it means they can get stuff done. Oversight from the board places managers' plans in a broader perspective. In practice, distributing these functions among different people makes sense, but it also multiplies opportunities for misalignment. To see misalignment at its most extreme, just visit the DMV . Suppose you need a new driver's license. Theoretically, it should be easy to get one. The DMV is a government agency, and we live in a democratic republic. All power resides in 'the people,' who elect representatives to serve them in government. If you're a citizen, you're a part owner of the DMV and your representatives control it, so you should be able to walk in and get what you need. Of course, it doesn't work like that. We the people may 'own' the DMV's resources, but that ownership is merely fictional.

---

Return ONLY the JSON object described in rule 6. Nothing else.