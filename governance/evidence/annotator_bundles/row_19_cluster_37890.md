# BUNDLE 19 / 40 — `cluster_37890`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_37890.json`.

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

cluster_id: cluster_37890
band: 2
number of passages below: 2

[PASSAGE 1] source: Millman, Debbie, interviewer - Why design matters conversations with the world's most creative people - 2024.pdf
to be in my studio painting and making things that make no sense. But as | wake up every day, I'm thinking, 'I've got to say something about this.' g and politicians don't make changes unless weas consumers and citizensdemand them.' TATIANA SCHLOSSBERG journalist and author January 13, 2020 CARMEN Author Carmen Maria Machado's short story collection Her Body and Other Parties was nominated for the National Book Award for fiction. Mw A R | LA If you like fairytales and myths, this book is for you. If you like horror and science fiction, ditto-the same book has got you covered. If you like experiments or fiction, queer theory and luminous storytelling, you're also in luck. In our interview, we talked Sei her career as a writer, why &gt; . she's a ruthless pragmatist, and why she needs to believe in magic. MACHADO Carmen, growing up in Allentown, Pennsylvania, you've said that there was a lot of storytelling going on in your home, particularly from your Cuban granddad. What kind of stories were being told, and how did they influence you?

[PASSAGE 2] source: Why design matters _ conversations with the world_s most -- Debbie Millman_ Roxane Gay_ Timothy Ferriss -- New York, NY _, 2021 -- Harper Design, An -- 9780062872968 -- 7c31b8f3c1602885ea58e8e5cf7de128 -- Anna’s Archive.md
day, I’m thinking, “I’ve got to say DM: You compared Trump to Castro. something about this.” ER: That’s how Castro and the Communists in Cuba treated us when we wanted to leave the country. We were put in this pen for a week. We were held and anything could happen. The idea of toying with people’s lives and emotions angered me. g Out of pure anger, | took the ISIS terrorist, the same exact image, and | put Trump’s head on it and put a Statue of Liberty on his arm and it was the same knife that the terrorist was holding. | was making a direct correlation that the real terrorist was Donald Trump. The 124 orporalions and politicians don’t make changes unless we— as consumers and citizens— demand them.” TATIANA SCHLOSSBERG journalist and author January 13, 2020 June 11, 2018 CARMEN Author Carmen Maria Machado’s short story collection Her Body and Other Parties was nominated for the National Book Award for fiction. Mw A R | LA If you like fairytales and myths, this book is for you. If you like horror and science fiction, ditto—the same book has got you covered. If you like experiments or fiction, queer theory and luminous storytelling, you're also in luck. In our interview, we talked Sei her career as a writer, why she’s a ruthless pragmatist, and why she needs to believe in magic. > . MACHADO a lot Carmen, growing up in Allentown, Pennsylvania, you've said that there was granddad. of storytelling going on in your home, particularly from your Cuban What kind of stories were being told, and how did they influence you?

---

Return ONLY the JSON object described in rule 6. Nothing else.