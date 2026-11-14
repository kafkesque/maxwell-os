# BUNDLE 23 / 40 — `cluster_39264`  (band 2)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_39264.json`.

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

cluster_id: cluster_39264
band: 2
number of passages below: 2

[PASSAGE 1] source: [Garfield, Simon] Just my type a book about font.md
and the desk sloping slightly … The forefinger should rest on the pencil about one-and-a-half inches from the point, and should point into the paper at an angle of 45 degrees.’ All sound advice for the child equipped with a ‘Black Prince pencil, or Platignum fountain pen with medium nib’. Gourdie, whose work had an international following, was awarded an MBE in the 1970s, when the biggest enemy of beautiful handwriting was not the computer, but the Biro. ‘The ball point pen is most emphatically discouraged,’ he wrote. With only minor adjustments, his principles hold firm today. At the very start, Gourdie directs the young hand away from drawing letters, and displays merely strokes, circles and jagged edges. Then there are exercises for the ‘clockwise’ letters m, n, h, k, b, p and r, followed by the anti-clockwise (all the others). First names were used as a good way of using all the letters together: George, Hugh, Ian, James, Kate. The letters were then joined up, the loops on the bottom of the t and the top of the r found their purpose in tea, toe, rope and ride, which led to the most important exercise of all, the sandwiching of n between pairs of identical letters: ana, bnb, cnc, dnd. The verse Gourdie used to bring everything together in a tender italic at the end was: [image] Tom Gourdie demonstrating handwriting principles One, two, three, four, five Once I caught a fish alive And once you had mastered that, it was time to get a John Bull Printing Outfit for your birthday.

[PASSAGE 2] source: [Garfield, Simon] Just my type a book about font.md
Gourdie used to bring everything together in a tender italic at the end was: [image] Tom Gourdie demonstrating handwriting principles One, two, three, four, five Once I caught a fish alive And once you had mastered that, it was time to get a John Bull Printing Outfit for your birthday. The John Bull set – a typographic outlet for kids for forty years from its launch in the 1930s – contained tweezers, rubber letters, a wooden or plastic stamping rack to mount them on, and ink pad and paper. This kit was the fifteenth-century Gutenberg Bible writ small and smudgy – movable type to be used and reused until the tiny letters got lost in the carpet. The sets ranged from the compact unnumbered original to No 155, the larger numbers also containing rubber picture stamps. (The numbers were seemingly chosen at random: there was no No 11, for instance, and the larger numbers didn’t necessarily promise a bigger box or better things.) The instructions for Outfit No 4 explained how to be your own Caxton, and it wasn’t complicated. ‘Separate the India-rubber type carefully. The letters are merely pressed into the holder. When the word or sentence is complete see that the face of the type is level. To print, carefully ink type on the pad … Should pad dry, damp the surface with a little water.’ Was there a child in the land who couldn’t grasp these principles? And was there one who didn’t use their own name for their very first words? [image] Careful now, keep it level – the John Bull Printing Outfit, 1950s wooden version

---

Return ONLY the JSON object described in rule 6. Nothing else.