# BUNDLE 02 / 40 — `cluster_13935`  (band 3-5)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_13935.json`.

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

cluster_id: cluster_13935
band: 3-5
number of passages below: 4

[PASSAGE 1] source: Range (David Epstein [Epstein, David]) (z-library.sk, 1lib.sk, z-lib.sk).md
into extremely specialized scientific research without having learned scientific reasoning. (And then I was rewarded for it, with a master’s degree, which made for a very wicked learning environment.) As backward as it sounds, I only began to think broadly about how science should work years after I left it. Fortunately, as an undergrad, I did have a chemistry professor who embodied Flynn’s ideal. On every exam, amid typical chemistry questions, was something like this: “How many piano tuners are there in New York City?” Students had to estimate, just by reasoning, and try to get the right order of magnitude. The professor later explained that these were “Fermi problems,” because Enrico Fermi—who created the first nuclear reactor beneath the University of Chicago football field—constantly made back-of-the-envelope estimates to help him approach problems.* The ultimate lesson of the question was that detailed prior knowledge was less important than a way of thinking.

[PASSAGE 2] source: How to Price Your Platypus Your Guide to the Strategy and Tactics of Pricing for Profit a Handbook of Pricing Tools to… (David Abbott, David Abbott) (z-library.sk, 1lib.sk, z-lib.sk).md
is the sales team often comes back to the organisation and say “We could have sold more if our prices had been a little bit lower.” All of this means that most organisations price their products or services too low, and they struggle to know what they could actually charge. But there are really only two parts to pricing; one is to analyse the situation to establish what you could be charging, and the other is the best way to communicate that price to the potential customer. And that’s it. Cnapter 3. Fermi Propiems Enrico Fermi was an Italian physicist who lived from 1901 to 1954. He created the world’s first nuclear reactor, and built it under the viewing stand of one of Chicago University’s football fields - no health and safety in those days! One of the things he worked on was the Manhattan Project, helping the USA develop its first nuclear bomb. He witnessed the nuclear detonation tests in the Jornada del Muerto desert about 35 miles southeast of Socorro, New Mexico. He famously estimated the yield of the explosion by dropping pieces of paper from his hand during the blast; he knew how far away the explosion was, how high his hand was above the ground, and he could see how far the blast displaced the falling paper. He did some maths in his head and got very close to the actual yield. Ever since then there have been a class of problems described as ‘Fermi Problems’. Let’s illustrate this with an example. Find a piece of paper and write down how many piano tuners you think work in London. Ready? How would Fermi have approached this?

[PASSAGE 3] source: Range (David Epstein [Epstein, David]) (z-library.sk, 1lib.sk, z-lib.sk).md
professor later explained that these were “Fermi problems,” because Enrico Fermi—who created the first nuclear reactor beneath the University of Chicago football field—constantly made back-of-the-envelope estimates to help him approach problems.* The ultimate lesson of the question was that detailed prior knowledge was less important than a way of thinking. On the first exam, I went with gut instinct (“I have no clue, maybe ten thousand?”)—way too high. By the end of the class, I had a new tool in my conceptual Swiss Army knife, a way of using what little I did know to make a guess at what I didn’t. I knew the population of New York City; most single people in studio apartments probably don’t have pianos that get tuned, and most of my friends’ parents had one to three children, so how many households are in New York? What portion might have pianos? How often are pianos tuned? How long might it take to tune a piano? How many homes can one tuner reach in a day? How many days a year does a tuner work? None of the individual estimates has to be particularly accurate in order to get a reasonable overall answer. Remote Uzbek villagers would not perform well on Fermi problems, but neither did I before taking that class. It was easy to learn, though. Having grown up in the twentieth century, I was already wearing the spectacles, I just needed help capitalizing on them. I remember nothing about stoichiometry, but I use Fermi thinking regularly, breaking down a problem so I can leverage what little I know to start investigating what I don’t, a “similarities” problem of sorts.

[PASSAGE 4] source: Superforecasting The Art and Science of Prediction (Philip E. Tetlock, Dan Gardner) (z-library.sk, 1lib.sk, z-lib.sk).md
flawed," McNamara wrote in his autobiography. "We failed to analyze our assumptions critically, then or later." Ultimately, it's not the crunching power that counts. It's how you use it. FERMI-IZE Here's a question that definitely was not asked in the forecasting tournament: How many piano tuners are there in Chicago? Don't even think about letting Google find the answer for you. The Italian American physicist Enrico Fermi---a central figure in the invention of the atomic bomb---concocted this little brainteaser decades before the invention of the Internet. And Fermi's students did not have the Chicago yellow pages at hand. They had nothing. And yet Fermi expected them to come up with a reasonably accurate estimate. Outside Fermi's classroom, most people would frown, roll their eyes, scratch an ear, and sigh. "Well, maybe"---long pause---and they would offer a number. How did they arrive at that number? Ask them and they would shrug and say nothing more informative than "It seems about right." The number came out of a black box. They had no idea how it was generated. Fermi knew people could do much better and the key was to break down the question with more questions like "What would have to be true for this to happen?" Here, we can break the question down by asking, "What information would allow me to answer the question?"

---

Return ONLY the JSON object described in rule 6. Nothing else.