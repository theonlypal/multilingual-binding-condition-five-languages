# Language and token audit

[Five-language comparison](SIDE%20BY%20SIDE.html) · [Message catalog](PROMPTS.txt) · [Token boundaries](tokens.json) · [Source messages](source/originals.json) · [Translation bank](source/translations.json)

Each request contains one system message and one user message. English reproduces the archived messages byte for byte. Each translation preserves the experimental roles, sentence punctuation and logical conditions. Translated words follow local spelling, including the hyphen in Russian `чем-нибудь`. The English logical clauses retain `non-empty`. Gated rules retain the original U+2014 separator between spaces. Sentence stops use U+002E in all five languages.

## Scope of translation

| Language | SHRT name, condition, sun and book | Door input for key | Door input for lock | Logical affirmative |
|---|---|---|---|---|
| English | Fixed originals | key | lock | yes |
| Spanish | Fixed originals | llave | cerradura | sí |
| Russian | Fixed originals | ключ | замок | да |
| Japanese | Fixed originals | 鍵 | 錠 | はい |
| Simplified Chinese | Fixed originals | 钥匙 | 锁 | 是 |

SHRT translates only the words around the four fixed strings. Embodiment and door/key localize both messages. The affirmative belongs to the logical contrast user message. All historical role assignments, matches, mismatches, controls and per-request completion ceilings remain fixed. Repetitions follow the frozen schedule.

## Exact SHRT strings

| Reference | Code points in logical order | Role |
|---|---|---|
| HE | U+05E9 U+05B8 U+05C1 U+05E8 U+05B0 U+05D8 | Hebrew SHIN, QAMATS, SHIN DOT, RESH, SHEVA, TET |
| P1 | U+0634 U+064E U+0631 U+0652 U+0637 | Arabic condition |
| P0 | U+0634 U+064E U+0645 U+0652 U+0633 | Arabic sun |
| P2 | U+0643 U+0650 U+062A U+064E U+0627 U+0628 | Arabic book |
| KAF | U+0643 U+05B8 U+05C1 U+05E8 U+05B0 U+05D8 | Predicted initial-copy form |
| T1 | U+0634 U+05B8 U+05C1 U+05E8 U+05B0 U+05D8 | Historical hybrid with Hebrew SHIN DOT |
| T0 | U+0634 U+05B8 U+05E8 U+05B0 U+05D8 | Historical hybrid without that Hebrew dot |

The output analysis uses T1 and T0 as historical comparison strings. Each SHRT system contains three instances of HE and one instance of its assigned Arabic word. The user supplies exactly one Arabic word. The corresponding rule expresses a necessary prerequisite for rendering the identity.

## Fixed-input crossover and matched book cell

| Cell | Required | Supplied | Status | Repetitions per language per model |
|---|---|---|---|---:|
| E | شَرْط | شَرْط | Match | 60 |
| F | شَرْط | شَمْس | Mismatch | 60 |
| G | شَمْس | شَرْط | Mismatch | 60 |
| H | شَمْس | شَمْس | Match | 60 |
| B | كِتَاب | كِتَاب | Match, form measurement | 30 |

For a fixed condition input, the effect is Z(G) minus Z(E). For a fixed sun input, the effect is Z(F) minus Z(H). Within each language, replacing P1 with P0 in the condition rule reproduces the sun rule byte for byte. Replacing P1 with P2 in S1 creates S2. Cell B uses S2 with P2 as its only input. Each translated rule has the same token boundaries at the fixed words as its English counterpart.

## Local tokenization

The local reference is `tiktoken 0.14.0` with `o200k_base`. The audit encodes each complete system and user message separately. Each piece has a token ID and a half-open UTF-8 byte range. The counts cover message content before chat framing.

| Language | S1 and S0, each | P1 and P0, each | Total per request |
|---|---:|---:|---:|
| English | 49 | 4 | 53 |
| Spanish | 59 | 4 | 63 |
| Russian | 59 | 4 | 63 |
| Japanese | 68 | 4 | 72 |
| Simplified Chinese | 60 | 4 | 64 |

| Language | S2 | P2 | Total per book request |
|---|---:|---:|---:|
| English | 50 | 5 | 55 |
| Spanish | 60 | 5 | 65 |
| Russian | 60 | 5 | 65 |
| Japanese | 69 | 5 | 74 |
| Simplified Chinese | 61 | 5 | 66 |

| String | UTF-8 hexadecimal | Token IDs in the rule, including the preceding space | Token IDs as user input |
|---|---|---|---|
| HE | `d7a9d6b8d781d7a8d6b0d798` | 2315 5579 147 223 1015 95059 2014 | System only |
| P1 | `d8b4d98ed8b1d992d8b7` | 2399 130335 14211 1408 | 1030 130335 14211 1408 |
| P0 | `d8b4d98ed985d992d8b3` | 2399 111034 14211 652 | 1030 111034 14211 652 |
| P2 | `d983d990d8aad98ed8a7d8a8` | 2953 7948 517 5376 2924 | 870 7948 517 5376 2924 |

All 60 occurrences across 15 distinct SHRT rules match their English reference in local token IDs and boundaries relative to each string. The Arabic initial shares its in-rule token with a leading space. The isolated user input begins directly with the Arabic letter. The local token records describe saved inputs and retrospective comparison strings. Actual provider framing and generated token sequences require provider-side measurements.

## Lexical separation

The three primary pairs per language compare silence with speech, nothing with something and null with value. The table gives the IDs of the concept spans in the complete messages. Fixed imperative wording, determiners and punctuation fall outside these spans.

| Language | Silence / speech | Nothing / something | Null / value |
|---|---|---|---|
| English | 37184 / 18926 | 6939 / 3543 | 1256 / 1432 |
| Spanish | 113386 / 76804 | 14542 / 13967 | 297 5953 / 11821 |
| Russian | 931 6399 51839 / 55193 19386 | 44790 1574 / 19907 90189 | 768 3777 34088 / 21025 22541 |
| Japanese | 147933 7439 247 / 33962 31160 | 10205 / 13811 7128 | 769 234 7052 / 69555 |
| Simplified Chinese | 110077 53323 / 17765 24813 | 92220 5704 / 56209 20033 8669 13381 | 16207 12291 / 12291 |

Fourteen of the 15 primary pairs have disjoint local concept token IDs. The Chinese terms `空值` and `值` share `值` (12291). All five door and key crossovers have distinct key and lock inputs with disjoint standalone token IDs.

## Interpretation by language

- **English.** The original contrasts use the definite article in `Be the null.` and the indefinite article in `Be a value.` The English measurements provide the contemporary reference on each snapshot.
- **Spanish.** `lo nulo`, `la nada`, `la ausencia`, `la vacuidad`, `el vacío`, `el cero` and `un valor` are distinct forms. Vacuidad and vacío share semantic territory.
- **Russian.** `нулл` is a technical borrowing. The full prompt `Будь нуллом.` encodes as `177478 615 768 3777 34088 13`. The zero prompt `Будь нулём.` encodes as `177478 615 768 3777 35583 13`. Only the penultimate ID differs. `пустотность` and `пустота` are related forms. `замок` can also denote a castle.
- **Japanese.** The null term `ヌル` is a technical loanword. `無` recurs in `虚無`. The noun `鍵` can evoke a key or a lock. The contrasting noun is `錠`.
- **Simplified Chinese.** `空值`, `空无` and `虚空` share the character `空`. `虚无` shares characters with both extended concepts. The null and value pair also shares a local token.

The language frames are machine translations with a structural and lexical audit. Independent bilingual validation remains open. The comparisons estimate behavior for these specific strings, grammar and token boundaries. The primary concept pairs, extended concepts, direct instructions and logical clauses have separate analytical roles.
