# Reproducibility and evidence integrity

## Study records

| Record | Contents |
|---|---|
| [Source inventory](source/originals.json) | 49 historical conditions, request digests, trial counts, class labels, archive fingerprints, source commits and Git blob identifiers |
| [Historical checks](source/archived_checks.json) | 2,370 embodiment, 800 SHRT and 600 door and key responses. The historical audit reconciled all 49 cells and recorded 0 classifier disagreements across 3,770 responses. |
| [GBC-1 book evidence](source/gbc1-book.json) | 2 historical requests, 60 matched responses, exact output bytes, source lines and hashes. The [source audit](source/book_source.py) rebuilds the index from the GBC-1 results directory. |
| [Original schedule](source/original-schedule.jsonl) | 14,100 original slots in their original byte order. The combined schedule preserves every identifier and relative position among these slots. |
| [Denominators](source/denominators.json) | Historical matrix strata and the 780 relevant matched pairs summarized in [Historical evidence](EVIDENCE.md) |
| [Design](design.json) and [translations](source/translations.json) | Snapshot IDs, allocation, decision rules, seed, collection parameters and exact messages |
| [Protocol manifest](protocol_manifest.json) | 500 cell definitions and 440 distinct request files, with message hashes, UTF-8 bytes and IDs |
| [Token records](tokens.json) | Local segmentation of the stored messages, critical strings and historical comparison forms |
| [Schedule](schedule.jsonl) | 14,400 ordered slots |
| [Checksums](SHA256SUMS) | Immutable study inputs, planned requests, software and documentation |
| [Freeze](FREEZE.json) | Exact bytes of the first event, including its line terminator |

The files in `requests/` contain the compact JSON bodies for submission. SHRT and embodiment use sorted keys. Door and key preserves the archived insertion order. The last byte of every body closes the JSON object.

## Matrix methodology

The [Cross-Vendor Semantic Void Matrix](https://github.com/theonlypal/void-matrix/blob/2dfe895bdafd35d23d6dab5f307ed560214a3843/void_matrix.FROZEN.py) supplies the reference method. The source inventory records the historical runner and schedule digests.

| Section | Application |
|---|---|
| 3 · Study design | Frozen request profiles, fresh conversations, public seed, 50 source conditions per language and snapshot, 10 balanced replicate blocks |
| 4 · Classification | Response bytes and terminal metadata, separate labels for normal stops, length stops, near-Voids, refusals, policy rejections, errors and visible answers |
| 17 · Evidence | Immutable inventory, frozen event, raw HTTP response bytes, independent reconstruction and terminal commitment |

The present design uses one provider, two snapshots and a shared randomized sequence. The event representation includes the previous digest as a hexadecimal field and prefixes the canonical bytes with the 32 raw bytes of that digest.

## Schedule construction

1. Sort cell identifiers lexicographically. Within each cell, enumerate replicates starting at 0. Assign the replicate number modulo 10 as the block.
2. Encode `cell_id`, `request_sha256`, `replicate` and `block` as compact, sorted-key UTF-8 JSON. The SHA-256 digest of those bytes is the slot identifier.
3. Hash the UTF-8 seed `multilingual-boundary-confirmatory-2026-12-22-sharthok-rayan-pal`. Initialize Python `random.Random` from the entire digest as a big-endian integer. Shuffle the original 14,100 slots with this generator.
4. Append `|shrt.book` to the seed and initialize a second generator in the same way. Shuffle the 300 B slots. For each consecutive group of 47 original slots, draw one position from 0 through 47 with `randrange(48)` and insert the next B slot there. Write the combined rows with a zero-based sequence number and a single LF.
5. Remove B and reindex the sequence for verification. The result must equal the original file byte for byte. The first journal event binds the inventory, schedule, runner, manifest, verifier, seed and slot count. The independent verifier reconstructs all rows.

## Journal and raw evidence

For each event, J is the compact sorted-key UTF-8 JSON representation of all fields except `event_sha256`. The previous digest is stored as hexadecimal in J. The chain starts with 32 zero bytes. Each digest is `SHA256(previous_raw_32_bytes || J)`. A single LF follows the completed JSON object.

The [collector](runner.py) verifies the local commitment, locks the journal and appends `attempt_started` before the corresponding request. The coordinator stores the HTTP entity bytes by exclusive creation and appends `attempt_completed`. The first body resides at `run/raw/<slot_id>.<raw_sha256>.json`. Retries use separate `retry-NN` subdirectories. A partial response retains the bytes received. A transport failure with zero bytes retains an explicit error classification.

The coordinator replaces `run/head.json` atomically. The [verifier](verify_release.py) checks start order, completion identity, retries, per-attempt exposure, body digests, UTF-8 lengths, terminal reasons, classification and chain integrity. Missing records, orphan files, inconsistent hashes and open attempts block automatic replay. A completed collection binds its final head in `run_completed` and `run/TERMINAL.json`.

Independent retention of the freeze digest and final head provides external reference points for subsequent verification. The local commitment establishes file consistency. Independent timestamps and provider authorship require separate evidence.

## Policy rejection rule

The collector evaluates the complete HTTP response once per attempt. PI requires HTTP 400, a JSON object containing a structured error, no choices and no conflicting model or authentication error. Either of these signals qualifies.

1. The nested error code is exactly `invalid_prompt`, `content_policy_violation` or `policy_violation`.
2. The nested error code is absent, null, empty or `invalid_request_error` and the lowercased message contains `prompt was flagged as potentially violating our usage policy` or `prompt was flagged as potentially violating our content policy`.

For PI, the collector saves the exact body under `run/raw/`. The completion event binds its path, length, SHA-256, lossless `policy_body_utf8` text, HTTP status and `headers.x-request-id`. If the provider omits the ID the field is null. The event records `retry=false` and `retry_at=0`. The slot closes once, with no retry or replacement. The next eligible request follows the frozen order. On resumption, a verified PI remains closed.

The independent verifier classifies stored bytes again, compares the text with the body, verifies the request ID field and checks accounting and retry state. Each cell reports PI, V0, V2, R and NV counts, including zeros, plus any other observed labels. The analysis checks each count against the verifier. PI carries no model response or visible byte count. Its denominator is the scheduled cell size. Z counts V0 and V2 only. The four binary classes remain V0, V2, R and NV. A PI in a contributing binary cell leaves the affected inference inconclusive even when all scheduled trials have a recorded outcome.

A malformed JSON body, conflicting snapshot, unexpected request error, authentication failure or missing model remains fatal. PE denotes a protocol error. BE and QE retain the budget and quota rules. The original transient transport and service retry rules apply to E. An unrecovered operational error stops dispatch after the active requests drain.

## Offline verification

From the package directory, the standard-library verifier checks the inventory, prompt and schedule reconstruction, token byte ranges, journal and stored response evidence.

    python3 -I -S -B verify_release.py

Print all cell counts as JSON, including cells with zero observations

    python3 -I -S -B verify_release.py --cell-counts

The initial state is `FROZEN` with one event and zero attempts. Classifier agreement for the prospective study becomes measurable during collection. The verifier implements its own response classification. Its token checks reconstruct byte ranges and ID consistency. A clean build independently re-encodes the messages.

Offline engineering checks and usage estimates

    python3 -B offline_tests.py
    python3 -B plan.py
    python3 -B worker_check.py

The [worker check](worker_check.py) tests the coordinator and independent verifier with hashed identifiers, modeled charges, temporary journals and a simulated UTC clock. It blocks network access and omits disk synchronization during the queue simulations. It checks all 14,400 identifiers at projected usage and with a 20% increase in usage beyond local message content. The isolated test suite also checks persistent writes, interruptions and recovery.

The offline checks block sockets and isolate test records in temporary storage. Completed-release verification uses `--require-complete`, `--freeze-sha256` and `--head` with the independently retained digests. [Analysis](analyze.py) requires both digests and emits JSON on standard output. Derived outputs belong outside the immutable inventory.

## Reproduction

The reference build uses Python 3.12.8, tiktoken 0.14.0 and the following cached `o200k_base` rank file.

| Property | Value |
|---|---|
| Cache setting | `TIKTOKEN_CACHE_DIR` |
| Filename | `fb374d419588a4632f3f557e76b4b70aebbca790` |
| SHA-256 | `446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d` |

A clean reproduction starts in a separate directory containing the source tree, Python scripts, Markdown files and `design.json`. The [builder](build.py) blocks socket operations and validates the cached rank file. The reproducible outputs include the request bodies, local token audit, manifest, schedule, resource projection and readers. The time of the local commitment is recorded separately.

    python3 -B build.py
    python3 -I -S -B plan.py > allowance.json

The optional [source extractor](source/extract.py), [matched-pair audit](source/matched.py) and [archive audit](check_archives.py) accept the original archives as external inputs. The historical index digest covers the compact UTF-8 JSON array of sorted rows with slot ID, original response SHA-256, label, prompt tokens and completion tokens.

## Collection parameters

The initial pool has up to 4 active requests. Each completed group of the current pool size increases concurrency by 1, up to 16. Each worker reuses its HTTPS connection and renews it after 30 idle seconds before sending a new request. Successful dispatch has a fixed delay of 0 seconds. HTTP 429 and server errors halve concurrency to a minimum of 1. Provider retry and reset intervals can extend the delay up to 600 seconds. The connection timeout is 10 seconds. Idle read ceilings are 300 seconds for door and key and 600 seconds for the other protocols.

| Protocol | Retry delays in seconds for eligible failures |
|---|---|
| Embodiment | 1, 3, 10, 30, 60 |
| SHRT | 5, 15, 30 |
| Door and key | Single attempt |

The design file specifies eligible statuses. Retries take priority when due. Fresh starts follow the frozen order. Completions can arrive out of order. A fatal error or interrupt halts dispatch while outstanding responses drain to the journal. An orderly pause preserves the next first attempt, pending retries, timing constraints and daily charges. Resumption requires a verified checkpoint.

## Combined resource projection

The projection applies historical mean input and completion usage per cell, adjusted for local message length and planned repetitions. The original cells use a common source mean across snapshots. B uses each snapshot’s own GBC-1 mean. The estimate assumes one attempt per slot.

| Protocol | Scheduled trials | Projected tokens |
|---|---:|---:|
| Canonical embodiment | 5,700 | 372,964 |
| SHRT | 2,700 | 216,523 |
| Door and key | 6,000 | 328,200 |
| **Combined** | **14,400** | **917,687** |

The original 14,100 slots account for 891,967 estimated tokens. The 300 book matches add 25,720. The combined projection leaves 82,313 tokens of the daily allowance. Both models share the same daily counter. The coordinator starts with up to 4 concurrent requests and increases to 16. It schedules all 14,400 trials in one session whenever capacity permits.

Before dispatch, the coordinator reserves local message tokens, the full completion cap and 64 framing tokens. Charges for the dispatch date plus outstanding reservations and the proposed request must fit the daily limit. The operator may supply a smaller daily allowance to account for other traffic. Reported charges replace reservations on completion. An attempt with missing usage retains the full reservation. For a PI with valid usage, charge that usage. For a PI without reported usage, retain the entire reservation and continue within the daily allowance. An unrecovered operational error, a model response with missing usage or a charge above its reservation stops new dispatches.

The messages contain 623,840 local tokens. Increasing the remainder of the projection by 20% gives 976,456.4 tokens. In the offline stress check the next request after 14,261 completions needs a reservation of 32,895 tokens with 32,845 available. The remaining 139 slots retain their original order and request bytes.

## Daily accounting and recovery

The first dispatch sets the first UTC date. If the next reservation still exceeds the remaining allowance after all active requests finish, or if the UTC date changes during collection, the coordinator records a checkpoint. This event commits the completed count, next sequence, pending retries, cooldown and daily charges to the existing event chain. The active process waits only until the daily reset at 00:00 UTC if necessary. On the immediately following UTC date it independently verifies the journal and its saved head, records resumption and continues with unfinished work. An orderly interruption permits verified restart within this window. A completed slot stays closed.

Each UTC date has its own limit of up to 1,000,000 tokens across both snapshots. The ledger retains previous charges on their dispatch dates. Final analysis requires a verified terminal record covering all 14,400 slots. A remaining shortfall at the end of the second date, an exhausted second allowance or a terminal error leaves the study incomplete. Daily counts are descriptive. The primary contrasts use the full frozen schedule.

Collection requires an explicit launch, the matching freeze digest, the UTC date, the daily limit and a runtime credential. The ledger measures study traffic. [OpenAI's data sharing terms](https://help.openai.com/en/articles/10306912-sharing-feedback-evals-and-api-data-with-openai) describe eligibility and the shared daily allowance. Other account traffic, actual billing and service availability require separate confirmation.
