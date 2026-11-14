# BUNDLE 16 / 40 — `cluster_34385`  (band 3-5)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_34385.json`.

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

cluster_id: cluster_34385
band: 3-5
number of passages below: 3

[PASSAGE 1] source: Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf
claim the search for data is easier if you know something about what you are looking for. To them, it is about pragmatically reducing the ratio of data volume to insight yielded. The Value of Contextual User Studies in Understanding Problem Causes Jon Meads, President/Principal Consultant, Usability Architects, Inc. INTRODUCTION This is a case study that exemplifies the integration of user studies with agile development. In an agile development environment, the usability engineer may be the user's representative, part of the design team, and, often enough, both. In order to inform the design and represent the user, the usability engineer needs to understand not only the user requirements, but also the business requirements and process. Also, it is very possible that neither the business requirements nor the current process is as well known as it should be. This case study depicts such a situation. THE PROBLEM I was working with an insurance claims processing company as a consultant. Their problem was that there was a high turnover of adjudicators. The adjudicators had the responsibility of reviewing all claims that the automatic processing had rejected and making a final determination on rejection or payment. The adjudicators were skilled workers and required about 6 weeks of training followed by several months of experience to get to the level of performance that the company required of them. However, the work was both tedious and demanding, and the turnover of adjudicators was relatively high, as was the case for most of their clerical staff. The company asked me if I could redesign the user interface to make the process easier to learn so that new adjudicators could be brought on in less time. UNDERSTANDING THE PROBLEM

[PASSAGE 2] source: The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3.epub
claim the search for data is easier if you know something about what you are looking for. To them, it is about pragmatically reducing the ratio of data volume to insight yielded. The Value of Contextual User Studies in Understanding Problem Causes Jon Meads, President/Principal Consultant, Usability Architects, Inc. Introduction This is a case study that exemplifies the integration of user studies with agile development. In an agile development environment, the usability engineer may be the user's representative, part of the design team, and, often enough, both. In order to inform the design and represent the user, the usability engineer needs to understand not only the user requirements, but also the business requirements and process. Also, it is very possible that neither the business requirements nor the current process is as well known as it should be. This case study depicts such a situation. The Problem I was working with an insurance claims processing company as a consultant. Their problem was that there was a high turnover of adjudicators. The adjudicators had the responsibility of reviewing all claims that the automatic processing had rejected and making a final determination on rejection or payment. The adjudicators were skilled workers and required about 6 weeks of training followed by several months of experience to get to the level of performance that the company required of them. However, the work was both tedious and demanding, and the turnover of adjudicators was relatively high, as was the case for most of their clerical staff. The company asked me if I could redesign the user interface to make the process easier to learn so that new adjudicators could be brought on in less time. Understanding the Problem

[PASSAGE 3] source: The UX book process and guidelines for ensuring a quality user experience Hartson, Rex_Pyla, Pardha S liber3.md
claim the search for data is easier if you know something about what you are looking for. To them, it is about pragmatically reducing the ratio of data volume to insight yielded. The Value of Contextual User Studies in Understanding Problem Causes Jon Meads, President/Principal Consultant, Usability Architects, Inc. Introduction This is a case study that exemplifies the integration of user studies with agile development. In an agile development environment, the usability engineer may be the user’s representative, part of the design team, and, often enough, both. In order to inform the design and represent the user, the usability engineer needs to understand not only the user requirements, but also the business requirements and process. Also, it is very possible that neither the business requirements nor the current process is as well known as it should be. This case study depicts such a situation. The Problem I was working with an insurance claims processing company as a consultant. Their problem was that there was a high turnover of adjudicators. The adjudicators had the responsibility of reviewing all claims that the automatic processing had rejected and making a final determination on rejection or payment. The adjudicators were skilled workers and required about 6 weeks of training followed by several months of experience to get to the level of performance that the company required of them. However, the work was both tedious and demanding, and the turnover of adjudicators was relatively high, as was the case for most of their clerical staff. The company asked me if I could redesign the user interface to make the process easier to learn so that new adjudicators could be brought on in less time. Understanding the Problem

---

Return ONLY the JSON object described in rule 6. Nothing else.