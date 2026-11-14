# BUNDLE 14 / 40 — `cluster_30226`  (band 3-5)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_30226.json`.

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

cluster_id: cluster_30226
band: 3-5
number of passages below: 3

[PASSAGE 1] source: The Education of a Graphic Designer, 3rd Edition.md
change, some things stay the same. And of course the most visceral aspect of teaching is the sensation of connecting with the students, and those great moments when you can see the concept click and out comes a totally clear, totally original expression that knocks you out. [Teaching and Mentorship] The idea of mentorship seems to me an "unofficial" (or at least unspoken) aspect of teaching. Certainly at Yale, nowhere is mentorship mentioned as an obligation of the faculty. Mentoring is just a natural by-product of teaching. There you are, in the middle of a bunch of students hungry for information and for a model of how to be a designer. When I think of my [own] experience as a graduate student at Yale, my teachers were inevitably models of the professional life I aspired to, and mentors to varying degrees. The principle responsibility of a teacher is to engage students in a sequence of experiences in which are embedded key lessons. While the individual project or problem is a vehicle for a specific set of ideas or issues, in a larger sense it should prepare the student for all those problems they haven't encountered yet. But students learn more than lessons from a teacher. For better or worse, they also learn values and attitudes, the logic of criticism and methods of communicating with people. The teachers that I encountered at Yale (people like Paul Rand, Herbert Matter, Norman Ives, Brad Thompson, Alvin Eisenman, and Walker Evans) presented a wide range of these qualities to consider.

[PASSAGE 2] source: The Education of a Graphic Designer, 3rd Edition.md
better or worse, they also learn values and attitudes, the logic of criticism and methods of communicating with people. The teachers that I encountered at Yale (people like Paul Rand, Herbert Matter, Norman Ives, Brad Thompson, Alvin Eisenman, and Walker Evans) presented a wide range of these qualities to consider. It's hard to gauge one's influence as a teacher (or mentor) while you are in the middle of it. It is interesting to find out, often years later, through an unexpected encounter on the street or at an event, how influential a course, a project, or even just a casual comment proved to be in the life of a particular student. [Teaching and Hiring] One great advantage of teaching is that it keeps you in touch with the best and the brightest who are entering the profession, and frankly, gives you a first shot at enticing them into your own studio. It's like having a semester-long interview. Sometimes it works. Over the years, some of our best designers at WGBH, the public broadcaster in Boston where I worked for thirty-five years, have been drawn from the schools where I, and others in our group, have taught. Then a relationship that started out as student and teacher gradually evolves into a relationship as colleagues. [Teaching with Reading Glasses On] [Steven Brower] I open each class I teach with the following quote from music critic David Fricke: There are three essential commandments: Respect the elders Embrace the new Encourage the impractical and the improbable without bias

[PASSAGE 3] source: The Education of a Graphic Designer, 3rd Edition.md
and teacher gradually evolves into a relationship as colleagues. [Teaching with Reading Glasses On] [Steven Brower] I open each class I teach with the following quote from music critic David Fricke: There are three essential commandments: Respect the elders Embrace the new Encourage the impractical and the improbable without bias I've been teaching since 1992. Actually, since 1984, but I stopped after the first year, as I realized I had more to learn than to teach at that point. Somewhere along the way, when asking the students who the "elders" were, they began to reply that I was. I think this coincided with my wearing reading glasses on a string around my neck, which began coincidentally somewhere around the millennium. The challenge today is not simply to remain current, but to speak the same language. In the mid-nineties I made the conscious decision not to learn coding and web design, and to die with my print boots on. Fortunately this has worked out just fine for me, but today's graphic design students do not share that luxury. While the thrust of my instruction is all about concept, I now include smartphone apps, and of course web, into the mix. That's the easy part. The more difficult one is speaking the same tongue. This is not simply the case of them understanding my twentieth century culturally-laden jokes, but of sharing with them the artistic and literary milestones I believe are important. Recently an undergrad came to class wearing a tee shirt with "Rosebud" emblazoned on the front. I pointed knowingly and said to her, "Welles?" She stared back blankly. Quizzically I asked, "[Citizen Kane] ?" She replied, "No, the Rosebuds are my sorority group." No one in the class had ever heard of [Citizen Kane] or the word in that context.

---

Return ONLY the JSON object described in rule 6. Nothing else.