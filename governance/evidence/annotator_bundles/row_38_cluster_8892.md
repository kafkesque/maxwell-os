# BUNDLE 38 / 40 — `cluster_8892`  (band 3-5)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_8892.json`.

Higher band: more passages to read, so these can wait.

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

cluster_id: cluster_8892
band: 3-5
number of passages below: 4

[PASSAGE 1] source: Doglapan By Ashneer Grover English Edition @magcourse.md
disheartened would be an understatement. Having worked as the youngest CFO of a start-up and having built a company to ten times its value, it was ironic that businesses weren’t taking advantage of my competencies. Shorn of options, I decided to turn to investment banking, the genesis of my career. A Fifteen-Minute Stint It was at this time that I spoke to Prashant Singhal, a distinguished corporate professional and a partner at Ernst & Young, who then put me in touch with his M&A team. Given the vibrant start-up culture, E&Y was expecting its start-up practice to scale and saw a lot of merit in my experience. Convinced that I had a ringside view of the space and also spoke the language of start-ups, E&Y made me an offer. While the salary on offer was Rs 1 crore, my only pain point was that they weren’t offering me a position as a ‘partner’. However, on their assurance that I would get to the partner position within six months, I decided to take the offer. Walking into the Aerocity office of E&Y, I was filled with a sinking feeling in the pit of my stomach. I found myself staring at people in dark suits, looking as grim as ever. While some were sitting behind glass walls, the others veritably junior to them in the hierarchy had workstations outside. A deathly silence permeated the office. Unnervingly, I could feel a choking sensation rising in my chest, almost as if I would have a heart attack. No sooner was I called into the cabin of my reporting manager than I blurted out, ‘Sir, galti ho gayi (I have made a mistake).’ I confessed to him that the environment was making me choke.

[PASSAGE 2] source: Doglapan By Ashneer Grover English Edition @magcourse.md
sensation rising in my chest, almost as if I would have a heart attack. No sooner was I called into the cabin of my reporting manager than I blurted out, ‘Sir, galti ho gayi (I have made a mistake).’ I confessed to him that the environment was making me choke. Knowing that I came from the start-up space, he understood my predicament and asked me not to take any impulsive decision. I, however, called Prashant Singhal and profusely apologized to him; while I was grateful that he had initiated me into the place, for the life of me I couldn’t acclimatize to it. ‘Mujhe andar se awaaz aa rahi hai ki mera corporate career khatam ho chuka hai (An inner voice tells me that my corporate stint is over),’ I confessed. That call made, I came out of the E&Y office, having spent all of fifteen minutes that seemed like a lifetime. My first communication on stepping out was to my dad, to tell him that I was certain that I would die if I had to work in such an environment. He had sensed my desperation, and his advice to me was a hugely relieving ‘follow your heart’. Thus ended my corporate stint, one that had set some sort of a record in terms of being the shortest stint in corporate history. ***

[PASSAGE 3] source: Doglapan The Hard Truth about Life and Start-Ups.md
understatement. Having worked as the youngest CFO of a start-up and having built a company to ten times its value, it was ironic that businesses weren't taking advantage of my competencies. Shorn of options, I decided to turn to investment banking, the genesis of my career. heading_s5G A Fifteen-Minute Stint class_s5B It was at this time that I spoke to Prashant Singhal, a distinguished corporate professional and a partner at Ernst & Young, who then put me in touch with his M&A team. Given the vibrant start-up culture, E&Y was expecting its start-up practice [] to scale and saw a lot of merit in my experience. Convinced that I had a ringside view of the space and also spoke the language of start-ups, E&Y made me an offer. While the salary on offer was Rs 1 crore, my only pain point was that they weren't offering me a position as a 'partner'. However, on their assurance that I would get to the partner position within six months, I decided to take the offer. class_s5D Walking into the Aerocity office of E&Y, I was filled with a sinking feeling in the pit of my stomach. I found myself staring at people in dark suits, looking as grim as ever. While some were sitting behind glass walls, the others veritably junior to them in the hierarchy had workstations outside. A deathly silence permeated the office. Unnervingly, I could feel a choking sensation rising in my chest, almost as if I would have a heart attack.

[PASSAGE 4] source: Doglapan The Hard Truth about Life and Start-Ups.md
looking as grim as ever. While some were sitting behind glass walls, the others veritably junior to them in the hierarchy had workstations outside. A deathly silence permeated the office. Unnervingly, I could feel a choking sensation rising in my chest, almost as if I would have a heart attack. class_s5D No sooner was I called into the cabin of my reporting manager than I blurted out, '[Sir, galti ho gayi] (I have made a mistake).' I confessed to him that the environment was making me choke. Knowing that I came from the start-up space, he understood my predicament and asked me not to take any impulsive decision. I, however, called Prashant Singhal and profusely apologized to him; while I was grateful that he had initiated me into the place, for the life of me I couldn't acclimatize to it. '[Mujhe andar se awaaz aa rahi hai ki mera corporate career khatam ho chuka hai] (An inner voice tells me that my corporate stint is over),' I confessed. That call made, I came out of the E&Y office, having spent all of fifteen minutes that seemed like a lifetime. My first communication on stepping out was to my dad, to tell him that I was certain that I would die if I had to work in such an environment. He had sensed my desperation, and his advice to me was a hugely relieving 'follow your heart'. Thus ended my corporate stint, one that had [] set some sort of a record in terms of being the shortest stint in corporate history. class_sA8 \ \ \* heading_s5G Karol Bagh, November 2017

---

Return ONLY the JSON object described in rule 6. Nothing else.