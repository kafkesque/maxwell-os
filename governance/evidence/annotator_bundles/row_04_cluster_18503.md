# BUNDLE 04 / 40 — `cluster_18503`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_18503.json`.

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

cluster_id: cluster_18503
band: 2
number of passages below: 2

[PASSAGE 1] source: Marketing Management 16th Edition Paperback -- Kotler,philip & keller lane, kevin & N_ seth, Jagdish & -- 16th, 2022 -- Pearson India Education -- isbn13 9789356062665 -- da2a9abaab3f94f052564b00a563b198 -- Anna’s Archive.md
It requires careful planning, a deep long-term commitment, and creatively designed and executed marketing. A strong brand commands intense consumer loyalty---and at its heart is a great product or service. Building a strong brand is a never-ending process, as demonstrated by the marketers of Amul during the last 75 years. Amul, a brand that resonates trust among Indian consumers, was established in 1946 as a cooperative dairy to protect the rights of farmers and rural milk producers. The Amul model of dairy development helped India transition from a milk-deficient nation to the world's largest milk producer. The secret behind the success of Amul representing its tagline 'The Taste of India', lies in its strategic brand positioning as a domestic, homegrown brand for everyone right from its inception.^1 ^ Its diversified product portfolio has a wide range of milk based offerings for everyone's need, irrespective of their economic status. With its authentic taste, quality products and competitive pricing, Amul has evolved into an exemplary brand. Amul follows a 3-layered intensive distribution system with 6000 exclusive distributors that ensures the reach of its products---such as milk, curd, buttermilk, sweets, ice-creams---to even small towns with around 10,000 population. Its innovative product-specific and topical advertisements helped the brand to win over the trust of its customers across all product categories. The universally [] familiar 'Utterly Butterly Delicious' slogan and 'Blue-haired Amul Girl' connect all products under Amul's umbrella branding approach. Amul, ranked among the top five advertisers in India, spent 1% of its ₹52,000 crore turnover in 2019--20^2 ^ on advertisements on TV, print, outdoors, radio and digital. The brand has invested in strengthening its social media presence and its live recipe content on Amul's Facebook page attracts over 10 million views daily.

[PASSAGE 2] source: Marketing Management 16th Edition Paperback -- Kotler,philip & keller lane, kevin & N_ seth, Jagdish & -- 16th, 2022 -- Pearson India Education -- isbn13 9789356062665 -- da2a9abaab3f94f052564b00a563b198 -- Anna’s Archive.md
the top five advertisers in India, spent 1% of its ₹52,000 crore turnover in 2019--20^2 ^ on advertisements on TV, print, outdoors, radio and digital. The brand has invested in strengthening its social media presence and its live recipe content on Amul's Facebook page attracts over 10 million views daily. Content and communication in regional languages and Arabic through social media handles have built stronger bonds with customers across the country and in the Middle East. In 2020, Amul launched 60 new products and 120 stock keeping units (SKU and introduced another 33 new products in 2021 as it aims to double the turnover in the next five years.^3 ^ A comprehensive portfolio of quality products, intensive distribution, affordable pricing and brand visibility drives Amul's special connect with millions of consumers in India and abroad.^4 ^ Marketers of successful 21st-century brands must excel at the strategic brand management process. Strategic brand management combines the design and implementation of marketing activities and programs to build, measure, and manage brands to maximize their value. It has four main steps:^5 ^ identifying and establishing brand positioning, planning and implementing brand marketing, measuring and interpreting brand performance, and growing and sustaining brand value. How Does Branding Work? Perhaps the most distinctive skill of professional marketers is their ability to create, maintain, enhance, and protect brands, whether established brands such as Mercedes, Sony, and Nike or new ones like Warby Parker, Casper, and Tovala.

---

Return ONLY the JSON object described in rule 6. Nothing else.