# BUNDLE 34 / 40 — `cluster_7659`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_7659.json`.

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

cluster_id: cluster_7659
band: 2
number of passages below: 2

[PASSAGE 1] source: Deep Work Rules for Focused Success in a Distracted World (Cal Newport) (z-library.sk, 1lib.sk, z-lib.sk).md
was visiting my city---a task complicated by his fractured schedule during his visit. • Re: just curious. This message was part of a conversation in which a colleague and I were reacting to [] some thorny office politics issues (of the type that are frequent and clichéd in academic departments). These e-mails provide a nice case study of the type of shallow concerns that vie for your attention in a knowledge work setting. Some of the issues presented in these sample messages are benign, such as discussing an interesting article, some are vaguely stressful, such as the conversation on retirement savings strategies (a type of conversation which almost always concludes with you not doing the right things), some are frustrating, such as trying to arrange a meeting around busy schedules, and some are explicitly negative, such as angry responses to scammers or worried discussions about office politics. Many knowledge workers spend most of their working day interacting with these types of shallow concerns. Even when they're required to complete something more involved, the habit of frequently checking inboxes ensures that these issues remain at the forefront of their attention. Gallagher teaches us that this is a foolhardy way to go about your day, as it ensures that your mind will construct an understanding of your working life that's dominated by stress, irritation, frustration, and triviality. The world represented by your inbox, in other words, isn't a pleasant world to inhabit.

[PASSAGE 2] source: Deep Work Rules for Focused Success in a Distracted World (Cal Newport) (z-library.sk, 1lib.sk, z-lib.sk).md
teaches us that this is a foolhardy way to go about your day, as it ensures that your mind will construct an understanding of your working life that's dominated by stress, irritation, frustration, and triviality. The world represented by your inbox, in other words, isn't a pleasant world to inhabit. Even if your colleagues are all genial and your interactions are always upbeat and positive, by allowing your attention to drift over the seductive landscape of the shallow, you run the risk of falling into another neurological trap identified by Gallagher: "Five years of reporting on attention have [] confirmed some home truths," Gallagher reports. "\[Among them is the notion that\] 'the idle mind is the devil's workshop'... when you lose focus, your mind tends to fix on what could be wrong with your life instead of what's right." A workday driven by the shallow, from a neurological perspective, is likely to be a draining and upsetting day, even if most of the shallow things that capture your attention seem harmless or fun. The implication of these findings is clear. In work (and especially knowledge work), to increase the time you spend in a state of depth is to leverage the complex machinery of the human brain in a way that for several different neurological reasons maximizes the meaning and satisfaction you'll associate with your working life. "After running my tough experiment \[with cancer\]... I have a plan for living the rest of my life," Gallagher concludes in her book. "I'll choose my targets with care... then give them my rapt attention. In short, I'll live the focused life, because it's the best kind there is." We'd be wise to follow her lead. A Psychological Argument for Depth

---

Return ONLY the JSON object described in rule 6. Nothing else.