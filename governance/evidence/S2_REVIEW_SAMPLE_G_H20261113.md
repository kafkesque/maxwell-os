# S2 REVIEW SAMPLE — every declared field, its census, and the text it came from

- **checkpoint**: `temp/probe_s2det_G.jsonl`
- **records**: 20
- **generation arm(s)**: ['Qwen3-Coder-30B-A3B-Instruct-MLX-4bit']
- **convergent**: 20/20 · **content_type**: {'principle': 20}
- **route**: {'FB': 20} · **extraction_type**: {'descriptive_model': 6, 'empirical_pattern': 5, 'normative_heuristic': 9}
- **machine verdict**: ✅ PASS (0 failure(s), 0 warning(s))

## 1. Field census — declared contract first, then whatever else the record carries

| field | declared | present | empty string |
|---|---|---|---|
| `boundary` | required | 20/20 | 0 |
| `citation` | provenance | 20/20 | 0 |
| `cluster_cohesion` | aux | 20/20 | 0 |
| `cluster_size` | aux | 20/20 | 0 |
| `consequence` | required | 20/20 | 0 |
| `content_type` | required | 20/20 | 0 |
| `created_at` | aux | 20/20 | 0 |
| `definition` | required | 20/20 | 0 |
| `elaboration` | required | 20/20 | 0 |
| `evidence_passages` | aux | 20/20 | 0 |
| `evidence_passages_shown` | aux | 20/20 | 0 |
| `extraction_type` | required | 20/20 | 0 |
| `fb_id` | aux | 20/20 | 0 |
| `gen_model` | stamp | 20/20 | 0 |
| `is_convergent` | aux | 20/20 | 0 |
| `is_summary` | required | 20/20 | 0 |
| `manifest_hash` | stamp | 20/20 | 0 |
| `mechanism` | required | 20/20 | 0 |
| `minhash_signature` | aux | 20/20 | 0 |
| `name` | required | 20/20 | 0 |
| `pipeline_commit` | stamp | 20/20 | 0 |
| `pipeline_run_id` | stamp | 20/20 | 0 |
| `primary_source` | aux | 20/20 | 0 |
| `route` | required | 20/20 | 0 |
| `schema_version` | stamp | 20/20 | 0 |
| `source_authors` | aux | 20/20 | 0 |
| `source_books` | provenance | 20/20 | 0 |
| `source_cluster` | aux | 20/20 | 0 |
| `source_diversity` | aux | 20/20 | 0 |
| `source_ids` | aux | 20/20 | 0 |
| `source_segments` | provenance | 20/20 | 0 |
| `taxonomy_version` | aux | 20/20 | 0 |

## 2. Checks

- ✅ every declared required field present with its declared type and minimum length
- ✅ every enum value inside its declared set (content_type, route, extraction_type)
- ✅ every R14 stamp and every provenance field present
- ✅ every prose field present, non-placeholder
- ✅ every fb_id present and unique

## 3. Full records — the first 4, every field

### 1. Patented Health Monitoring Device

- **fb_id**: `d8851bfdb14121474d5ddc24b0a588b59658c13c1bb3ee24e2424188c9a9dd89` · **content_type**: `principle` · **extraction_type**: `descriptive_model` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub', 'Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md', '[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md'] · **diversity**: 3 · **cluster**: `cluster_160` (size 4, cohesion 0.9411)

**definition** — A health monitoring device that uses a patented technology to draw blood, analyze chemical imbalances, and deliver prescriptions via pharmacist. The device is designed to provide immediate health solutions through a direct connection to consumer devices.

**mechanism** — The device connects to a consumer's device via headphone jack and uses a patented 'happi-stick' to draw a small blood sample. It then analyzes the blood for chemical imbalances and delivers the appropriate prescription through a pharmacist network. The process is designed to be simple and convenient for the user.

**boundary** — Applies to devices that can connect to consumer electronics via headphone jack and have the capability to draw blood samples. Fails when the device cannot interface with the target device or when the blood analysis system is not calibrated for the specific user's needs.

**consequence** — Consumers can receive immediate health solutions through a simplified process that combines device connectivity, blood analysis, and prescription delivery. This creates a seamless health management experience that reduces the need for traditional medical appointments.

**elaboration** — The principle suggests a convergence of personal health technology with consumer electronics, where the device acts as a bridge between user convenience and medical care. The 'happi-stick' technology implies a minimally invasive approach to blood sampling that is designed for frequent use. The pharmacist delivery system indicates a shift toward automated health services that bypass traditional healthcare delivery models. The device's design emphasizes simplicity and accessibility, suggesting it targets users who want quick health solutions without complex medical procedures. The principle implies a broader trend toward integrating health monitoring into everyday consumer technology.

**citation** — Unknown Author (Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9411
- `cluster_size`: 4
- `content_type`: principle
- `created_at`: 2026-11-13T21:27:43.018473+00:00
- `evidence_passages`: `["got something for you. Just plug in the patented happi-stick to your device's headphone jack and stick your finger in. We'll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. Feeling good has never been easier.", "Happier Feeling down? Getting anxious? We,ve got something for you. Just plug in the patented happi-stick to your device's headphone jack and stick your finger in. We'll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. `
- `evidence_passages_shown`: `["got something for you. Just plug in the patented happi-stick to your device’s headphone jack and stick your finger in. We’ll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. Feeling good has never been easier. [image] Instagramaphone. Show off your love for vintage music with Instagramaphone, the hot new audio filte", "We’ve got something for you. Just plug in the patented happi-stick to your device’s headphone jack and stick your finger in. We’ll give you a tiny prick, test your blood for chemical imbalances,`
- `extraction_type`: descriptive_model
- `fb_id`: d8851bfdb14121474d5ddc24b0a588b59658c13c1bb3ee24e2424188c9a9dd89
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: b043108f440cc365
- `minhash_signature`: mh_0
- `pipeline_commit`: 65e808a5
- `pipeline_run_id`: probe-s2det-20261113
- `primary_source`: `{"book": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "reason": "no year metadata; first source"}`
- `route`: FB
- `schema_version`: 3.0
- `source_authors`: `[{"book": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "author": "Unknown Author", "title": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1", "year": ""}, {"book": "Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md", "author": "Lupton, Ellen_Phillips, Jennifer Cole", "title": "Graphic design the new basics", "year": ""}, {"book": "[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md", "author": "Ellen Lupton and Jennifer Cole Phillips", "title": "Graphic Design: The New Basics, Revised and Expa`
- `source_books`: `["Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md", "[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md"]`
- `source_cluster`: cluster_160
- `source_diversity`: 3
- `source_ids`: `["88a6204e56252eb2", "bc31fd7c7f6f920d", "e2b8682607c16f58"]`
- `source_segments`: `["3ae1563323c02c5b27deb09222ad47d5087fe1e63a8efbef83fb80c81a789d3a", "a47477520e9a94faaefe36afe2533a21f9053d97896d83d37922126865029eef", "21a0b7139bb6317a8504c7829d20b046546b22e89dd896c879d8200aa028f7f5", "0e8292129f6116f0b96bc6cfd470aaacd118e5be372c109c3a919c2fc5cd5834"]`
- `taxonomy_version`: v5.7

</details>

**source text this record was extracted from**

- `3ae1563323c02c5b27deb09222ad47d5087fe1e63a8efbef83fb80c81a789d3a` — got something for you. Just plug in the patented happi-stick to your device’s headphone jack and stick your finger in. We’ll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. Feeling good has never been easier. [image] Instagramaphone. Show off your love for vintage music with Instagramaphone, the hot new audio filter. Why should everything sound so clean? With Instagramaphone, you can add audio filters like “vinyl” and “AM radio” to create authentic background noise from a simpler era. Create playlists from iTunes, Spotify, Rdio, and more to play your favorite songs with a nostalgic twist. [image] App a Day Th…
- `a47477520e9a94faaefe36afe2533a21f9053d97896d83d37922126865029eef` — something for you. Just plug in the patented happi-stick to your device's headphone jack and stick your finger in. We'll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. Feeling good has never been easier.] wrap !image Instagramaphone[.] [Show off your love for vintage music with Instagramaphone, the hot new audio filter. Why should everything sound so clean? With Instagramaphone, you can add audio filters like "vinyl" and "AM radio" to create authentic background noise from a simpler era. Create playlists from iTunes, Spotify, Rdio, and more to play your favorite songs with a nostalgic twist.] wrap !image App…
- `21a0b7139bb6317a8504c7829d20b046546b22e89dd896c879d8200aa028f7f5` — We’ve got something for you. Just plug in the patented happi-stick to your device’s headphone jack and stick your finger in. We’ll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. Feeling good has never been easier. Happier Feeling down? Getting anxious? We,ve got something for you. Just plug in the patented happi-stick to your device's headphone jack and stick your finger in. We'll give a tiny little prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door Feeling good has never been easier. Works with iPhone Instagramaphone. Show off your love for vin…
- `0e8292129f6116f0b96bc6cfd470aaacd118e5be372c109c3a919c2fc5cd5834` — hot new audio filter. Why should every thing sound soclean? With Instagramphone, you can add audio filters like "viny!" and "AM radio" to create authentic background noise from simpler era. Create playlists from ITunes, Spotify, Rdio and more to play your favorites songs with a nostalgic twist. Works with iPhone Happier Ptogeny App a Day This student created fourteen fictitious apps in fourteen days as an exercise in rapid design. The apps form a Pix18r HealthNut dystopic family that lampoons society and blurs the lines of what is possible, what is legal, and what is worthwhile. Emma Instagramophone FeedMe Sherwood-Forbes, MFA Studio. Midas Touch Uninterrupt ipoo Memoji Liar, Lair Presence B…

---

### 2. Multimodal Representation in Visual Research

- **fb_id**: `c4faf172dbbe9b4ec194154c4853564b2e5ca027947fb6f9447eaebee43ccbd2` · **content_type**: `principle` · **extraction_type**: `descriptive_model` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub', 'Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md', '[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md'] · **diversity**: 3 · **cluster**: `cluster_161` (size 3, cohesion 0.9828)

**definition** — Visual research projects can employ multiple media formats and technological approaches to explore and express complex subject matter, enabling deeper understanding through diverse representational strategies. This principle describes a methodological approach where different media are used to examine the same conceptual domain.

**mechanism** — This is a descriptive model of how visual research can be structured: using multiple media (MRIs, 3D printing, screen-based interactive environments) to explore a single subject (vegetable anatomy) allows for varied perspectives and enhanced comprehension. The approach involves selecting media that complement each other in revealing different aspects of the subject matter.

**boundary** — Applies when a research project seeks to understand a subject through multiple media formats rather than a single representation. Fails when the subject is better understood through a single medium or when the media selected do not meaningfully contribute to the exploration of the subject.

**consequence** — Projects that utilize multimodal representation can provide richer, more nuanced insights into complex subjects than those relying on单一 media. The integration of diverse media enables researchers to capture and communicate aspects of their subject that might be missed in a single format.

**elaboration** — The principle suggests that the effectiveness of multimodal representation depends on the strategic selection of media that each contribute unique insights to the subject. When media are chosen merely for variety rather than conceptual complementarity, the approach may not enhance understanding. The principle also implies that the choice of media should align with the research question and the nature of the subject being studied. In practice, this approach requires careful consideration of how each medium's affordances support the overall research goals. The principle does not prescribe which specific media to use, but rather describes a pattern of organizing research that emphasizes diversity of representation.

**citation** — Unknown Author (Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9828
- `cluster_size`: 3
- `content_type`: principle
- `created_at`: 2026-11-13T21:27:58.208663+00:00
- `evidence_passages`: `["Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments", "The germ of this idea formed the foundation for this graduate student's extraordinary thesis project, The Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments", "Thesis: Vegetable Anatomy The alterego project"]`
- `evidence_passages_shown`: `["Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments. Hong Wei, MFA Studio. 31 Formstorming Vegetable Anatomy An anatomical visual exploration of siz dif erent vegetables Cucumber Tomato Onion Garlic Ginger Potato Thesis: Vegetable Anatomy The alterego pr", "sequence. The germ of this idea formed the foundation for this graduate student's extraordinary thesis project, The Anatomy of Vegetables (next page), in which she performed complex experiments `
- `extraction_type`: descriptive_model
- `fb_id`: c4faf172dbbe9b4ec194154c4853564b2e5ca027947fb6f9447eaebee43ccbd2
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: b043108f440cc365
- `minhash_signature`: mh_1
- `pipeline_commit`: 65e808a5
- `pipeline_run_id`: probe-s2det-20261113
- `primary_source`: `{"book": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "reason": "no year metadata; first source"}`
- `route`: FB
- `schema_version`: 3.0
- `source_authors`: `[{"book": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "author": "Unknown Author", "title": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1", "year": ""}, {"book": "Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md", "author": "Lupton, Ellen_Phillips, Jennifer Cole", "title": "Graphic design the new basics", "year": ""}, {"book": "[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md", "author": "Ellen Lupton and Jennifer Cole Phillips", "title": "Graphic Design: The New Basics, Revised and Expa`
- `source_books`: `["Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md", "[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md"]`
- `source_cluster`: cluster_161
- `source_diversity`: 3
- `source_ids`: `["88a6204e56252eb2", "bc31fd7c7f6f920d", "e2b8682607c16f58"]`
- `source_segments`: `["8c0eb7162d350fd532d313f1eea87a7860dde7c91bf20b9f93afeee8d93994cc", "7f9301f2f3107cf1453970a4a15f83984e26ebe5f443cac59c05d6df0a506745", "43e04bd6380731731c73afd01632a0dca7222904f8b0a9072957efeb782bfdc4"]`
- `taxonomy_version`: v5.7

</details>

**source text this record was extracted from**

- `8c0eb7162d350fd532d313f1eea87a7860dde7c91bf20b9f93afeee8d93994cc` — Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments. Hong Wei, MFA Studio. 31 Formstorming Vegetable Anatomy An anatomical visual exploration of siz dif erent vegetables Cucumber Tomato Onion Garlic Ginger Potato Thesis: Vegetable Anatomy The alterego project (left page) ignited this designer’s appetite for rigorous and elaborate experimentation with complex and multiple media. Her thesis project, The Anatomy of Vegetables, starts with material studies, dissection, and analysis, which are then transformed into tangible contexts, such as a highly in…
- `7f9301f2f3107cf1453970a4a15f83984e26ebe5f443cac59c05d6df0a506745` — sequence. The germ of this idea formed the foundation for this graduate student's extraordinary thesis project, The Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments. [Hong Wei, MFA Studio.] wrap !image Thesis: Vegetable Anatomy The alterego project (left page) ignited this designer's appetite for rigorous and elaborate experimentation with complex and multiple media. Her thesis project, The Anatomy of Vegetables, starts with material studies, dissection, and analysis, which are then transformed into tangible contexts, such as a highly interactiv…
- `43e04bd6380731731c73afd01632a0dca7222904f8b0a9072957efeb782bfdc4` — motion sequence. The germ of this idea formed the foundation for this graduate student’s extraordinary thesis project, The Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments. Hong Wei, MFA Studio. [image] Thesis: Vegetable Anatomy The alterego project (left page) ignited this designer’s appetite for rigorous and elaborate experimentation with complex and multiple media. Her thesis project, The Anatomy of Vegetables, starts with material studies, dissection, and analysis, which are then transformed into tangible contexts, such as a highly interacti…

---

### 3. Visual Hierarchy Through Ground-Image Relationships

- **fb_id**: `e03e2af7d9ad8ddd09f1912e807e55cf41e845ab3b6e817b57b13a0f21b2a94f` · **content_type**: `principle` · **extraction_type**: `empirical_pattern` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub', 'Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md', '[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md'] · **diversity**: 3 · **cluster**: `cluster_162` (size 3, cohesion 0.9603)

**definition** — Designers strategically manipulate the ground-image relationship to guide visual attention and communicate meaning. This principle leverages perceptual organization to establish clear hierarchies between elements in a composition.

**mechanism** — The ground-image relationship is a Gestalt principle where viewers naturally organize visual elements into figure and ground, with one element becoming the focal point (ground) and another becoming the secondary element (image). When designers deliberately reverse or manipulate this relationship, they create new visual hierarchies that can communicate specific messages or challenge expectations.

**boundary** — Applies when designers have control over visual elements and can manipulate their perceptual organization. Fails when the ground-image relationship is determined by external constraints or when the design lacks sufficient visual contrast to establish clear figure-ground distinctions.

**consequence** — Because of this principle, designers can create compositions that guide viewer attention to specific elements or communicate conceptual relationships through visual manipulation rather than explicit labeling or text.

**elaboration** — The principle operates on the fundamental human tendency to organize visual information into figure-ground relationships, which is a core aspect of perceptual psychology. When designers reverse the typical ground-image relationship—such as making a retouched figure become the ground and interface become the image—they create a deliberate disruption that can communicate themes about digital manipulation or transformation. This approach works particularly well in conceptual or artistic design where the visual strategy itself becomes part of the message. The effectiveness of this principle depends on the viewer's familiarity with Gestalt principles and their ability to perceive the manipulated relationship. In commercial or informational design, such manipulations may confuse rather than clarify meaning if not carefully executed.

**citation** — Unknown Author (Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9603
- `cluster_size`: 3
- `content_type`: principle
- `created_at`: 2026-11-13T21:28:11.138691+00:00
- `evidence_passages`: `["Retouched Figure becomes ground and interface becomes image in this poster about digital manipulation", "Trafficked Luggage tags represent proof of ownership when baggage is moved", "the distribution of unprinted areas in magazines designed to appeal to readers with different levels of wealth"]`
- `evidence_passages_shown`: `["becomes ground and interface becomes image in this poster about digital manipulation. Shiva Nallaperumal, MFA Studio. Winner, 4th Biennial Graphic Design Festival, Breda, Netherlands. 113 Gestalt Principles in 2012. the Netherlands ranked amongst the top 7 source countries for trafficked victims forced Trafficked Luggage tags represent proof of into prostitiution. ownership when baggage is moved f", "materializing) the distribution of unprinted areas in magazines designed to appeal to readers with different levels of wealth. Sally Maier, MFA Studio. [image] Retouched Figure becomes ground an`
- `extraction_type`: empirical_pattern
- `fb_id`: e03e2af7d9ad8ddd09f1912e807e55cf41e845ab3b6e817b57b13a0f21b2a94f
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: b043108f440cc365
- `minhash_signature`: mh_2
- `pipeline_commit`: 65e808a5
- `pipeline_run_id`: probe-s2det-20261113
- `primary_source`: `{"book": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "reason": "no year metadata; first source"}`
- `route`: FB
- `schema_version`: 3.0
- `source_authors`: `[{"book": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "author": "Unknown Author", "title": "Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1", "year": ""}, {"book": "Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md", "author": "Lupton, Ellen_Phillips, Jennifer Cole", "title": "Graphic design the new basics", "year": ""}, {"book": "[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md", "author": "Ellen Lupton and Jennifer Cole Phillips", "title": "Graphic Design: The New Basics, Revised and Expa`
- `source_books`: `["Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub", "Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md", "[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md"]`
- `source_cluster`: cluster_162
- `source_diversity`: 3
- `source_ids`: `["88a6204e56252eb2", "bc31fd7c7f6f920d", "e2b8682607c16f58"]`
- `source_segments`: `["4fa07e810a8109e8fda6d2cfea0ad3ff39d15ad0e3172ccf893a2b341ea8fd29", "70750ea27273b8129c6ccf330ec00661a18a99a3abda1ade7e2fd9a8e4edad8a", "4ac436e2d0470a432d03b8f662f4492a433287cb701d5410fbf5a6791fd24251"]`
- `taxonomy_version`: v5.7

</details>

**source text this record was extracted from**

- `4fa07e810a8109e8fda6d2cfea0ad3ff39d15ad0e3172ccf893a2b341ea8fd29` — becomes ground and interface becomes image in this poster about digital manipulation. Shiva Nallaperumal, MFA Studio. Winner, 4th Biennial Graphic Design Festival, Breda, Netherlands. 113 Gestalt Principles in 2012. the Netherlands ranked amongst the top 7 source countries for trafficked victims forced Trafficked Luggage tags represent proof of into prostitiution. ownership when baggage is moved from one destination to another via modern transportation networks. In this poster about USD $32, 000, 000 is generated from the humen trafficking the scourge of human trafficking, a female industry each year worldwide. figure has been cut from a luggage tag, taking shape as negative space. This vuln…
- `70750ea27273b8129c6ccf330ec00661a18a99a3abda1ade7e2fd9a8e4edad8a` — materializing) the distribution of unprinted areas in magazines designed to appeal to readers with different levels of wealth. Sally Maier, MFA Studio. [image] Retouched Figure becomes ground and interface becomes image in this poster about digital manipulation. Shiva Nallaperumal, MFA Studio. Winner, 4th Biennial Graphic Design Festival, Breda, Netherlands. [image] Trafficked Luggage tags represent proof of ownership when baggage is moved from one destination to another via modern transportation networks. In this poster about the scourge of human trafficking, a female figure has been cut from a luggage tag, taking shape as negative space. This vulnerable, voided body has been stripped of id…
- `4ac436e2d0470a432d03b8f662f4492a433287cb701d5410fbf5a6791fd24251` — distribution of unprinted areas in magazines designed to appeal to readers with different levels of wealth. [Sally Maier, MFA Studio.] wrap !image Retouched Figure becomes ground and interface becomes image in this poster about digital manipulation. [Shiva Nallaperumal, MFA Studio. Winner, 4th Biennial Graphic Design Festival, Breda, Netherlands.] wrap_small !image Trafficked Luggage tags represent proof of ownership when baggage is moved from one destination to another via modern transportation networks. In this poster about the scourge of human trafficking, a female figure has been cut from a luggage tag, taking shape as negative space. This vulnerable, voided body has been stripped of ide…

---

### 4. Policy-Driven Information Access Control

- **fb_id**: `5ddb5a9588645bf680f3dcafae05c6fc1e0e051576513b389a4fef2d981b0bc1` · **content_type**: `principle` · **extraction_type**: `descriptive_model` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf', 'The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3.epub', 'The UX book process and guidelines for ensuring a quality user experience Hartson, Rex_Pyla, Pardha S liber3.md'] · **diversity**: 3 · **cluster**: `cluster_164` (size 6, cohesion 0.9445)

**definition** — Organizational systems enforce access control based on legal and policy constraints, where certain information is restricted and requests for such information must be denied with written explanation according to regulatory requirements.

**mechanism** — This is a descriptive model of how policy enforcement operates within information systems: when a user (acting as an intermediary) requests information that is legally restricted, the system must deny access and provide a written notice via specified communication channels (e.g., regular mail) as mandated by policy and law.

**boundary** — Applies to systems where information access is governed by legal or regulatory policy constraints. Fails when the system does not have clear policy boundaries or when the policy does not require written notification of denied access.

**consequence** — Because of this principle, organizations must design user interfaces and system workflows that explicitly handle denied access scenarios with appropriate communication channels and policy compliance mechanisms.

**elaboration** — The principle reflects a structured approach to information governance where system design must account for both access control logic and the communication of access restrictions. The requirement for written notice suggests a formal compliance process that goes beyond simple denial, indicating that the system must support audit trails and documentation of policy enforcement. This principle implies that the system must distinguish between different types of information access, with some being inherently restricted by law or policy. The mechanism also suggests that the system must support multiple communication channels for policy compliance, not just digital notifications. The principle operates at the intersection of system design and regulatory compliance, requiring that user experience design accommodate not just functionality but also the legal and policy context of information access.

**citation** — Unknown Author (Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9445
- `cluster_size`: 6
- `content_type`: principle
- `created_at`: 2026-11-13T21:28:42.048537+00:00
- `evidence_passages`: `["an agent working for the organization, the actual system user, acting as an information intermediary for the client/applicant. If the applicant requests certain information, to which access is not allowed, the request is denied and policy based on law requires that an explanatory written notice be sent via regular mail.", "Screens referred to in the \"instructional bulletin\" about this kind of interac"]`
- `evidence_passages_shown`: `["an agent working for the organization, the actual system user, acting as an information intermediary for the client/applicant. If the applicant requests certain information, to which access is not allowed, the request is denied and policy based on law requires that an explanatory written notice be sent via regular mail. Screens referred to in the “instructional bulletin” about this kind of interac", "an agent working for the organization, the actual system user, acting as an information intermediary for the client/applicant. If the applicant requests certain information, to which access is n`
- `extraction_type`: descriptive_model
- `fb_id`: 5ddb5a9588645bf680f3dcafae05c6fc1e0e051576513b389a4fef2d981b0bc1
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: b043108f440cc365
- `minhash_signature`: mh_3
- `pipeline_commit`: 65e808a5
- `pipeline_run_id`: probe-s2det-20261113
- `primary_source`: `{"book": "Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf", "reason": "no year metadata; first source"}`
- `route`: FB
- `schema_version`: 3.0
- `source_authors`: `[{"book": "Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf", "author": "Unknown Author", "title": "Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011", "year": ""}, {"book": "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3.epub", "author": "Unknown Author", "title": "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3", "year": ""}, {"book": "The UX b`
- `source_books`: `["Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf", "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3.epub", "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex_Pyla, Pardha S liber3.md"]`
- `source_cluster`: cluster_164
- `source_diversity`: 3
- `source_ids`: `["054ea726b3a7c82b", "53aea238273448c4", "d6f149fdb0d7afb1"]`
- `source_segments`: `["179357e6603dbc0782b09b99a54b44052d6decfbb4979435499b56287c3471ab", "5ef1516dedd338d8e5c6f90429f89dbd0831072d6c14cfad0331310d05d96e41", "d206d7bbfccb3eb8803ca7c60d1e3f0c60b32a326273f760320db5bf818a03da", "a3ef0465eb18a1a0e1147f3653c163c134f6ba16ac837b608292dd1f42fe1d6a", "6539eda814b96829b4c4fbf6c5be7c489a523f9408a5ad573a92784f6760d50f", "31db7aaa1ab1d57dddec9582753289717f0778727dae03bf25198f206d0301f4"]`
- `taxonomy_version`: v5.7

</details>

**source text this record was extracted from**

- `179357e6603dbc0782b09b99a54b44052d6decfbb4979435499b56287c3471ab` — an agent working for the organization, the actual system user, acting as an information intermediary for the client/applicant. If the applicant requests certain information, to which access is not allowed, the request is denied and policy based on law requires that an explanatory written notice be sent via regular mail. Screens referred to in the “instructional bulletin” about this kind of interaction are used to make a record of the request and the information denial decision, and to automatically generate and send out the notice. The opportunities for errors are abundant and the applicant will not receive the legally required notice if the user, the agent using the computer, fails to follo…
- `5ef1516dedd338d8e5c6f90429f89dbd0831072d6c14cfad0331310d05d96e41` — an agent working for the organization, the actual system user, acting as an information intermediary for the client/applicant. If the applicant requests certain information, to which access is not allowed, the request is denied and policy based on law requires that an explanatory written notice be sent via regular mail. Screens referred to in the "instructional bulletin" about this kind of interaction are used to make a record of the request and the information denial decision, and to automatically generate and send out the notice. The opportunities for errors are abundant and the applicant will not receive the legally required notice if the user, the agent using the computer, fails to follo…
- `d206d7bbfccb3eb8803ca7c60d1e3f0c60b32a326273f760320db5bf818a03da` — will not receive the notice. IMPORTANT: To get the REC date and the REMARKS to propagate to the LPFW screen, you must remember two things: {} 1. On of the LDNY, you must answer YES to PRINT NOTICE, otherwise the REC date and REMARKS will not propagate to the LPFW. 2. When you press ENTER on of the LDNY screen, you are returned to the LPFP screen, a screen you have already completed. You must ENTER through this screen. This will return you to the 800 Number screen. Do NOT use the normal procedure of using the PF3 key to return to the 800 Number screen because it will prevent the appropriate "INFORMAL DENIAL" from propagating to REMARKS on the LPFW screen. Will a user remember all this, say, a…
- `a3ef0465eb18a1a0e1147f3653c163c134f6ba16ac837b608292dd1f42fe1d6a` — applicant will not receive the notice. IMPORTANT: To get the REC date and the REMARKS to propagate to the LPFW screen, you must remember two things: 1. On of the LDNY, you must answer YES to PRINT NOTICE, otherwise the REC date and REMARKS will not propagate to the LPFW. 2. When you press ENTER on of the LDNY screen, you are returned to the LPFP screen, a screen you have already completed. You must ENTER through this screen. This will return you to the 800 Number screen. Do NOT use the normal procedure of using the PF3 key to return to the 800 Number screen because it will prevent the appropriate “INFORMAL DENIAL” from propagating to REMARKS on the LPFW screen. Will a user remember all this,…
- `6539eda814b96829b4c4fbf6c5be7c489a523f9408a5ad573a92784f6760d50f` — an agent working for the organization, the actual system user, acting as an information intermediary for the client/applicant. If the applicant requests certain information, to which access is not allowed, the request is denied and policy based on law requires that an explanatory written notice be sent via regular mail. Screens referred to in the 'instructional bulletin' about this kind of interaction are used to make a record of the request and the information denial decision, and to automatically generate and send out the notice. The opportunities for errors are abundant and the applicant will not receive the legally required notice if the user, the agent using the computer, fails to follo…
- `31db7aaa1ab1d57dddec9582753289717f0778727dae03bf25198f206d0301f4` — REC field and 'INFORMAL DENIAL' to the REMARKS field on the LPFW screen. If this data is not propagated to the LPFW, the applicant will not receive the notice . IMPORTANT: To get the REC date and the REMARKS to propagate to the LPFW screen, you must remember two things: 1. On of the LDNY, you must answer YES to PRINT NOTICE, otherwise the REC date and REMARKS will not propagate to the LPFW. 2. When you press ENTER on of the LDNY screen, you are returned to the LPFP screen, a screen you have already completed. You must ENTER through this screen. This will return you to the 800 Number screen. Do NOT use the normal procedure of using the PF3 key to return to the 800 Number screen because it wil…

---

## 4. What this file does not claim

It does not say the FBs are TRUE, well-formed *knowledge*, or non-duplicative across clusters —
those are S4/S5 questions. It says the S2 contract is MET and shows the sentences, so a human
can judge fidelity against the quoted source text.
