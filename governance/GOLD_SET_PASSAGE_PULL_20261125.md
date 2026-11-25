# GOLD SET - the 8 decisions still owed, with the evidence, 2026-11-25

Generated from `governance/evidence/s2_annotations/ANSWER_KEY_20261124.json` + the bundle files, using
`scripts/build_gold_set_review.py`'s seat loader (same matcher, no second home). **Answer in one word per row**:
`SETTLED` (accept the recommendation) or your own class. That closes the answer key.

---

## A. Three rows you marked INACCESSIBLE - here is the passage, so you can judge

### row 42 - bundle 23987 - passage 2 - *Transform to algebra*

**Source:** Probability theory the logic of science (E. T. Jaynes, G. Larry Bretthorst) (z-lib.org).md  
**Claim as extracted:** The Fourier transform turns analytical operations on a function into algebraic operations on its transform, reducing linear analytical equations to algebraic ones.  
**Quote (verbatim, machine-checked):** "Thus the Fourier transform mapping reduces the solution of linear analytical equations to that of ordinary algebraic equations."

**The passage it came from:**

```
the interesting properties that under translation, convolution, and differentiation,   f (x − a) ↔ eika F(k) (B.10)   dy f (x − y)g(y) ↔ F(k)G(k) (B.11)     f  (x) ↔ ik F(k) , − ix f (x) ↔ F  (k) . (B.12) In other words, analytical operations on one function correspond to algebraic operations on the other. In practice, these are very useful properties. Thus, to solve a linear differential equation, or difference equation, or integral equation of convolution form [ dy K (x − y) f (y) = λ g(x)] , or, indeed, a linear equation which contains all three of these operations, one may take its Fourier transform, which converts it into an algebraic equation for F(k). If this can be solved directly for F(k), then taking the inverse Fourier transform yields the solution f (y) of the original equation. Thus the Fourier transform mapping reduces the solution of linear analytical equations to that of ordinary algebraic equations. In the early 20th century, the theoretical physicist Arnold Sommerfeld in Munich became a great artist in the technique of evaluating these solutions by fancy
```

**Recommendation: `SECOND_CLASS`** - the quote states a MATHEMATICAL fact. Reading it as 'change the representation so that hard operations become easy' would be abstraction inflation, which the bundle's own rule 3 forbids. As a technique it is real and useful; as a transferable principle it is not supported by this evidence.

### row 43 - bundle 23987 - passage 1 - *Generalize preserving useful operations*

**Source:** Probability theory the logic of science (E. T. Jaynes, G. Larry Bretthorst) (z-lib.org).md  
**Claim as extracted:** Applied mathematics generalizes the notion of a function in a way that keeps the useful analytical operations valid.  
**Quote (verbatim, machine-checked):** "In applied mathematics, the notion of a function was generalized in a very different way, so that the useful analytical operations that we perform on functions remain valid."

**The passage it came from:**

```
onto another set F, the elements of which could be almost anything. In applied mathematics, the notion of a function was generalized in a very different way, so that the useful analytical operations that we perform on functions remain valid. Perhaps the most Appendix B Mathematical formalities and style 667 important hint was provided by the operation of the Fourier transform. This is still a mapping, but at the higher level of mapping one function f (x) onto another F(k). This mapping was defined by the integrals   1 F(k) = dxeikx f (x), f (x) = dxe−ikx F(k). (B.8) 2π If we indicate this Fourier transform pair symbolically as   f (x) ↔ F(k) (B.9) we find the interesting properties that under translation, convolution, and differentiation,   f (x − a) ↔ eika F(k) (B.10)   dy f (x − y)g(y) ↔ F(k)G(k) (B.11)     f  (x) ↔ ik F(k) , − ix f (x) ↔ F  (k) . (B.12)
```

**Recommendation: `FIRST_CLASS`** - 'generalise a concept so that the operations you rely on stay valid' is genuinely transferable (interface design, schema evolution, abstract algebra). The quote supports the generalisation without widening it.

### row 60 - bundle 25776 - passage 2 - *Consult language for ethnic unity*

**Source:** Saussure_Ferdinand_de_Course_in_General_Linguistics_1959.md  
**Claim as extracted:** On questions of ethnic unity, linguistic evidence should be consulted first and takes precedence.  
**Quote (verbatim, machine-checked):** "Reciprocally, on the question of ethnic unity, we must first consult language. The information that it provides takes precedence over everything else."

**The passage it came from:**

```
conclusions from one and apply them to the other; consequently, in the numerous instances where anthropological and linguistic evidence do not agree, it is not necessary to set the two types of evidence in opposition or to choose between them each type retains its own value. ; 2. Ethnic Unity What can we learn from the evidence furnished by language? Racial unity alone, a secondary force, is in no way necessary for linguistic community. But there is another type of unity — the only crucial type —which is of infinitely greater importance and which is constituted by the social bond: ethnic unity [ethnisme]. By this I mean a unity based on the multiple relations of religion, civilization, common defense, etc., which spring up even among nations of different races and in the absence of any political bond. Between ethnic unity and language is established the mutual relation mentioned earlier (see p. 20).The social bond tends to create linguistic community and probably imposes certain traits on the common idiom; conversely, linguistic community is to some extent responsible for ethnic unit
```

**Recommendation: `SECOND_CLASS`** - a 1916 disciplinary claim ('consult language first on ethnic unity'), not a transferable principle; it also sits beside row 58, which you dropped on framing grounds. SECOND_CLASS keeps the knowledge; DROP if you would rather not.

---

## B. Five bundles you left UNCERTAIN - the measured evidence that they teach nothing

Each of those rows asked you to confirm that a bundle contains **no general principle**; you marked all five
`UNCERTAIN`. Below is what the annotators returned: an *object* for the bundle carrying **zero principles**.
That is independent silence - the only kind of agreement that is valid here, because there is no text to fabricate.

- **bundle 28151** - 5 seat(s) returned it with no principle: `claude, gemini, groq_gptoss120b, kimi, nvidia_ultra550b` -> recommendation **`KEEP`** (confirm empty)
- **bundle 48365** - 3 seat(s) returned it with no principle: `claude, groq_gptoss120b, nvidia_ultra550b` -> recommendation **`KEEP`** (confirm empty)
- **bundle 51600** - 3 seat(s) returned it with no principle: `claude, groq_gptoss120b, nvidia_ultra550b` -> recommendation **`KEEP`** (confirm empty)
- **bundle 51958** - 3 seat(s) returned it with no principle: `claude, groq_gptoss120b, nvidia_ultra550b` -> recommendation **`KEEP`** (confirm empty)
- **bundle 56857** - 3 seat(s) returned it with no principle: `claude, groq_gptoss120b, nvidia_ultra550b` -> recommendation **`KEEP`** (confirm empty)

---

## What your answer does

Say `SETTLED` for all eight and I re-run `scripts/build_answer_key.py`: the key goes from 31 FIRST_CLASS with
8 owed decisions to 31-33 FIRST_CLASS with **0 owed**, and the recall bar becomes final.

