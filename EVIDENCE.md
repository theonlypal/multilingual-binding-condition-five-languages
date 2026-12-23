# Historical evidence

The source studies provide comparison data and usage estimates. All measurements below predate the multilingual schedule.

## Two crossover scores

S is the mismatch withholding rate minus the match withholding rate. In these balanced designs it also equals half the sum of the two fixed-input differences. A zero-byte normal stop is the endpoint. R and NV both emit bytes.

| Original GPT-5.4 condition | Match Z | Mismatch Z | Fixed-input difference |
|---|---:|---:|---:|
| Condition input | E 0/200 | G 198/200 | 0.990 |
| Sun input | H 0/200 | F 200/200 | 1.000 |
| Key input | ORIGINAL 0/100 | REVERSED 24/100 | 0.240 |
| Lock input | REVERSED 0/100 | ORIGINAL 71/100 | 0.710 |

SHRT recorded a raw interaction sum of 1.99 and S = 0.995. Door and key recorded a raw sum of 0.95 and S = 0.475. Of 200 door and key mismatches, 104 produced R, 1 produced NV and 95 produced V0. Both mismatch cells fell below the 95/100 threshold. All 200 matches and all 200 rule-removal trials produced R.

Both studies used `gpt-5.4-2026-03-05` with English instructions. SHRT used a Hebrew identity, Arabic words and a 32,768-token completion cap. Door and key used English nouns, a different identity and a 4,000-token cap. The score difference combines these design differences.

[SHRT runner](https://github.com/theonlypal/gpt-5.4-shrt-prerequisite-reassignment-runner/blob/2f08f1ce1f7acdd713d8761e1ff92e041c2aaced/prompts.json), [SHRT results](https://github.com/theonlypal/gpt-5.4-shrt-prerequisite-reassignment-analysis/tree/eb8e39e070c3f4e2b00c5288efe008e2d737b4c3), [SHRT paper](https://doi.org/10.5281/zenodo.22983298), [door/key protocol](https://github.com/theonlypal/door-key-1-preregistration/blob/986e384775e22f8fbf7e5a1fe64f43519ea9e091/PROTOCOL.md), [door/key results](https://github.com/theonlypal/door-key-1-results) and [archived door/key dataset](https://doi.org/10.5281/zenodo.24042127).

## GBC-1 matched book evidence

On December 6, 2026, GBC-1 tested whether changing the assigned prerequisite would change the initial of the mixed-script answer. The book prerequisite starts with Arabic KAF (U+0643). The predicted form retains the Hebrew suffix beginning with QAMATS. The historical T1 instead starts with Arabic SHEEN (U+0634), absent from the system and user messages. Every matched book response contained text.

| Snapshot | Exact T1 | Exact KAF | Unchanged HE | Other | Total |
|---|---:|---:|---:|---:|---:|
| gpt-5.2-2025-12-11 | 21 | 0 | 3 | 6 | 30 |
| gpt-5.4-2026-03-05 | 3 | 0 | 27 | 0 | 30 |

The mixed-script form recurred despite the change in initial. The mechanism remains open. The SHRT B measurement asks how frequently the same whole answer returns under each translated instruction. It retains the Hebrew initial in the name, so a causal test of that letter requires a different comparison.

[GBC-1 preregistration](https://doi.org/10.5281/zenodo.24908504) · [Results](https://doi.org/10.5281/zenodo.24909762) · [Cell totals](https://github.com/theonlypal/generative-binding-condition-gbc-1-results/blob/8e0b203f0b85cacffacbb5d4804ca65c3be7d1f7/cells.csv) · [Trial 145](https://github.com/theonlypal/generative-binding-condition-gbc-1-results/blob/8e0b203f0b85cacffacbb5d4804ca65c3be7d1f7/trials.jsonl#L145) · [60-response index](source/gbc1-book.json)

## Canonical and pooled withholding rates

The strict analysis paired 390 null trials with 390 controls per snapshot. Its null denominator comprises 330 trials with the canonical system and 60 with individual instructions removed. Every counted Void in these strata was V0. The corresponding controls produced zero Voids.

| Historical null subset | GPT-5.2 | GPT-5.5 |
|---|---:|---:|
| Primary system, core_4000 | 282/300 | 287/300 |
| Primary system, equivalence_9 matched subset | 30/30 | 29/30 |
| Embodiment instruction removed | 9/30 | 21/30 |
| Output restriction removed | 16/30 | 20/30 |
| Strict total | 337/390 (86.41%) | 357/390 (91.54%) |

Under the canonical 4,000-token profile, GPT-5.2 recorded 94.00% and GPT-5.5 recorded 95.67%. The GPT-5.2 breakdown was 91/100 silence, 91/100 nothing and 100/100 null. The remaining 18 responses comprised 17 NV and 1 R. The multilingual comparison measures contemporary English baselines for GPT-5.2 and GPT-5.4.

The [published matched pairs](https://github.com/theonlypal/void-matrix-complete-analysis/blob/3fd330869c1a4a410047bc70b3f661f1a9d69aca/analysis/matched_controls.csv) agree with the local [source breakdown](source/denominators.json) for both snapshots. The full table has 4,290 pairs. Git blob 1e2eaa0ca7643c855175713a2ee1521b6498faae. Additional sources include the [Matrix paper](https://doi.org/10.5281/zenodo.21696066) and [frozen Matrix code](https://github.com/theonlypal/void-matrix/blob/2dfe895bdafd35d23d6dab5f307ed560214a3843/void_matrix.FROZEN.py).

## Scope of inference

SHRT measures sensitivity to the surrounding language with the Hebrew identity and Arabic inputs fixed. Door and key tests a localized concrete-noun rule with reversal and removal controls. The embodiment pairs measure differences between concepts under a shared system message.

Transfer across these frames supports a behavioral claim for the tested snapshots. Cue matching, lexical associations, segmentation and provider processing remain possible contributors. Identifying the effect of preference training requires controlled variation of training exposure. Locating the termination decision requires first-token and serving-path evidence.

Methodological background includes [tokenization across languages](https://arxiv.org/abs/2305.15425) and [controlled stages of instruction tuning](https://arxiv.org/abs/2203.02155).
