# SOURCE-LIBRARY RENAME PLAN — 2026-11-12T12:39:27Z

> Authority **D-3048** (owner word 2026-10-16 (verbatim): "yes I would prefer rename to only include author - title - year format"). Template `{author} - {title} - {year}`. This file is a
> **plan**: it renames nothing, and the act that applies it is separate, owner-worded and plan-first.

## What this plan may touch, and what it may not

- defective names in the library: **1134**
- COUPLED to an ingest (a rename here is a re-ingest act, T-172): **1048**
- ELIGIBLE now (no reference yet, metadata derived from the file's own container): **2**
- eligible rows whose metadata carries NO year (the year segment is omitted, never invented): **0**

## Every refusal, with the reason it was declared under

| reason | rows | what it means |
|---|---|---|
| `already_resolved_by_an_ingest` | 1048 | already resolved by an ingest |
| `author_is_not_an_author` | 4 | author is not an author |
| `kind_has_no_declared_metadata_source` | 8 | kind has no declared metadata source |
| `no_metadata_in_a_declared_source` | 64 | no metadata in a declared source |
| `proposed_name_already_exists` | 1 | proposed name already exists |
| `referenced` | 7 | referenced |

## The eligible rows

| current name | proposed name | metadata source | bytes |
|---|---|---|---|
| `Culture jam (Kalle Lasn) (z-library.sk, 1lib.sk, z-lib.sk).pdf` | `Kalle Lasn - Culture jam - 2012.pdf` | pdf_info | 13670016 |
| `Visual Explanations - Images and Quantities, Evidence and Narrative (Edward R. Tufte) (z-lib.org).pdf` | `Edward Tufte - “Visual Explanations Images and Quantities, Evidence and Narrative” - 2008.pdf` | pdf_info | 20208330 |

## What this plan does NOT do

- it does not rename anything, and it does not write to the library (a bare run writes no file);
- it does not propose a name for a row whose own metadata carries no author or no title;
- it does not touch a COUPLED name: those ride the next ingest window (T-172) or not at all;
- it does not derive a name from a filename, from a model or from a guess.
