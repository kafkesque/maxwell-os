# BUNDLE 31 / 40 — `cluster_56353`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_56353.json`.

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

cluster_id: cluster_56353
band: 2
number of passages below: 2

[PASSAGE 1] source: Brian C. Muraresku - The Immortality Key The Secret History of the Religion With No Name - 2020.pdf
mystics have always come along with an embarrassing reminder for the selfappointed enforcers of the establishment's rules and regulations. When it comes to 'God ' -a word rarely used by the mystics-there is total unanimity on one crucial issue of paramount importance. God does not reside in a holy book. Whether it's the Bible or the Qur'an, the mystics have never found God by reading about God. There is no class, no lecture, no homily that will ever bring you closer to God. Because there is, in fact, absolutely nothing you could ever learn about God. For the mystics, the only way to know God is to experience God. And the only way to experience God is to unlearn everything the ego has been trying so vigorously to manufacture since our infancy. In order to stop wetting the bed and become productive members of society, that 'deep, inner-peace circuitry of the right hemisphere' has been sidelined along the way. To bring it back online, say the mystics, the simplest and most effective method is to die before you die. It's why the Sufis, the mystics of Islam, have been called 'the impatient ones.' Rather than wait until their actual death, the spiritual experts of the world's second largest religion rank one task more urgent than any other:

[PASSAGE 2] source: Brian C. Muraresku - The Immortality Key The Secret History of the Religion With No Name - 2020.pdf
the simplest and most effective method is to die before you die. It's why the Sufis, the mystics of Islam, have been called 'the impatient ones.' Rather than wait until their actual death, the spiritual experts of the world's second largest religion rank one task more urgent than any other: recovering an 'awareness of one's full identity' in this lifetime. 22 The twelfth-century Persian pharmacist Attar once said, 'So long as we do not die to ourselves, and so long as we are identified with someone or something, we shall never be free.' 23 His protégé, Rumi-the Sufi master and in recent years bestselling poet in America-was in total agreement: 'If you could get rid of yourself just once, the secret of secrets would open to you. The face of the unknown, hidden beyond the universe, would appear on the mirror of your perception.' 24 It's why a fundamental concept for the Kabbalists, the mystics of Judaism, is Ayin (Nothingness). 'When a man attains to the stage of selfannihilation he can thus be said to have reached the world of the divine Nothingness. Emptied of selfhood his soul has now become attached to the true reality.' 25 Rabbi Lawrence Kushner has written extensively about the process that he calls a 'rehearsal' for our moment of transition: 'Just as the death of each creature is in turn a rehearsal for the death of a species and a galaxy and a cosmos. The great rhythm of going out and returning. Now this kind of death is not an end but only the beginning of a transformation that will generate a rebirth. You cannot be reborn until you are willing to die.' 26

---

Return ONLY the JSON object described in rule 6. Nothing else.