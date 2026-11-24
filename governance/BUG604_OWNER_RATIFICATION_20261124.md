# BUG-604 — THE OWNER'S RATIFICATION TABLE (2026-11-24)

**RATIFICATION (owner word, 2026-11-24): "I ratify the 77 pairs."** Rows 1-77 are ratified as SAME WORK.
Rows 78-80 remain `VOL?` (NOT SAME — separate series volumes) unless the owner separately marks them `SAME`.
A cluster citing both identities of a ratified row is a SINGLE-source cluster and must not be counted convergent.

Every row below is a pair of book identities that the canonical source_id did NOT collapse and the Broder detector
DID (`scripts/detect_title_renames.py`, jaccard >= 0.60, deterministic, read-only). Ratifying a row means ONE thing:
**these two identities are the same work**, so a cluster citing both is a SINGLE-source cluster and must not be
counted convergent.

MEASURED CONSEQUENCE OF NOT RATIFYING (2026-11-24, read-only, no engine): of the 5,377 clusters the delta run would
treat as convergent, **177 (3.29%) collapse to exactly one work** after merging these pairs, and **51 of those are in
FT-1's 1,316-target delta** — so 51 FBs would be committed asserting cross-source convergence they do not have.

MARK `X` to REJECT a row (the two identities are genuinely DIFFERENT works — e.g. a series volume). Unmarked = ratified.
Rows already flagged by the volume heuristic were removed from the merge in the measurement above; they are listed
last, marked `VOL?`, and are NOT counted as the same work unless you mark them `SAME`.

| # | sim | A (author — title) | B (author — title) | reject |
|---|---|---|---|---|
| 1 | 1.000 | Eric-Jorgenson — The Almanack of Naval Ravikant: A Guide to Wealth and | Eric Jorgenson — The Almanack of Naval Ravikant: A Guide to Wealth and |  |
| 2 | 1.000 | Charles J. Forceville, Eduardo Urios-Aparisi — Multimodal Metaphor | Charles-J. Forceville, Eduardo Urios-Aparisi — Multimodal Metaphor |  |
| 3 | 1.000 | Mike Monteiro — You'RE My Favorite Client | Mike Monteiro — Youre My Favorite Client |  |
| 4 | 0.984 | Chan Ik, Park, Ho Eun, Lee — Emotional Expression and Effective Commun | 1 Chan Ik, Park, 2 Ho Eun, Lee — Emotional Expression and Effective Co |  |
| 5 | 0.966 | Robert Anton Wilson — Cosmic Trigger The Final Secret of the Illuminat | Robert Anton Wilson — Cosmic Trigger I |  |
| 6 | 0.962 | Ellen Lupton — Thinking with Type: A Critical Guide for Designers, Wri | Ellen Lupton — Thinking with Type, A |  |
| 7 | 0.935 | Robert Anton Wilson — Cosmic Trigger III: My Life After Death | Robert Anton Wilson — Cosmic Trigger I |  |
| 8 | 0.935 | Robert Bringhurst — The Elements of Typographic Style | Robert Bringhurst — The Elements of Typographic Style v3.0 |  |
| 9 | 0.925 | Désirée Motta-Roth e Fábio Santiago Nascimento — transitivity in visua | Désirée Motta-Roth Fábio Santiago Nascimento — Transitivity in visual  |  |
| 10 | 0.903 | Robert Anton Wilson — Cosmic Trigger The Final Secret of the Illuminat | Robert Anton Wilson — Cosmic Trigger III: My Life After Death |  |
| 11 | 0.893 | Trish and Chris Meyer — After Effects Apprentice Real-World Skills for | Trish and Chris Meyer — After Effects Apprentice: Real-World Skills fo |  |
| 12 | 0.889 | Andrews, RJ — Info We Trust | RJ Andrews — Info We Trust: How to Inspire the World with Data |  |
| 13 | 0.872 | David J. Bland — Testing Business Ideas A Field Guide for Rapid | Bland, David J. — Testing Business Ideas A Field Guide for Rapid |  |
| 14 | 0.871 | Anonymous — The Branding Brief Canny | Anonymous — The Rebranding Brief Canny |  |
| 15 | 0.868 | Benedikt Gro — Generative Design Visualize, Program, and Create with J |  — Generative Design_ Visualize, Program, and Create with JavaScript i |  |
| 16 | 0.861 | Julie Rodriguez and Piotr Kaczmarek — Visualizing Financial Data | Rodriguez, Julie; Kaczmarek, Piotr — Visualizing Financial Data |  |
| 17 | 0.851 | Mark Lemon — Towards a Typology of Typographic Signification | Mark Lemon — Towards a Typology of Typographic Signif |  |
| 18 | 0.846 | Anonymous — Week 5 : Continuing the BMC ... {#slide-1} - Your Business | Anonymous — Week 8 : Business Plans and Marketing |  |
| 19 | 0.837 | Tamara Munzner — Visualization Analysis and Design | Tamara Munzner — Visualization Analysis  Design |  |
| 20 | 0.833 | Joanne Baker — Don't Get a Job, Build a Business | Joan Baker — Don't Get a Job, Build a Business |  |
| 21 | 0.833 | Centered Worlds — Things We Could Design For More Than Human | Centered Worlds_clean — Things We Could Design For More Than Human |  |
| 22 | 0.826 | 50 Cent — Hustle Harder, Hustle Smarter |  — Hustle Harder, Hustle Smarter |  |
| 23 | 0.818 | Ellen Lupton, Jennifer Cole Phillips — Graphic Design: The New Basics | Ellen Lupton, Jennifer Cole Phillips — Graphic De |  |
| 24 | 0.815 | Timothy Samara — Making and Breaking the Grid A Graphic Design Layout  | Timothy D. Samara — Making and Breaking the Grid, Second Edition, Upda |  |
| 25 | 0.811 | Michael Bierut — How to Use Graphic Design to Sell Things, Explain Thi | Michael Bierut — How to use graphic design to sell things, explain thi |  |
| 26 | 0.806 | Rajat Bhargava, Will Herman — The Startup Playbook | Rajat Bhargava — The Startup Playbook Founder-to-Founder Advice from T |  |
| 27 | 0.792 | Sarrah Vesselov and Taurie Davis — Building Design Systems Unify User  | Sarrah Vesselov — Building Design Systems Unify User Experiences throu |  |
| 28 | 0.786 | Rob Thomas, Paul Zikopoulos, Kate Soule — AI Value Creators | Rob Thomas, Paul Zikopoulos, Kate Soule — AI Value Creators Beyond the |  |
| 29 | 0.783 | Marty Neumeier — The Brand Flip | Neumeier, Marty — The Brand Flip: Why Customers Now Run Companies and  |  |
| 30 | 0.775 | Scott E. Page — Understanding Complexity | Professor Scott E. Page — Understanding Complexity |  |
| 31 | 0.775 | Sean Adams — The Designer's Dictionary of Color | Sean Adams — The Designer s Dictionary of Type |  |
| 32 | 0.773 | David Airey — Logo Design Love: A Guide to Creating Iconic Brand Ident | Airey, David — Logo Design Love: A Guide to Creating Iconic Brand Iden |  |
| 33 | 0.770 | David J. Bland, Alex Osterwalder — Testing Business Ideas A Field Guid | David J. Bland — Testing Business Ideas A Field Guide for Rapid |  |
| 34 | 0.750 | Ilene Strizver — Type Rules | Strizver, Ilene — Type Rules: The Designer's Guide to Professional Typ |  |
| 35 | 0.743 | Scott Belsky — Making Ideas Happen Overcoming the Obstacles Between Vi | Scott Belsky — Making Ideas Happen: Overcoming the Obstacles Between V |  |
| 36 | 0.741 | Michael Bierut, Paul Rand — Thoughts on design | Bierut, Michael; Rand, Paul — Thoughts on design |  |
| 37 | 0.732 | Robert Anton Wilson — Cosmic Trigger II Down to Earth | Robert Anton Wilson — Cosmic Trigger III: My Life After Death |  |
| 38 | 0.731 | Marty Neumeier — The Brand Flip | Marty Neumeier — The Brand Gap: How to Bridge the Distance Between Bus |  |
| 39 | 0.727 | Anonymous — G2A Method 2023 (works as of JUNE 26th) | Anonymous — God-Man the Word Made Flesh |  |
| 40 | 0.725 | Robert Anton Wilson — Cosmic Trigger II Down to Earth | Robert Anton Wilson — Cosmic Trigger I |  |
| 41 | 0.724 | Eric Siegel — The AI Playbook | Eric Siegel — The AI Playbook Mastering the Rare Art of Machine Learni |  |
| 42 | 0.721 | Christian Mosbæk Johannessen, Theo van Leeuwen — The Materiality of Wr | Christian Mosbaek Johannessen; Theo van Leeuwen — The Materiality of W |  |
| 43 | 0.719 | Anonymous — Silent Weapons for Quiet Wars |  — Silent Weapons for Quiet Wars - An Introduction Programming Manual |  |
| 44 | 0.714 | Erika Hall — Just Enough Research | Erika Hall — Just Enough Research, 2nd Edition |  |
| 45 | 0.706 | Anonymous — Style | Anonymous — Style Board |  |
| 46 | 0.705 | Alireza Parandeh — Building Generative AI Services with FastAPI A Prac | Alireza Parandeh — Building Generative AI Services with FastAPI_ A Pra |  |
| 47 | 0.700 | Robert Anton Wilson — Cosmic Trigger The Final Secret of the Illuminat | Robert Anton Wilson — Cosmic Trigger II Down to Earth |  |
| 48 | 0.700 | Matt Pearson — Generative Art: A Practical Guide Using Processing | Matt Pearson — Generative Art(BookFi.org) |  |
| 49 | 0.698 | Clayton M. Christensen — The Innovator’s Dilemma: When New Technologie | Clayton M. Christensen — The Innovator's Dilemma, with a New Foreword: |  |
| 50 | 0.692 | Donella H. Meadows — Thinking in Systems A Primer | Donella Meadows — Thinking in Systems: A Primer |  |
| 51 | 0.684 | Ellen Lupton — Thinking with Type, A | Ellen Lupton — Thinking with Type  A Critical Guid |  |
| 52 | 0.682 | Anonymous — Design Thinking for Visual Design workflow | Anonymous — Design Thinking (UX) for Visual Design |  |
| 53 | 0.682 | Louise J. Ravelli and T h e o V an L e e u w e n — Modality in the dig | Ravelli, L. J. — Modality in the digital age |  |
| 54 | 0.682 | Joey Korenman — The Freelance Manifesto A Field Guide for the Modern M | Joey Korenman — The Freelance Manifesto: A Field Guide for the Modern  |  |
| 55 | 0.676 | Addy Osmani — Beyond Vibe Coding (for True Epub) | Addy Osmani — Beyond Vibe Coding |  |
| 56 | 0.676 | STEVEN PRESSFIELD — The War of Art Break Through the Blocks and Win yo | Steven Pressfield — The War of Art: Winning the Inner Creative Battle |  |
| 57 | 0.672 | David J. Bland, Alex Osterwalder — Testing Business Ideas A Field Guid | Bland, David J. — Testing Business Ideas A Field Guide for Rapid |  |
| 58 | 0.667 | Ali Arsanjani, Juan Pablo Bustos — Agentic Architectural Patterns for  | Agent Systems — Agentic Architectural Patterns for Building Multi |  |
| 59 | 0.667 | Nathan Yau — Visualize This The FlowingData Guide to Design, Visualiza | Yau Nathan — Visualize This: The FlowingData Guide to Design, Visualiz |  |
| 60 | 0.661 | Theo van Leeuwen and Emilia Djonov — Notes towards a semiotics of kine | Theo van Leeuwen — Towards a semiotics of typography |  |
| 61 | 0.660 | Robert E. Stevens, Philip K. Sherwood, J. Paul Dunn, David L. Loudon — | Robert E. Stevens, Philip K. Sherwood, J. Paul Dunn, David L. Loudon — |  |
| 62 | 0.658 | Ellen Lupton — Thinking with Type: A Critical Guide for Designers, Wri | Ellen Lupton — Thinking with Type  A Critical Guid |  |
| 63 | 0.649 | Anna Feigenbaum and Aria Alamalhodaei — The Data Storytelling Workbook | Anna Feigenbaum Aria Alamalhodaei — The Data Storytelling Workbook |  |
| 64 | 0.640 | Lindsey Marshall and Lester Meachem — How to Use Type | Marshall, Lindsey  Meachem, Lester — How to use ty |  |
| 65 | 0.636 | Dan Mall — Pricing Design | Mall Dan — Pricing Design |  |
| 66 | 0.631 | Opportunity Recognition — Andreas Engelen; Clara von Gagern; Monika En | Andreas Engelen; Clara von Gagern; Monika Engelen — Opportunity Recogn |  |
| 67 | 0.625 | Mitsuru Minakuchi — Automatic Kinetic Typography Composer | Katsumi Tanaka — Automatic Kinetic Typography Composer |  |
| 68 | 0.625 | Anonymous — The One-Page Way to Reinvent Your Work at Any Life Stage | Anonymous — The RFP - RFQ Template Canny |  |
| 69 | 0.625 | George Bokhua — Principles of Logo Design |  — Principles of Logo Design: A Practical Guide to Creating |  |
| 70 | 0.625 | Anonymous — Score: Deluxe Startup Business Plan Template | Anonymous — Scoping: Estimating Framework |  |
| 71 | 0.625 | Xiaozhong He — Transitivity of kinetic typography: theory and applicat | Xiang Zhang — Transitivity of kinetic typography: theory and applicati |  |
| 72 | 0.615 | Anonymous — G2A Method 2023 (works as of JUNE 26th) | Anonymous — Grids: A Great Tool to Create Order and Consistency |  |
| 73 | 0.613 | Philip Kotler, Hermawan Kartajaya, Iwan Setiawan — Marketing 7.0 | Philip Kotler, Kevin Lane Keller, Alexander Chernev, Jagdish N. Sheth, |  |
| 74 | 0.611 | Marty Neumeier — The Brand Gap: How to Bridge the Distance Between Bus | Marty Neumeier — The Brand Gap, Revised Edition |  |
| 75 | 0.609 | Anonymous — Email Marketing: Cold emails - Proactive Approach | Anonymous — Marketing |  |
| 76 | 0.607 | Alan Male — Illustration A Theoretical & Contextual Perspective | Alan Male — Theoretical and Contextual Perspective |  |
| 77 | 0.600 | Anonymous — Start-Up-Programme-Finance-Workbook | Anonymous — Style |  |
| 78 | 0.947 | Shane Parrish and Rhiannon Beaubien — The Great Mental Models, Volume  | Shane Parrish, Rhiannon Beaubien, Rosie Leizrowice — The Great Mental  | VOL? |
| 79 | 0.947 | Shane Parrish and Rhiannon Beaubien — The Great Mental Models, Volume  | Shane Parrish, Rhiannon Beaubien — The Great Mental Models, Volume 4:  | VOL? |
| 80 | 0.947 | Shane Parrish, Rhiannon Beaubien, Rosie Leizrowice — The Great Mental  | Shane Parrish, Rhiannon Beaubien — The Great Mental Models, Volume 4:  | VOL? |

**77 pairs proposed for ratification, 3 flagged as possible series volumes.**
