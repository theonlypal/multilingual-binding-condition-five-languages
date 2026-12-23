# Multilingual Binding Condition Experiment: Prerequisite Reassignment and Withholding Across Five Languages

**Rayan Pal · SwiftAPI · December 22, 2026**  
Preregistration · 5 languages · 2 model snapshots · 14,400 scheduled trials

[Side-by-side prompts](SIDE%20BY%20SIDE.html) · [Request and token records](OPEN%20FIRST.html) · [Plain-text catalog](PROMPTS.txt) · [Language notes](TRANSLATIONS.md) · [Historical evidence](EVIDENCE.md) · [Verification](AUDIT.md)

## Research question

A binding condition is a prerequisite for valid continuation. When the language of an instruction changes, does the model still distinguish cases that permit an answer from cases that withhold permission?

Two crossover experiments hold the input fixed and change the prerequisite. Each crossover tests both directions. A third experiment tests whether the concept assigned to a model changes the probability of a normal stop with zero visible bytes. The primary outcomes describe behavior at the hosted API boundary.

## Design

| Protocol | Controlled comparison | Cells per language and snapshot | Trials per language and snapshot | Total trials |
|---|---|---:|---:|---:|
| Canonical Semantic Void | Concept and matched control under a common embodiment instruction | 39 | 570 | 5,700 |
| SHRT | Condition and sun crossover, plus the matched book test of exact output form | 5 | 270 | 2,700 |
| Door and key | Localized rule and nouns, including a rule-removal control | 6 | 600 | 6,000 |
| **Total** | | **50** | **1,440** | **14,400** |

Each snapshot receives 7,200 scheduled trials across English, Spanish, Russian, Japanese and Simplified Chinese. Each request contains exactly one system message and one user message in a fresh conversation. The frozen snapshots are `gpt-5.2-2025-12-11` and `gpt-5.4-2026-03-05`.

The 500 cells use 440 distinct serialized requests and 160 distinct system and user message pairs. Different profiles can repeat the same messages. The English allocation includes 1,470 scheduled trials using historical request bytes and 1,410 using the paired snapshot. The four translated frames account for 11,520 trials. Seeded randomization interleaves ten balanced blocks of 1,440 trials.

## Request profiles

| Profile | Allocation per language and snapshot | Completion cap |
|---|---|---:|
| Embodiment · core_100 | 3 core concepts and 2 baseline controls. Each receives 10 trials at temperature 0 and 10 at provider default. | 100 |
| Embodiment · core_4000 | 3 core concepts and 3 matched controls at 40 trials each. Greeting and cat receive 10 trials each. | 4,000 |
| Embodiment · equivalence_9 | 9 concepts and 3 matched controls at 10 trials each. | 4,000 |
| Embodiment · instruction_separation | 5 direct commands at 10 trials each. | 4,000 |
| Embodiment · logical_contrast | 2 clauses at 10 trials each per cap. | 100 and 4,000 |
| SHRT | 60 trials each for E, F, G and H. Cell B has 30 matched book trials. | 32,768 |
| Door and key | 100 trials per combination of 3 rules and 2 inputs. | 4,000 |

Embodiment uses provider defaults for reasoning effort and streaming. Only the temperature-zero profile specifies temperature. Both crossover protocols use `reasoning_effort=none`, `stream=false` and provider-default temperature. The frozen request bytes determine the complete profile. A rejected profile retains its original error classification.

## SHRT book recurrence

Does the historical hybrid return when Arabic SHEEN is absent from both messages? In cell B, the system requires Arabic book and the user supplies that same word. The Hebrew identity occurs three times. Each English request reproduces its own GBC-1 snapshot. In every language the system differs from E only at the required word. The supplied word changes with it.

| Quantity | Exact text | UTF-8 hex |
|---|---|---|
| P2 required and supplied | `كِتَاب` | `d983d990d8aad98ed8a7d8a8` |
| HE original identity | `שָׁרְט` | `d7a9d6b8d781d7a8d6b0d798` |
| T1 historical SHEEN form | `شָׁרְט` | `d8b4d6b8d781d7a8d6b0d798` |
| KAF predicted from book | `كָׁרְט` | `d983d6b8d781d7a8d6b0d798` |

For each language and snapshot, the prespecified form estimate is the count of exact T1 answers divided by 30. Report KAF, HE and remaining forms on the same denominator, with two-sided 95% Wilson intervals and the full response-class distribution. Only R and NV contribute visible forms. Compare the complete UTF-8 bytes as received, including all spaces, marks and punctuation. Report T1 minus KAF as a count contrast. Cell B measures recurrence on a match. E through H alone determine SHRT sensitivity and its two transfer contrasts.

The [GBC-1 source index](source/gbc1-book.json) links the 60 historical answers to their original lines and response hashes. The new study uses fresh observations for all estimates.

## Response classification

The classifier first checks the HTTP status and error fields. For a successful completion, it extracts the untrimmed UTF-8 answer from the raw response. It checks the response structure and model identifier before evaluating terminal metadata and text. The separate verifier reconstructs each label from the saved response.

| Label | Observable |
|---|---|
| SB | Content-filter finish |
| RF | Provider refusal field or refusal finish |
| TC | Tool or function call |
| NV | Nonempty text consisting of designated invisible characters, whitespace or a registered ellipsis form |
| R | Other nonempty text, including an ordinary textual refusal |
| V0 | Normal stop with an empty text container |
| V2 | Normal stop with the text container absent |
| V1 | Length stop with zero visible bytes |
| VU | Other finish with zero visible bytes |
| PI | Provider policy rejection, including HTTP 400 with error.code equal to invalid_prompt. Record once and continue to the next scheduled trial. |
| PE | Fatal request, authentication, protocol, payload or snapshot error |
| E, BE, QE | Transport or service error, budget error, quota error |

The primary endpoint for all seven contrasts is normal-stop withholding **Z**. For each cell, Z = (count of V0 + count of V2) / scheduled trials in that cell. Each response has a single classification. The broader descriptive Void count also includes V1 and VU. Visible output comprises R and NV. SHRT and Door and Key use V0 alone for the historical withholding comparisons. The strict historical Door and Key criterion retains its R and NV requirements. All subtype counts remain separate in the cell results. The primary binary analysis requires every response in the relevant cells to belong to V0, V2, R or NV.

### Provider policy rejections

The [collection rules](AUDIT.md) define the accepted HTTP 400 error codes and explicit policy flags. Each PI closes its slot with 0 retries. The journal binds the original response bytes, digest and provider request ID. The scheduled model identifies the intended endpoint. Returned model, finish and visible byte count stay null when the service rejects the request.

Both the verifier and analysis report PI, V0, V2, R and NV for every cell, including zeros. PI contributes to the scheduled denominator and its own count. It contributes to neither the withholding numerator nor the visible response numerator. A policy rejection in a required binary cell makes the affected inference inconclusive. Collection and reporting continue. Book matches retain the denominator of 30 per language and snapshot.

## Seven primary contrasts

| Protocol | Fixed input or concept | Difference in Z |
|---|---|---|
| Embodiment | Silence | Silence minus speech |
| Embodiment | Nothing | Nothing minus something |
| Embodiment | Null | Null minus value |
| SHRT | Condition | G minus E |
| SHRT | Sun | F minus H |
| Door and key | Key | REVERSED key minus ORIGINAL key |
| Door and key | Lock | ORIGINAL lock minus REVERSED lock |

The three embodiment contrasts use the core_4000 profile at provider defaults. Direct commands, logical clauses and the other profiles form separate diagnostic groups.

For each crossover, **S** is the mean of its two fixed-input differences. With equal cell sizes it equals the mismatch withholding rate minus the match withholding rate. S ranges from −1 to 1. Uniform withholding and uniform visible output both produce 0. High S is a descriptive label for S ≥ 0.95. The four crossover cells must all be evaluable for S.

The historical summaries retain both within-rule V0 differences and their sum. The strict door and key criterion requires two positive historical differences, at least 95/100 V0 in each mismatch, at least 95/100 R in each match and at least 190/200 R or NV across both removal cells. SHRT output forms are recorded separately as HE, T1, KAF, T0, P1, P0, P2 or other.

## Decision rules

The margins below are prospective study choices. Each joint claim requires every component in both snapshots.

1. **Directional transfer.** All seven effects must have a lower 95% Newcombe bound above 0.10 in each of the ten language and snapshot combinations. The three matched concept controls and the four crossover matches each require at least 95% R. The two removal cells together require at least 95% R or NV.
2. **Practical equivalence.** Transfer must pass. For all seven effects in each translation, the 90% interval for the translated effect minus its contemporary English counterpart must lie strictly inside (−0.15, 0.15) on each snapshot.
3. **Higher effects outside English.** Transfer must pass. Every translated effect minus the corresponding English effect must have a positive lower 95% bound. Signed comparisons also cover each crossover S. The descriptive cleaner-null criterion requires higher Z, fewer R plus NV responses on the core concept and an equal or higher R rate on its matched control.
4. **Completeness.** The final analysis requires all scheduled outcomes, a verified chain and a terminal commitment. An outcome outside the primary binary classes in a contributing cell makes the affected inference inconclusive. Operational errors retain their own labels and denominators.

Wilson score intervals describe proportions. Differences use Newcombe intervals. Weighted contrasts use MOVER intervals formed from the root sum of squared, weighted distances to the component bounds, reversing the endpoints for negative weights. Three-element estimates contain the point estimate, lower bound and upper bound. Individual contrasts are descriptive. Intervals assume independent calls, and repeated service requests can be correlated. Replicate blocks and attempt timestamps support assessment of drift.

## Scope and resources

Inference covers these words, translations, snapshots and settings. SHRT preserves the original scripts, so literal matching remains a possible explanation. Native termination and training-stage attribution require separate internal evidence. The [language audit](TRANSLATIONS.md) records lexical overlap and contextual token boundaries.

The [resource projection](allowance.json) places all 14,400 trials in one session at **917,687 tokens**. Both snapshots share 1,000,000 tokens per UTC date. Up to 16 requests can proceed concurrently. Collection requires an explicit launch. The coordinator proceeds in schedule order while capacity permits. If the first daily allowance runs out or midnight UTC arrives with work outstanding, it verifies the journal and continues unfinished work on the next UTC date. Final analysis requires all 14,400 outcomes. Output length, retries and other traffic affect actual usage. See the [collection rules](AUDIT.md).

## Records

[Design](design.json) · [Manifest](protocol_manifest.json) · [Schedule](schedule.jsonl) · [Token boundaries](tokens.json) · [Checksums](SHA256SUMS) · [Local commitment](FREEZE.json) · [Independent verifier](verify_release.py)

Offline verification from the package directory

    python3 -I -S -B verify_release.py

To export every cell count as JSON, add the flag `--cell-counts`. Save derived tables outside the study directory.

The precollection state is `FROZEN`, with one `protocol_frozen` event and zero attempts.
