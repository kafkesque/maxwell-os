# BUNDLE 40 / 40 — `cluster_9650`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_9650.json`.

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

cluster_id: cluster_9650
band: 2
number of passages below: 2

[PASSAGE 1] source: Everything Is Figureoutable Marie Forleo liber3.md
necessitated putting everything else aside. Soon after beginning B-School, I made the decision to revisit the novel. Although I still felt passionate about the theme, it just wasn't working in its original iteration. I felt so discouraged because I'd made a commitment to finishing it once I'd earned my degree. I went back to the keyboard, but after days staring at old words and blank pages, I happened upon Marie's Oprah talk. Amazingly, it unleashed a flood of ideas. I realized that the block I was experiencing was a result of being a different person today than when I first wrote the short story. Once I was open to the process without urgency or preconceived results, I found the answers. I introduced a new character and everything started to click---especially my keyboard! It is all a gift and it is all figureoutable! Insights for which I am incredibly grateful. right left NEW YORK their only source of income. Our state government made an announcement that they were canceling limousine licenses, simply throwing them in the bin. My grandparents, who are in their nineties, had five licenses and the lease on those licenses is their only source of income---a modest income, but it was all they needed. Which meant they were about to lose everything. At the time, there were devastating stories of cab and limousine license owners and operators committing suicide. It devastated my grandfather. He was such a proud provider who worked so very hard to have assets he could leave to his nine children.

[PASSAGE 2] source: Everything Is Figureoutable Marie Forleo liber3.md
Which meant they were about to lose everything. At the time, there were devastating stories of cab and limousine license owners and operators committing suicide. It devastated my grandfather. He was such a proud provider who worked so very hard to have assets he could leave to his nine children. He was now too frail to look after his investments, so when the government made this announcement, the ball was in my court. I knew nothing about the industry and even less about politics (not even who my state member was!). "It's all figureoutable," I told myself. I knew I could figure this out. I took it one step at a time. I went to a limousine meeting for the first time in my life and voiced my concerns. Then I organized a meeting of others with the same concerns. Then I started an industry association. Then I organized protests and a social media campaign to get the government to even talk to me (they'd locked me out of everything). I find that in figuring one thing out, there's such a flow effect. I now get super excited about the challenges I face because it's usually a stepping-stone to something greater. Eventually I appeared in the media, made submissions to parliamentary committees, and spoke to countless politicians. I did everything I could to influence change. The government eventually renounced their decision---and my grandparents still have an income. I figured it out and then some!

---

Return ONLY the JSON object described in rule 6. Nothing else.