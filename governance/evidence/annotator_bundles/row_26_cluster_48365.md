# BUNDLE 26 / 40 — `cluster_48365`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_48365.json`.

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

cluster_id: cluster_48365
band: 2
number of passages below: 2

[PASSAGE 1] source: Amber Wolfe - In the Shadow of the Shaman.pdf
about anything! Articles by prominent forecasters and writers in the fields of garden· ing, astrology, politics, economics and cydes. This special almanac, different from any other, has been published annually since 1906. It's fun, informative and has been a great help to millions in their daily planning. State year $3.95 Uewellyn "s SUN SIGN BOOK: Your personal horoscope for the entire year! All12 signs are included in one handy book. Also included are political and economic forecasts. special feature articles, and lucky dates for each sign. Monthly horoscopes by a prominent radio and 1V astrologer for your personal Sun Sign. Articles on a variety of subjects written by well-known astrologers from around the country. Much more than just a horoscope guide! Entertaining and fun the year round. State year $3.95 Uewellyn's DAILY PLANETARY GUIDE and ASTROLOGER'S DATEBOOK: Includes all of the major daily aspects plus their exact times in Eastern and Pacific time zones, lunar phases, signs and voids plus their times, planetary motion, a mon­ thly ephemeris, sunrise and sunset tables, special articles on the planets, signs, aspects, a business guide, planetary hours, rulerships,and much more. Large 5Y4 X 8 format for more writing space, spiral bound to lay flat, address and phone listings, time zone conversion chart and blank horoscope chart. State year $6.95

[PASSAGE 2] source: Amber Wolfe - In the Shadow of the Shaman.pdf
thly ephemeris, sunrise and sunset tables, special articles on the planets, signs, aspects, a business guide, planetary hours, rulerships,and much more. Large 5Y4 X 8 format for more writing space, spiral bound to lay flat, address and phone listings, time zone conversion chart and blank horoscope chart. State year $6.95 Uewellyn's ASTROLOGICAL CALENDAR: Large wall calendar of 52 pages. Beautiful full color cover and color inside. Includes special feature articles by famous astrologers, introductory Information on astrology, Lunar Gardening Guide, celes· tial phenomena for the year. a blank horoscope chart for your own chart data, and monthly date pages which include aspects, lunar information, planetary motion, ephemeris, personal forecasts, lucky dates, planting and fishing dates, and more. 10 x 13 size. Set in Central time, with conversion table for other time zones world· wide. State year $6.95 THE GODDESS BOOK OF DAYS by Diane Stein Diane Stein has created this wonderful guide to the Goddesses and festivals for every day of the year! This beautifully illustrated perpetual datebook will give you a listing for every day of the special Goddesses associated with that date along with plenty of room for writing in your appointments. It is a hardbound book for longevity, and has over 100 illustrations of Goddesses from around the world and from every culture. This is sure to have a special place on your desk. None other like it! 0.87542·758·8, 300 pgs., hardbound, 514x 8,11lus. $12.95 BIRTH OF A MODERN SHAMAN by Cynthia Bend &amp; Tayja Wiger Perhaps you have wondered If you could be a psychic, a magician or a shaman. Perhaps you think that you don't have what it takes. You should read the st01y of Tayja.

---

Return ONLY the JSON object described in rule 6. Nothing else.