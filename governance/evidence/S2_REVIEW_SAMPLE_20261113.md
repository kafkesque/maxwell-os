# S2 REVIEW SAMPLE — every declared field, its census, and the text it came from

- **checkpoint**: `temp/probe_s2det_A.jsonl`
- **records**: 22
- **generation arm(s)**: ['Qwen3-Coder-30B-A3B-Instruct-MLX-4bit']
- **convergent**: 22/22 · **content_type**: {'principle': 22}
- **route**: {'FB': 22} · **extraction_type**: {'normative_heuristic': 11, 'descriptive_model': 8, 'empirical_pattern': 3}
- **machine verdict**: ✅ PASS (0 failure(s), 0 warning(s))

## 1. Field census — declared contract first, then whatever else the record carries

| field | declared | present | empty string |
|---|---|---|---|
| `boundary` | required | 22/22 | 0 |
| `citation` | provenance | 22/22 | 0 |
| `cluster_cohesion` | aux | 22/22 | 0 |
| `cluster_size` | aux | 22/22 | 0 |
| `consequence` | required | 22/22 | 0 |
| `content_type` | required | 22/22 | 0 |
| `created_at` | aux | 22/22 | 0 |
| `definition` | required | 22/22 | 0 |
| `elaboration` | required | 22/22 | 0 |
| `evidence_passages` | aux | 22/22 | 0 |
| `evidence_passages_shown` | aux | 22/22 | 0 |
| `extraction_type` | required | 22/22 | 0 |
| `fb_id` | aux | 22/22 | 0 |
| `gen_model` | stamp | 22/22 | 0 |
| `is_convergent` | aux | 22/22 | 0 |
| `is_summary` | required | 22/22 | 0 |
| `manifest_hash` | stamp | 22/22 | 0 |
| `mechanism` | required | 22/22 | 0 |
| `minhash_signature` | aux | 22/22 | 0 |
| `name` | required | 22/22 | 0 |
| `pipeline_commit` | stamp | 22/22 | 0 |
| `pipeline_run_id` | stamp | 22/22 | 0 |
| `primary_source` | aux | 22/22 | 0 |
| `route` | required | 22/22 | 0 |
| `schema_version` | stamp | 22/22 | 0 |
| `source_authors` | aux | 22/22 | 0 |
| `source_books` | provenance | 22/22 | 0 |
| `source_cluster` | aux | 22/22 | 0 |
| `source_diversity` | aux | 22/22 | 0 |
| `source_ids` | aux | 22/22 | 0 |
| `source_segments` | provenance | 22/22 | 0 |
| `taxonomy_version` | aux | 22/22 | 0 |

## 2. Checks

- ✅ every declared required field present with its declared type and minimum length
- ✅ every enum value inside its declared set (content_type, route, extraction_type)
- ✅ every R14 stamp and every provenance field present
- ✅ every prose field present, non-placeholder
- ✅ every fb_id present and unique

## 3. Full records — the first 4, every field

### 1. Patented Health Monitoring Device

- **fb_id**: `3d5e40691250784ed77d4bc906f1fdb095b1ebae22fb8d09e42201b76bc2a3a7` · **content_type**: `principle` · **extraction_type**: `normative_heuristic` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub', 'Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md', '[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md'] · **diversity**: 3 · **cluster**: `cluster_160` (size 4, cohesion 0.9411)

**definition** — A health monitoring device that uses a patented technology to test blood chemistry through a device connected to a headphone jack, providing immediate analysis and automated prescription delivery. The principle describes a specific technological approach to personal health management.

**mechanism** — This is a prescriptive heuristic: the device enables users to self-monitor health through a specific hardware interface (headphone jack connection) and automated service delivery (pharmacist prescription). The device is described as a solution to health problems through a specific method of use (plugging in, pricking finger) rather than a general health principle.

**boundary** — Applies when a user has access to a device with a headphone jack and desires automated health monitoring. Fails when the device is not compatible with the user's device or when the user prefers traditional healthcare methods over automated solutions.

**consequence** — Because of this principle, users can receive immediate health analysis and prescription delivery through a specific technological interface rather than traditional healthcare pathways.

**elaboration** — The principle describes a specific product design and user interaction pattern rather than a general health management mechanism. The device's reliance on a headphone jack suggests it's designed for specific device compatibility, which limits its applicability. The emphasis on 'patented' and 'hot new' indicates this is a commercial product positioning rather than a fundamental health principle. The device appears to target specific health concerns like 'feeling anxious' or 'feeling down' rather than comprehensive health management. The principle reflects a trend toward automated health solutions but doesn't describe the underlying health mechanisms or medical principles.

**citation** — Unknown Author (Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9411
- `cluster_size`: 4
- `content_type`: principle
- `created_at`: 2026-11-13T19:18:27.219761+00:00
- `evidence_passages`: `["got something for you. Just plug in the patented happi-stick to your device's headphone jack and stick your finger in. We'll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. Feeling good has never been easier.", "Happier Feeling down? Getting anxious? We,ve got something for you. Just plug in the patented happi-s", "something for you. Just plug in the patented happi-stick to your device's headphone jack and stick your finger in. We'll give you a tiny prick, test your blood for chemical imbalances, then have a `
- `evidence_passages_shown`: `["got something for you. Just plug in the patented happi-stick to your device’s headphone jack and stick your finger in. We’ll give you a tiny prick, test your blood for chemical imbalances, then have a pharmacist deliver the right prescription to your door. Feeling good has never been easier. [image] Instagramaphone. Show off your love for vintage music with Instagramaphone, the hot new audio filte", "We’ve got something for you. Just plug in the patented happi-stick to your device’s headphone jack and stick your finger in. We’ll give you a tiny prick, test your blood for chemical imbalances,`
- `extraction_type`: normative_heuristic
- `fb_id`: 3d5e40691250784ed77d4bc906f1fdb095b1ebae22fb8d09e42201b76bc2a3a7
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: d8991308c22fb39f
- `minhash_signature`: mh_0
- `pipeline_commit`: 8ff800a8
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

### 2. Multimodal Representation in Design Education

- **fb_id**: `0554133542b7da444ab5403424998bdd0ced3e79ee724f7a4f765955cd2133a2` · **content_type**: `principle` · **extraction_type**: `descriptive_model` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub', 'Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md', '[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md'] · **diversity**: 3 · **cluster**: `cluster_161` (size 3, cohesion 0.9828)

**definition** — Design education projects can integrate multiple media and representation modes to explore and communicate complex concepts, enabling students to investigate subjects like vegetable anatomy through diverse technological and artistic approaches.

**mechanism** — This is a descriptive model of how design projects can be structured to incorporate multiple media types (e.g., MRIs, 3D printing, screen-based environments) to represent and analyze a subject matter in depth. The model describes the organization and relationship of different media within a single project, not a causal process or observed correlation.

**boundary** — Applies to design education contexts where students are encouraged to use multiple media forms in their projects. Fails when projects are constrained to single-medium approaches or when multimodal integration is not supported by pedagogical frameworks.

**consequence** — Students who engage in multimodal design projects develop more comprehensive understanding and communication strategies for complex subjects, as they must translate concepts across different media formats.

**elaboration** — The principle reflects a pedagogical approach that values experimental and interdisciplinary methods in design education, where students are not limited to traditional representation techniques but are encouraged to explore how different media can reveal new aspects of a subject. The model suggests that such integration enhances learning by forcing students to consider a concept from multiple perspectives. This approach aligns with contemporary design education's emphasis on cross-disciplinary inquiry and technological fluency. The principle does not prescribe how to achieve this integration but rather describes the structure of projects that successfully employ it. The use of specific media like MRIs and 3D printing indicates that this principle applies to design education that embraces advanced technologies and experimental methods.

**citation** — Unknown Author (Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9828
- `cluster_size`: 3
- `content_type`: principle
- `created_at`: 2026-11-13T19:18:44.751691+00:00
- `evidence_passages`: `["Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments", "The germ of this idea formed the foundation for this graduate student's extraordinary thesis project, The Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments", "The germ of this idea formed the foundation for this graduate student's extraordinary thes`
- `evidence_passages_shown`: `["Anatomy of Vegetables (next page), in which she performed complex experiments examining the vocabulary of vegetables across media, from MRIs to 3D printing and screen-based interactive environments. Hong Wei, MFA Studio. 31 Formstorming Vegetable Anatomy An anatomical visual exploration of siz dif erent vegetables Cucumber Tomato Onion Garlic Ginger Potato Thesis: Vegetable Anatomy The alterego pr", "sequence. The germ of this idea formed the foundation for this graduate student's extraordinary thesis project, The Anatomy of Vegetables (next page), in which she performed complex experiments `
- `extraction_type`: descriptive_model
- `fb_id`: 0554133542b7da444ab5403424998bdd0ced3e79ee724f7a4f765955cd2133a2
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: d8991308c22fb39f
- `minhash_signature`: mh_1
- `pipeline_commit`: 8ff800a8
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

### 3. Gestalt Principles in Visual Design

- **fb_id**: `87105afe7af32d89aaea5366efb318caacdc7a6ffce604bbcedb2057d380fc22` · **content_type**: `principle` · **extraction_type**: `empirical_pattern` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1.epub', 'Graphic design the new basics Lupton, Ellen_Phillips, Jennifer Cole liber3-1.md', '[Ellen_Lupton,_Jennifer_Cole_Phillips]_Graphic_Des.md'] · **diversity**: 3 · **cluster**: `cluster_162` (size 3, cohesion 0.9603)

**definition** — Gestalt principles describe how humans naturally perceive and organize visual elements into meaningful wholes. These principles govern how viewers interpret relationships between elements, such as figure-ground organization, grouping, and closure, shaping the effectiveness of visual communication.

**mechanism** — The human visual system applies innate perceptual rules to organize elements into coherent patterns. These include principles like proximity (elements near each other are grouped), similarity (repeated elements form a unit), and closure (incomplete shapes are perceived as whole). These rules are not learned but are part of the cognitive architecture that processes visual information.

**boundary** — Applies when visual elements are arranged in ways that trigger natural perceptual responses. Fails when the design deliberately subverts or obscures these principles, or when the viewer lacks familiarity with the visual language (e.g., abstract or culturally specific imagery).

**consequence** — Designs that align with Gestalt principles communicate more effectively by leveraging how the human mind naturally organizes information. Misapplication or ignoring these principles can lead to confusion or misinterpretation of the intended message.

**elaboration** — Gestalt principles are not arbitrary rules but reflect deep cognitive structures that evolved to help humans make sense of complex visual environments. They operate below conscious awareness, meaning that designers who understand them can create more intuitive and impactful visuals. The principles are universal in their application across cultures and media, though their specific manifestations may vary in context. For example, the figure-ground relationship (as seen in the digital manipulation poster) is a foundational principle that affects how viewers distinguish foreground from background. These principles also underlie many design systems and typographic conventions, making them foundational to visual literacy.

**citation** — Unknown Author (Graphic design the new basics Lupton, Ellen;Phillips, Jennifer Cole liber3-1)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9603
- `cluster_size`: 3
- `content_type`: principle
- `created_at`: 2026-11-13T19:18:59.222006+00:00
- `evidence_passages`: `["Retouched Figure becomes ground and interface becomes image in this poster about digital manipulation", "Trafficked Luggage tags represent proof of ownership when baggage is moved", "the distribution of unprinted areas in magazines designed to appeal to readers with different levels of wealth"]`
- `evidence_passages_shown`: `["becomes ground and interface becomes image in this poster about digital manipulation. Shiva Nallaperumal, MFA Studio. Winner, 4th Biennial Graphic Design Festival, Breda, Netherlands. 113 Gestalt Principles in 2012. the Netherlands ranked amongst the top 7 source countries for trafficked victims forced Trafficked Luggage tags represent proof of into prostitiution. ownership when baggage is moved f", "materializing) the distribution of unprinted areas in magazines designed to appeal to readers with different levels of wealth. Sally Maier, MFA Studio. [image] Retouched Figure becomes ground an`
- `extraction_type`: empirical_pattern
- `fb_id`: 87105afe7af32d89aaea5366efb318caacdc7a6ffce604bbcedb2057d380fc22
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: d8991308c22fb39f
- `minhash_signature`: mh_2
- `pipeline_commit`: 8ff800a8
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

### 4. Community Recognition and Appreciation

- **fb_id**: `cfbcc41113ef431124f3b9e4cf1e87d509630ac3aa8acbf43043a7820b41e5a3` · **content_type**: `principle` · **extraction_type**: `descriptive_model` · **is_convergent**: `True` · **route**: `FB`
- **sources**: ['Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf', 'The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3.epub', 'The UX book process and guidelines for ensuring a quality user experience Hartson, Rex_Pyla, Pardha S liber3.md'] · **diversity**: 3 · **cluster**: `cluster_163` (size 3, cohesion 0.9795)

**definition** — Organizational communities benefit from formal acknowledgment and celebration of contributions, fostering engagement and strengthening relational bonds among members.

**mechanism** — This is a descriptive model of community dynamics: recognizing individual contributions through shared experiences (parties, meals, events) and tangible tokens (hats, cakes) creates a sense of belonging and mutual appreciation. These practices function as social rituals that reinforce community identity and encourage continued participation.

**boundary** — Applies to communities where members interact regularly in shared physical or virtual spaces and value social connection as part of their participation. Fails in highly transactional or anonymous environments where social bonding is not a priority or where formal recognition is perceived as insincere or performative.

**consequence** — Communities that incorporate structured recognition practices experience higher retention of contributors and stronger collaborative networks. Members are more likely to invest time and effort when their contributions are visibly acknowledged and celebrated.

**elaboration** — The principle reflects a fundamental human need for social validation and inclusion, particularly in professional or open-source communities where individual effort might otherwise go unnoticed. The specific examples (UAF hat, Fourth of July cake) suggest that recognition takes both symbolic and experiential forms that are meaningful to the community's culture. These practices also serve as informal governance mechanisms that help maintain community norms and values. The emphasis on shared events like 'Usability Day parties' and 'dinners and picnics' indicates that recognition is most effective when embedded in ongoing communal activities rather than isolated acknowledgments. The principle implies that sustainable community health depends on balancing task-oriented work with relationship-building practices.

**citation** — Unknown Author (Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011)

<details><summary>all remaining fields</summary>

- `cluster_cohesion`: 0.9795
- `cluster_size`: 3
- `content_type`: principle
- `created_at`: 2026-11-13T19:19:15.542938+00:00
- `evidence_passages`: `["the fun we have had with them at Usability Day parties and at dinners and picnics at Hartveld", "In particular, we thank Terence Andre for creating the UAF hat, used at many meetings, and Miranda Capra for baking a UAF cake for one of our famous Fourth of July parties", "Finally, we are grateful for all the support from Andre ´ Cuello, Dave Bevans, Steve Elliot, and all the others at Morgan Kauffman"]`
- `evidence_passages_shown`: `["the fun we have had with them at Usability Day parties and at dinners and picnics at Hartveld. In particular, we thank Terence Andre for creating the UAF hat, used at many meetings, and Miranda Capra for baking a UAF cake for one of our famous Fourth of July parties. Finally, we are grateful for all the support from Andre ´ Cuello, Dave Bevans, Steve Elliot, and all the others at Morgan Kauffman. ", "had with them at Usability Day parties and at dinners and picnics at Hartveld. In particular, we thank Terence Andre for creating the UAF hat, used at many meetings, and Miranda Capra for baking`
- `extraction_type`: descriptive_model
- `fb_id`: cfbcc41113ef431124f3b9e4cf1e87d509630ac3aa8acbf43043a7820b41e5a3
- `gen_model`: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit
- `is_convergent`: True
- `is_summary`: False
- `manifest_hash`: d8991308c22fb39f
- `minhash_signature`: mh_3
- `pipeline_commit`: 8ff800a8
- `pipeline_run_id`: probe-s2det-20261113
- `primary_source`: `{"book": "Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf", "reason": "no year metadata; first source"}`
- `route`: FB
- `schema_version`: 3.0
- `source_authors`: `[{"book": "Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf", "author": "Unknown Author", "title": "Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011", "year": ""}, {"book": "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3.epub", "author": "Unknown Author", "title": "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3", "year": ""}, {"book": "The UX b`
- `source_books`: `["Rex Hartson & Pardha S. Pyla - The UX Book Process and Guidelines for Ensuring a Quality User Experience - 2011.pdf", "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex;Pyla, Pardha S liber3.epub", "The UX book process and guidelines for ensuring a quality user experience Hartson, Rex_Pyla, Pardha S liber3.md"]`
- `source_cluster`: cluster_163
- `source_diversity`: 3
- `source_ids`: `["054ea726b3a7c82b", "53aea238273448c4", "d6f149fdb0d7afb1"]`
- `source_segments`: `["a75d62ebe0cf76a52dea8ef13ed26b295bc82d4c5f8fc29c3d64d6694ad915d2", "0954e5d70a2828adcc1e66be9fb087a1a7b39269646858bded773be196fefad3", "715a81814c3267a9f992b33f6fb748bae411a033fb5906de9518a720912c198c"]`
- `taxonomy_version`: v5.7

</details>

**source text this record was extracted from**

- `a75d62ebe0cf76a52dea8ef13ed26b295bc82d4c5f8fc29c3d64d6694ad915d2` — the fun we have had with them at Usability Day parties and at dinners and picnics at Hartveld. In particular, we thank Terence Andre for creating the UAF hat, used at many meetings, and Miranda Capra for baking a UAF cake for one of our famous Fourth of July parties. Finally, we are grateful for all the support from Andre ´ Cuello, Dave Bevans, Steve Elliot, and all the others at Morgan Kauffman. It has been a pleasure to work with this organization. Guiding Principles for the UX Practitioner Be goal-directed. Don't be dogmatic; use your common sense. Context is everything. The answer to most questions is 'it depends.' It's about the people. Everything should be evaluated in its own way. Imp…
- `0954e5d70a2828adcc1e66be9fb087a1a7b39269646858bded773be196fefad3` — had with them at Usability Day parties and at dinners and picnics at Hartveld. In particular, we thank Terence Andre for creating the UAF hat, used at many meetings, and Miranda Capra for baking a UAF cake for one of our famous Fourth of July parties. pageavoid !image pageavoid !image Finally, we are grateful for all the support from André Cuello, Dave Bevans, Steve Elliot, and all the others at Morgan Kauffman. It has been a pleasure to work with this organization. {} Guiding Principles for the UX Practitioner Be goal-directed. Don't be dogmatic; use your common sense. Context is everything. The answer to most questions is "it depends." It's about the people. Everything should be evaluated …
- `715a81814c3267a9f992b33f6fb748bae411a033fb5906de9518a720912c198c` — we have had with them at Usability Day parties and at dinners and picnics at Hartveld. In particular, we thank Terence Andre for creating the UAF hat, used at many meetings, and Miranda Capra for baking a UAF cake for one of our famous Fourth of July parties. [image] [image] Finally, we are grateful for all the support from André Cuello, Dave Bevans, Steve Elliot, and all the others at Morgan Kauffman. It has been a pleasure to work with this organization. Guiding Principles for the UX Practitioner Be goal-directed. Don’t be dogmatic; use your common sense. Context is everything. The answer to most questions is “it depends.” It’s about the people. Everything should be evaluated in its own wa…

---

## 4. What this file does not claim

It does not say the FBs are TRUE, well-formed *knowledge*, or non-duplicative across clusters —
those are S4/S5 questions. It says the S2 contract is MET and shows the sentences, so a human
can judge fidelity against the quoted source text.
