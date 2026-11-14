# BUNDLE 24 / 40 — `cluster_42040`  (band 3-5)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_42040.json`.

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

cluster_id: cluster_42040
band: 3-5
number of passages below: 3

[PASSAGE 1] source: [Tony_Jappy]_Introduction_to_Peircean_Visual_Semio(z-lib.org).md
differently cut, dark suits and the ties which confi rm both their status as politicians and the formality of the summit. The facial expressions are significant: George W. Bush has a distinctly fazed, glassy-eyed expression while Vladimir Putin’s eyes are focused not on the speaker, but on the patterned carpet. The different positions on the proximity scale, side-by-side head-of-state orientation, and the marked differences in posture, etc., also enable us to form an interpretation of the images and to see how they complement the 9781441151636_Ch02_Final_txt_print.indd 43 10/17/2001 7:04:55 PM 44 INTRODUCTION TO PEIRCEAN VISUAL SEMIOTICS text they are intended to illustrate. Note, in this latter case, that Vladimir Putin’s open-legged posture could hardly be considered the same sort of aggressive crotch display as that identified by Pease (1993, p. 93), a theoretical predicament which illustrates the essentially vague informative status of NVC legisigns and the difficulty of treating all non-verbal communication signals as coded.12 This is a problem to which we return in Chapter Six, when we reconsider the informative potential of the major types of pictorial signs. For the time being we conclude that to call a sign a legisign is to say what it is, whereas in Chapter Six we shall be examining the ways in which the various classes of legisign provide information.

[PASSAGE 2] source: [Tony_Jappy]_Introduction_to_Peircean_Visual_Semio(z-lib.org).md
2.7). It appeared in the International Herald Tribune of 16 April 2008. Clearly, the legisigns displayed in the images were felt by the sub-editors to be appropriate to the 9781441151636_Ch02_Final_txt_print.indd 42 10/17/2001 7:04:51 PM HOW SHALL A SIGN BE CALLED? 43 FIGURE 2.7 The Black Sea summit (2008) ©Associated Press. tenor of the article they were chosen to illustrate, which makes examination of this information an interesting semiotic exercise.11 The slightly forced sylvan bonhomie of an earlier image (featured in the 7 April 2008 edition of the Independent) presents the two together in woodland, smiling, maintaining a self-conscious eye-contact, and striding harmoniously along in step for the benefit of the journalists, and contrasts sharply with the very spontaneous ennui displayed in the formality of the conference room on Figure 2.7. Here we fi nd the two symbolically separated by the little table as heads of different states, but no less symbolically united in their common diplomatic enterprise. Most literate observers of these images will know immediately who the two are, but the point is that even without a text or caption to guide them, they are nevertheless able to obtain information and interpret the content of these photographs thanks to their experience of the sort of non-verbal communication signals mentioned above. If we establish a short inventory of such signs we obtain the following (non-exhaustive) list. Appearance is prominent in the guise of the formal, but differently cut, dark suits and the ties which confi rm both their status as politicians and the formality of the summit. The facial expressions are significant: George W. Bush has a distinctly fazed, glassy-eyed expression while Vladimir Putin’s eyes are focused not on the speaker, but on the patterned carpet.

[PASSAGE 3] source: [Tony_Jappy]_Introduction_to_Peircean_Visual_Semio(z-lib.org).md
considered traditionally to be a symbol of watchfulness, as lions were thought, like Jerome’s in the image, to be able to sleep with their eyes open, an ability not attributed to dogs. As a symbol it represents something more general than itself, and is also in this case a legisign. 2.3.2 ‘Body language’ 10 Concrete, real-life examples of such NVC features, the sort extensively studied by social psychologists, social anthropologists and political commentators, are to be found in the following Associated Press photograph illustrating the formal context of the April 2008 Black Sea summit meeting between George W. Bush and Vladimir Putin (Figure 2.7). It appeared in the International Herald Tribune of 16 April 2008. Clearly, the legisigns displayed in the images were felt by the sub-editors to be appropriate to the 9781441151636_Ch02_Final_txt_print.indd 42 10/17/2001 7:04:51 PM HOW SHALL A SIGN BE CALLED? 43 FIGURE 2.7 The Black Sea summit (2008) ©Associated Press.

---

Return ONLY the JSON object described in rule 6. Nothing else.