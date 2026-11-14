# BUNDLE 07 / 40 — `cluster_23987`  (band 3-5)

**How to use this file: copy everything below the line and paste it into the model. Change nothing.**
Do not paste this header. The model will answer with JSON; save that JSON as
`out/cluster_23987.json`.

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

cluster_id: cluster_23987
band: 3-5
number of passages below: 3

[PASSAGE 1] source: Probability theory the logic of science (E. T. Jaynes, G. Larry Bretthorst) (z-lib.org).md
onto another set F, the elements of which could be almost anything. In applied mathematics, the notion of a function was generalized in a very different way, so that the useful analytical operations that we perform on functions remain valid. Perhaps the most Appendix B Mathematical formalities and style 667 important hint was provided by the operation of the Fourier transform. This is still a mapping, but at the higher level of mapping one function f (x) onto another F(k). This mapping was defined by the integrals   1 F(k) = dxeikx f (x), f (x) = dxe−ikx F(k). (B.8) 2π If we indicate this Fourier transform pair symbolically as   f (x) ↔ F(k) (B.9) we find the interesting properties that under translation, convolution, and differentiation,   f (x − a) ↔ eika F(k) (B.10)   dy f (x − y)g(y) ↔ F(k)G(k) (B.11)     f  (x) ↔ ik F(k) , − ix f (x) ↔ F  (k) . (B.12)

[PASSAGE 2] source: Probability theory the logic of science (E. T. Jaynes, G. Larry Bretthorst) (z-lib.org).md
the interesting properties that under translation, convolution, and differentiation,   f (x − a) ↔ eika F(k) (B.10)   dy f (x − y)g(y) ↔ F(k)G(k) (B.11)     f  (x) ↔ ik F(k) , − ix f (x) ↔ F  (k) . (B.12) In other words, analytical operations on one function correspond to algebraic operations on the other. In practice, these are very useful properties. Thus, to solve a linear differential equation, or difference equation, or integral equation of convolution form [ dy K (x − y) f (y) = λ g(x)] , or, indeed, a linear equation which contains all three of these operations, one may take its Fourier transform, which converts it into an algebraic equation for F(k). If this can be solved directly for F(k), then taking the inverse Fourier transform yields the solution f (y) of the original equation. Thus the Fourier transform mapping reduces the solution of linear analytical equations to that of ordinary algebraic equations. In the early 20th century, the theoretical physicist Arnold Sommerfeld in Munich became a great artist in the technique of evaluating these solutions by fancy contour integrals, and some of the greatest of the next generation learned this from him. Today, physicists and engineers could hardly survive without it. This procedure seemed to apply only to a limited class of functions. In the Dirichlet form of Fourier theory, one shows that, if f (x) is absolutely integrable, then the integral (B.8) surely converges to a well-behaved continuous function F(k) on the real axis, and all is well. If f (x) also vanishes for negative x, then F(k) is analytic and bounded in one-half of the complex plane, and all is even better.

[PASSAGE 3] source: Probability theory the logic of science (E. T. Jaynes, G. Larry Bretthorst) (z-lib.org).md
decide, in a finite number of operations, whether a given element did or did not belong to a given set). Today, with our computer mentalities, this seems such an obvious platitude that it is hard to imagine anyone ignoring it, much less denying it; yet that is just what happened. We think that, had mathematicians paid more attention to this warning of Kronecker, mathematics might be in a more healthy state today. B.5 What is a legitimate mathematical function? Much of the difference between current pure and applied mathematics lies in their different conceptions of the notion of a ‘function’. Historically, one started with the well-behaved analytic entire functions like f (x) = x 2 or f (x) = sin x. Then these ‘good functions’ were generalized, but in two different ways. In pure mathematics, the idea was generalized in such a way that set theory notions remained valid; first to piecewise continuous functions, then to quite arbitrary rules by which, given a number x, one can define another number f . Then, perceiving that a function or its argument need not be limited to real or complex numbers, this was generalized further to an arbitrary mapping of one set X onto another set F, the elements of which could be almost anything. In applied mathematics, the notion of a function was generalized in a very different way, so that the useful analytical operations that we perform on functions remain valid. Perhaps the most Appendix B Mathematical formalities and style 667

---

Return ONLY the JSON object described in rule 6. Nothing else.