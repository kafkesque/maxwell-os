# BUNDLE 06 / 40 — `cluster_20457`  (band 3-5)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_20457.json`.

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

cluster_id: cluster_20457
band: 3-5
number of passages below: 4

[PASSAGE 1] source: Moments politiques (Ranciere, Jacques) (Z-Library).md
the universe of possibilities. It is not only a time in which unbound particles freely circulate. Communist moments have shown greater organizational capacity than bureaucratic routines. But it is true that this organization has always been one of disorder in relation to the normal distribution of places, roles, and identities. If communism is conceivable to us, it is as the tradition created by these moments, familiar or obscure, in which simple workers---ordinary men and women---showed their capacity to fight for their rights and for the rights of all, to bring protest to factories, administrations, schools, and armies, by collectivizing the power of the equality of anyone with anyone. If anything is worth reconstructing under this banner, it is a form of particularizing temporality that accounts for the connection between these moments. This reconstruction implies the reassertion of the hypothesis of trust, a hypothesis weakened or destroyed by the culture of distrust in communist states, parties, and discourses.

[PASSAGE 2] source: Moments politiques (Ranciere, Jacques) (Z-Library).md
ripen as quickly or simply as wished by columnists, those carnivores who need fresh meat to consume and dead ideas to bury every day. For example, communism. In our magazines, the word "communism" now hardly evokes more than stories of violent repression, images of dilapidated factories, or embalmed living dignitaries. But communism was not simply the dream of a new collective world answered by its worst nightmare. It was also a certain idea or feeling of things moving, which saw the material becoming ever more immaterial, and thus ever less appropriable by individuals---and ever more assimilable into the air that everyone breathes. What appears to be the least political statement of the [Communist Manifesto] may prove its most enduring: "All that is solid dissolves into air." The dream in effect continues down its path. The revolution by the producers never really fulfilled its promise. But the logic of capital that produces its own gravediggers was supposed to find a better means of hastening its own demise: the revolution of reproductive machines. Thanks to this revolution, we are told, all materiality today is being transformed into ideality that can be communicated instantly to anyone, anywhere in the world. Thanks to this, ideas, images, and music now flow freely from screen to screen (in the most annoying way to those who still want to assert property rights over them).

[PASSAGE 3] source: Moments politiques (Ranciere, Jacques) (Z-Library).md
deported and enslaved, the victims of French colonization, or the indigenous people massacred by American democracy. This way of comparing and creating a hierarchy of evils always ends by tipping in the other direction toward the erasure of all difference, which is the endpoint of a kind of Marxist nihilism. It is not worth spending much time on this argument. Nor is it worth reviving discussion about good organization and means of taking power. The history of communist parties and states can teach us how to build organizations strong enough to take and to hold state power. It is far less equipped to tell us what communism as the power of anyone might look like. I thus agree with Alain Badiou in thinking that the history of communism, as a history of emancipation, is primarily a history of communist moments, generally ones in which state institutions disappear and the influence of party institutions weakens. The word "moment" shouldn't be scorned. A moment is not simply a vanishing point in the flow of time. It is also a momentum, a shift in balance, and the establishment of a new flow. A "communist moment" is a new configuration of what common means. It is a reconfiguration of the universe of possibilities. It is not only a time in which unbound particles freely circulate. Communist moments have shown greater organizational capacity than bureaucratic routines. But it is true that this organization has always been one of disorder in relation to the normal distribution of places, roles, and identities.

[PASSAGE 4] source: Moments politiques (Ranciere, Jacques) (Z-Library).md
anyone. If anything is worth reconstructing under this banner, it is a form of particularizing temporality that accounts for the connection between these moments. This reconstruction implies the reassertion of the hypothesis of trust, a hypothesis weakened or destroyed by the culture of distrust in communist states, parties, and discourses. The bond between the assertion of a specific subjectivity and the reconstruction of an autonomous temporality is crucial to any reflection about communism today. However, it seems to me that the discussion of this point has been blocked by certain self-evident problems relating to the logic of the capitalist process. These currently take two main forms. First, there is the thesis that communism is a consequence of the intrinsic transformations of capitalism. Contemporary forms of immaterial production have been presented as a demonstration of the connection between two essential theses of the Communist Manifesto that "All that is solid dissolves into air," and that capitalists will dig their own graves. We are told that capitalism now produces---in place of appropriable goods---a network of intellectual communication in which production, consumption, and exchange become one and the same. Apparently, the content of capitalist production will break out of its form entirely by increasingly identifying with the communist power of collective immaterial work. By the same token, the latent opposition between the communist with the golden soul and the worker with the iron soul will, by the historical process, be resolved in favor of the former. But this victory of the communist over the worker increasingly appears to be a victory of the communism of capital over the communism of communists. In his book [Goodbye Mr.

---

Return ONLY the JSON object described in rule 6. Nothing else.