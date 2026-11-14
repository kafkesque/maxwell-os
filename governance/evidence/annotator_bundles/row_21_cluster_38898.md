# BUNDLE 21 / 40 — `cluster_38898`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_38898.json`.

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

cluster_id: cluster_38898
band: 2
number of passages below: 2

[PASSAGE 1] source: [David_Machin]_Visual_Communication(z-lib.org).md
Mai (2005). 31 Maroukis (2008), Tsaliki (2008). 32 Skoulariki (2009). 33 See also, Rougheri et al. (1999). 34 For example, according to Mavrommatis et al. (2010), the dual narrative approach, can mobilise the threat and the humanitarian framing at the same news story by differentiating between trafficker /perpetrator and migrant/victim. On the one hand, the traffickers are presented as criminals, as members of organised crime who make a fortune at the expense of illegal immigrants. On the other hand, newspapers’ references to deaths of migrants who tried to cross the border and coastguard interrogation abuses portray undocumented migrants as victims of illegal networks and state repression and as sufferers who were forced to escape war, poverty and despair. 35 Since the closure of Eleftherotypia in 2011 no major newspaper represents this political or ideological stance. Given the electoral rise of the left and especially of the Coalition of the Radical Left (Syriza) whose official newspaper Avgi has a negligible circulation, this vacuum in the political spectre of Greek press stands out as a true paradox. 36 Even as this chapter is being composed (August 2012), Greece, among other European Union Member states – the so-called, by the offensive acronym, “PIIGS” (Portugal, Ireland, Italy, Greece and Spain), experiences the most severe economic downturn since the Great Depression of the 1930s, the Second World War and the civil war period that followed.

[PASSAGE 2] source: [David_Machin]_Visual_Communication(z-lib.org).md
is being composed (August 2012), Greece, among other European Union Member states – the so-called, by the offensive acronym, “PIIGS” (Portugal, Ireland, Italy, Greece and Spain), experiences the most severe economic downturn since the Great Depression of the 1930s, the Second World War and the civil war period that followed. The fiscal crisis and deterioration of the international economic situation in 2008 drove Greece in a vicious cycle of implementation of successive packages of austerity measures, European bailouts loans that require more austerity measures and structural reforms (the so-called memorandum policy), pushing Greece in deep recession. 37 The “hygienic bomb” metaphor was first used by New Democracy’s Minister of Public Order back in 2009, soon after the defeat of the party in the European elections. 38 39 According to national statistics regarding the registered immigration, the male to female ratio of incoming migrants is balanced overall, though with considerable variations depending on the nationality and the legal status of the migrant (Mediterranean Migration Observatory, Hellenic Migration Policy Institute and Baldwin-Edwards 2004: 5). 40 For the useful distinction between codes and resources in social semiotics, see Jewitt and Oyama (2001: 134–135). 41 Malkki (1995: 10) notes that a similar array of pictorial themes appears in a 1985 wall calendar entitled “Refugee Women” put out by the United Nations High Commissioner for Refugees (UNHCR) where “all of the “beautiful, glossy color photographs” depict one of three things: close-up portraits of individual women; women cradling babies or children; and women sewing, weaving, cooking, etc.” 42 See 43 The populist discourse of the rising far right, however, and especially and the neo-Nazi nationalist party Chrysi Avgi (Golden Dawn) which entered parliament with 6.92 % of the votes in June 2012 may signal the return of such discredited phenotypic notions of race. 44 Pagani detention centre in Lesvos, Agios Panteleimon inner city neighbourhood in Athens, the historical centre of Athens, the port and railway areas of Patras, Chania town mosque, Agathonisi, Farmakonisi, New Manolada strawberry fields are only some of the places which become emblematic in the geographical meta-narrative of news reporting of immigration throughout the study period. 45 The photograph depicts a ship captured in 2001 near the Ionian island of Zakynthos transporting approximately 1,000 Kurds in their attempt to go from Turkey to Italy. 46 It must be noted that the upper banner which refers to “terror” in the centre of Athens, though usually linked to the journalistic theme of “ghettoisation” of the inner city by immigrants, in this particularly news item is linked to the news item of the previous page, concerning a bomb blast that killed a 15 year Afghan boy and gravely injured his sister and their mother.

---

Return ONLY the JSON object described in rule 6. Nothing else.