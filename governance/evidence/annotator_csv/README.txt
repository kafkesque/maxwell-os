WHAT IS IN THIS FOLDER — read this first
========================================

Six CSV files built from the six model replies you submitted. Open them in Excel, Numbers or
Google Sheets. They are saved as UTF-8 with BOM so accented characters and curly quotes display.

START WITH BUNDLE_REVIEW.csv (and read START_HERE.txt). The other files are reference.

You submitted SIX files. They came from FIVE hosted seats, and ONE label is wrong.

    2026-11-14 16:19Z: claude001.txt and kimi001.txt were byte-identical (42,821 bytes).
    2026-11-14 16:37Z: claude001.txt was REPLACED by a different, second Claude run (27,048 bytes,
                      76 principles). kimi001.txt still holds the earlier bytes.

    So the 121-principle text is an EARLIER CLAUDE RUN SAVED UNDER THE NAME kimi, not a Kimi answer -
    and that fits the recorded fact that Kimi REFUSED on C3 grounds. The exporter flags it as
    STALE_COPY_OF and it must not be counted as an independent reader.

    The two Claude runs are a free control: same model, same prompt, two runs, 35.0% lexical agreement
    but 98.0% verified-passage overlap. A model that disagrees with itself 65% of the time tells you
    what the lexical rule measures, and it is not knowledge. See section 4.

Files
-----

1. principles_all.csv       — one row per principle. 428 rows, 13 columns.
2. summary_by_model.csv     — one row per reviewer.
3. bundle_matrix.csv        — one row per bundle, all reviewers side by side.
4. agreement.csv            — one row per pair of reviewers.
5. agreement_sensitivity.csv— the same agreement measured across six different settings, so you
                              can see how much the number moves on its own. Read this before
                              quoting any agreement percentage.
6. BUNDLE_REVIEW.csv       — THE ONE TO READ: one row per bundle, six answers side by side, ranked
                              most-contested first, with a YOUR_VERDICT column. Nothing in this
                              folder is more useful than this file.

--------------------------------------------------------------------------------------------------
1. principles_all.csv — ONE ROW PER PRINCIPLE (428 rows)
--------------------------------------------------------------------------------------------------
   Filter by "model"     to read one reviewer at a time.
   Filter by "cluster_id" to put all reviewers on the same bundle side by side.
   Filter by "quote_status" = NOT_IN_SOURCE to see claims the book text does not support.

   Columns:
     model                  which reviewer said it
     cluster_id             which bundle (matches the worksheet and the bundle .txt files)
     band                   the bundle's size band (2, 3-5, 6-20, 21+)
     bundle_size            exact passage count in that bundle
     principle_index        its position in that reviewer's answer
     name                   the short label the reviewer gave
     claim                  the principle, in one sentence
     quote                  the passage text the reviewer says supports it
     quote_chars            length of that quote
     passage_index          which passage the reviewer SAID it came from (its own count, unchecked)
     quote_status           the graded check, see below
     quote_found_in_passage which passage the quote was ACTUALLY found in (0 = never found)
     quote_score            0.00-1.00, how much of the quote is in the closest passage

   quote_status is machine-checked against the book text on your machine. No model judges it.
   It is a LADDER, strongest rung first, and only the bottom two count as fabrication:

     FOUND_EXACT        the sentence is there, character for character (whitespace and case aside)
     FOUND_NORMALISED   there once punctuation is ignored - an em dash, curly quote or hyphen is
                        the only difference
     NEAR_QUOTE         90%+ of the quote's five-word runs appear in one passage: a real sentence
                        lightly abridged, or a close paraphrase
     NOT_IN_SOURCE      none of the above - the reviewer wrote a sentence that is not in the books
     QUOTE_TOO_SHORT    under 25 characters, too short to prove anything either way

   Why the ladder exists: the first cut of this exporter was binary (FOUND / NOT_IN_SOURCE) and it
   reported 22 fabricated claims. Several were real sentences that differed by an em dash. Calling
   that a fabrication is a false accusation, and it inflated the one number the whole instrument
   rests on. On the ladder the same files give 10, not 22.

   NEAR_QUOTE is 0 for every reviewer - nobody paraphrased - so the middle rung rescued nothing.
   All 12 rescued quotes are FOUND_NORMALISED. That is the honest reading: on this sample the
   reviewers either quoted the book exactly or invented, with very little in between.

--------------------------------------------------------------------------------------------------
2. summary_by_model.csv — ONE ROW PER REVIEWER
--------------------------------------------------------------------------------------------------
     model                   claude, deepseek, glm, gpt, grok
     file_status             OK, or OK_UNESCAPED_QUOTES:2 for gpt (see the note at the bottom)
     bundles_answered        how many of the 40 bundles it returned an answer for
     bundles_missing         bundles it never answered (do NOT read as zero quality)
     principles              total principles it produced
     quotes_exact            quotes found character-for-character
     quotes_normalised       quotes found once punctuation is ignored
     quotes_near             quotes that are 90%+ the same text
     quotes_verified         exact + normalised + near = quotes genuinely grounded in the books
     quotes_not_in_source    quotes that are not in the books at all
     quotes_too_short        under 25 characters
     fabrication_rate        (not_in_source + too_short) / principles
     bundles_answered_none   bundles where it said "nothing here to extract"

   Current numbers:

     claude     40 answered    76 principles    76 grounded   0 not in source   0.0%  16 none
     kimi       40            121               116             5                 4.1%   6 none  <- AN EARLIER CLAUDE RUN
     glm        40             74                71             3                 4.1%   6 none
     gpt        40             55                52             3                 5.5%  14 none
     deepseek   40             55                54             1                 1.8%  12 none
     grok       35             47                46             1                 2.1%  12 none

   The second Claude run is the most careful answer in the set: every quote verbatim, and it abstained
   16 times. Abstention and quote accuracy travel together in this data.

   Grok answered only 35 of 40. The five it skipped are: cluster_30226, cluster_34012_s32,
   cluster_34385, cluster_37465, cluster_37589. Its percentages rest on a smaller base.

   Read the last column carefully. gpt said "nothing here to extract" 14 times out of 40, and
   claude said it 6 times. That difference is the single biggest reason gpt's agreement figures
   look bad - it is abstaining, not contradicting. See section 4.

--------------------------------------------------------------------------------------------------
3. bundle_matrix.csv — ONE ROW PER BUNDLE, ALL REVIEWERS SIDE BY SIDE
--------------------------------------------------------------------------------------------------
   For each reviewer: how many principles, how many fabricated, and the principle NAMES.
   This is the sheet for eyeballing: read across a row and see whether five independent readers
   found the same things in the same text.

--------------------------------------------------------------------------------------------------
4. agreement.csv — ONE ROW PER PAIR OF REVIEWERS
--------------------------------------------------------------------------------------------------
   IMPORTANT: this table changed its matching rule, so its percentages are LOWER than the numbers
   quoted earlier (claude-deepseek was 62.5%, now 45.0%). The old rule compared all of a bundle's
   words as one pool, which flattered short answers. The new rule matches principle to principle
   in both directions. The change is documented here rather than quietly applied.

     bundles_shared            bundles both answered
     bundles_both_speak        of those, bundles where both actually produced principles
     bundles_agree             how many of those the rule counts as agreeing
     agreement_rate            bundles_agree / bundles_shared
     agreement_when_both_speak bundles_agree / bundles_both_speak  (abstentions excluded)
     mean_principle_match      THE MOST USEFUL COLUMN: the average continuous match score,
                               0.00-1.00, over both-speak bundles. No threshold, no cliff.
     median_principle_match    the same, middle value
     coverage_a_mean           how much of model A's principles had a counterpart in B
     coverage_b_mean           how much of B's had one in A
     a_silent_b_speaks         A said "nothing here" where B found something
     b_silent_a_speaks         the reverse
     bundles_both_silent       both said "nothing here" (these count as agreement)
     passage_overlap_all       mean share of cited source passages that both readers used
     passage_overlap_bundles_3plus  the same, but only for bundles of 3+ passages
     n_bundles_3plus           how many bundles that average is built on

   Two things you must know before reading any percentage here:

   (a) THE LEXICAL NUMBERS ARE FRAGILE AND PARTLY MEASURE GRANULARITY, NOT KNOWLEDGE.
       One model will pack three of another's principles into one sentence ("Three parts of
       strategy"), or split one into three. The words then fail to line up no matter how right
       both readers are, and a one-to-many match scores ~0.36 by construction. The task does not
       constrain how many principles an answer may contain, so answer length is a free choice and
       it moves the agreement figure. agreement_sensitivity.csv makes this visible: the same five
       files give anywhere from 0% to 88% agreement depending only on the matching threshold.
       Therefore: DO NOT use any agreement percentage as a quality target. It cannot carry that
       weight, and a pipeline scored against it would be scored against a coin toss.

   (b) THE ROBUST COLUMN IS passage_overlap_*.
       It asks a question that does not depend on wording or on how many principles a reader chose
       to write: did the two readers ground their claims in the SAME PASSAGES of the same bundle?
       It uses the VERIFIED quote location, not the passage number the model claimed. Current
       numbers, bundles of 3+ passages:

         deepseek-glm 0.962   claude-deepseek 0.923   claude-glm 0.922
         deepseek-gpt 0.917   claude-gpt 0.847       glm-grok 0.833
         claude-grok 0.818    glm-gpt 0.812           gpt-grok 0.778   deepseek-grok 0.750

       Every pair, including gpt at 0.85 against Claude, is reading the same source sentences.
       The readers converge on WHERE and diverge on WORDING. That is the real finding, and it is
       much stronger evidence than any lexical agreement rate.

       Caveat, stated because it changes the reading: band-2 bundles (two passages only) give
       0.98 overlap mechanically - with two passages, citing one of the same two already scores
       1.00. That is why the column you should read is restricted to bundles of 3+ passages.
       The all-bundles column is reported for completeness, not for inference.

--------------------------------------------------------------------------------------------------
5. agreement_sensitivity.csv — THE METRIC MEASURING ITSELF
--------------------------------------------------------------------------------------------------
   Six settings per pair: no stemming / 6-letter stemming, and matching thresholds 0.50 to 0.65.
   The point of the file is the SPREAD. If a pair reads 87.9% at one setting and 45.5% at another,
   the number is a property of the setting, not of the readers. Quote the spread, not a point.

How to read all of this — the short version
-------------------------------------------
   1. Trust the quote columns. They are arithmetic against the source text, and no model is
      involved. Fabrication is 1.8%-5.5%, and about half of the earlier "fabrications" turned out
      to be punctuation.
   2. Trust passage overlap. All five readers ground in the same passages: 0.75-0.96.
   3. Distrust any single agreement percentage. Read the spread in
      agreement_sensitivity.csv, and read mean_principle_match for the continuous picture.
   4. Note who abstains. gpt abstains 14/40, deepseek and grok 12/40, claude and glm 6/40.
      Abstention differences alone can swing a pairwise agreement rate by 20 points.

What this CANNOT tell you (state this whenever you quote a number)
-----------------------------------------------------------------
- It is not precision or recall. It measures whether readers converge, not whether a principle is
  right. A shared blind spot - all models abstracting the same way - is invisible here.
- "Not in source" is not the same as "wrong": a misquoted true principle counts as not-in-source,
  and a faithful quote of something that is not a principle counts as grounded.
- Passage overlap being high does not prove the readers agree on MEANING. Five readers can quote
  the same sentence and draw five different lessons from it. It proves they read the same page,
  which is weaker than agreement and stronger than nothing.
- Grok answered 35 of 40, so its figures rest on a smaller base.
- Without your own blind reading of a few rows, this set measures "LLMs agree with LLMs". Your
  gold labels are the only anchor to truth in the whole exercise.

One transport defect worth knowing about (gpt only)
---------------------------------------------------
gpt001.txt arrived with four occurrences of a backslash-backslash-quote where a backslash-quote
was meant - a quote inside a quote, escaped one level too deep by whatever chat interface copied
it. Strict JSON therefore ended those strings early and TWO of gpt's 40 bundles were unparseable,
which would have been reported as "bundles missing". That would be a measurement error, because
absent is not zero. The exporter unescapes that exact sequence, only when strict parsing loses
bundles, and records it in file_status as OK_UNESCAPED_QUOTES:2. The repair cannot flatter gpt:
its quotes are then verified against the source text, so mangled text would surface as
NOT_IN_SOURCE. It did not - gpt's quotes verify at 52/55.

Regenerate these files at any time:
    /Users/barn/miniforge3/bin/python3 governance/evidence/export_annotator_csv_20261114.py \
        temp/claude001.txt temp/glm001.txt temp/deepseek001.txt temp/grok001.txt \
        temp/gpt001.txt temp/kimi001.txt
