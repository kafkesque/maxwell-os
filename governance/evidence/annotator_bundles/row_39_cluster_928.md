# BUNDLE 39 / 40 — `cluster_928`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_928.json`.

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

cluster_id: cluster_928
band: 2
number of passages below: 2

[PASSAGE 1] source: A Story is a Deal_ How to Use the Science of Storytelling to -- Will Storr -- 2025 -- Hachette UK -- 9780349437224 -- 2867e98f5d89cb9964c00eae9ec36302 -- Anna’s Archive.md
their work life', he writes. [] 'This adds depth to the relationship, further enhancing trust and decreasing stress.' And what was the bottom line, for Bank of America, spelled out in raw dollars? By instituting this simple scheduling change, the management forecast a productivity increase worth \$15 million per year. Give employees the gift of connection and they'll repay you with the gift of success. [] 2.11 ============================ And yet there's something missing from our portrayal of humans. We've discovered the strange truth of our condition: the way we feel like individuals with individual minds but are, in fact, programmed for the superorganism. We're driven to bond with friends, lovers, family members, groups and leaders in a shared [] reality, and to absorb parts of them into ourselves and experience the world through their minds. We are characters in a story-world who have a powerful, continual, existential need for connection. But that's not all that we are. 'Connection' sounds lovely. It speaks of gentleness and caring and all that's beautiful in the human condition. But taken in isolation, it's a description of totalitarianism. Our sole purpose in life is not just to mindlessly fit in. That's what religious zealots, dictators and cult leaders believe.

[PASSAGE 2] source: A Story is a Deal_ How to Use the Science of Storytelling to -- Will Storr -- 2025 -- Hachette UK -- 9780349437224 -- 2867e98f5d89cb9964c00eae9ec36302 -- Anna’s Archive.md
that we are. 'Connection' sounds lovely. It speaks of gentleness and caring and all that's beautiful in the human condition. But taken in isolation, it's a description of totalitarianism. Our sole purpose in life is not just to mindlessly fit in. That's what religious zealots, dictators and cult leaders believe. And not only them. This delusion can descend even in the most capitalistic of companies. [] A 1998 ethnographic study of the 'big six' accounting firms -- Arthur Andersen, Coopers & Lybrand, Deloitte & Touche, Ernst & Young, KPMG and Price Waterhouse -- found management practices 'aimed at the fabrication of a "corporate clone"'. These firms' determination that individual employees would vanish completely into the corporate superorganism extended to the policing of the minutiae of their appearance. One recalled being admonished because 'I didn't have my tie stuck back enough behind my collar, and they could see a little line of it under my collar, and [] that it wasn't professional appearance, and that if I was going to make partner, I had to project a more professional appearance.' Another was approached by a boss at a social event who looked him up and down and asked, 'What's with the beard?' He replied that there was nothing new about it: he'd had it for over four years. Soon afterwards he discovered that his photo -- with beard -- had been surreptitiously removed [] from his 'partnership promotion dossier' and swapped with an older, beardless photo. Even behaviour outside the office was corrected if it was deemed insufficiently [people-like-us] .

---

Return ONLY the JSON object described in rule 6. Nothing else.