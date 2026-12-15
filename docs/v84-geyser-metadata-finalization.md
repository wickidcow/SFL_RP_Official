# v4.1.84 model guide and optional Geyser pack finalization

**Review-only engineering tool. Not an authorization to publish.**

## Why this exists

The current v84 source binder points to commit
[`ae7384f5664d94b5ad023e725defc96ed47f7b56`](https://github.com/wickidcow/SFL_RP_Official/commit/ae7384f5664d94b5ad023e725defc96ed47f7b56)
and official staging run
[49460754253](https://github.com/wickidcow/SFL_RP_Official/actions/runs/49460754253).
The source ZIP adds 127 confirmed armor inventory/guide routes: 36 Supreme
and 91 other source-backed registrations. It preserves all 2,607 preceding
mapping rows and their icon bytes. Finalization is bound to these exact inputs:

| Input | SHA-256 |
| --- | --- |
| Geyser staging ZIP, 1,284,070 bytes | `80f09d20715f925e82c0c23d0a19dee484aa1df2b66dc4e4edc24796895a1e69` |
| Nested `SlimefunBedrockRP_1.0.11.mcpack` | `98d5aad27023c74789cbc233cb80925ca141cbf8b5f54617473d434a5976735f` |
| Java ZIP | `c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21` |
| Model companion ZIP | `fbae515996690d991e703ba0d52a31b2d642d7b653fe7b59fbec6c523b95dbe4` |
| `item-models.yml` | `b7f8a5c3fc7ff2d1f377c84c4d7792301fbc0dde313dc28da0a93abcdf01972c` |

Confirm the named run completed successfully for the pinned commit before
using its source evidence. This binder does not itself establish run success
or client acceptance. The ZIP correctly says
`STAGING_NOT_APPROVED_FOR_PUBLICATION`, `NOT_CLEARED` and `NOT_VERIFIED`.
The official publisher requires current provenance and armor-audit acceptance
to agree on `VERIFIED_FOR_PUBLICATION`, cleared distribution rights and all
three verified client/runtime fields. The current audit must also explicitly
allow publication and identify the exact nested pack and model map.

The model companion still ends its guide with a pending qualification notice.
Legacy checks that guide before release. Updating the footer changes the model
ZIP digest even though the YAML is identical. Both the official pack validator
and Legacy require this digest in Geyser provenance. Review the two new ZIPs
together. Mixing an old and a new companion fails verification in either order.

## Read-only checkpoint

```bash
python3 tools/prepare_v84_geyser_final.py --stage SlimefunLegacyRP_Geyser.zip \
  --models SlimefunRP-item-models-yml.zip
```

This checks the exact original SHA-256, 30 source members, the 2,734 mappings
and 3,178 atlas entries pinned in provenance, the 127-route current armor audit,
the 2,596 item-model IDs, all original self-checksums, exact model ZIP, map,
guide footer, Java checksum and embedded Bedrock pack's SHA-256. It also pins
the historical 1.0.10 restoration audit's original bytes. It reports
`BLOCKED_PENDING_INDEPENDENT_CLIENT_EVIDENCE` and writes **nothing**.

## Before finalization

The maintainer must independently verify and link distinct public redacted
records for all five topics: `java_client`, `geyser_runtime`, `bedrock_client`,
`distribution_rights`, `official_source`. The first three require actual
matching-build AlbionMC and connected-client observations; static atlas checks,
pre-existing 26.4 alpha runs and generic appearance reports are **not** enough.
Record the exact server/client versions, core and Geyser JAR SHA-256 values,
relevant addon JAR fingerprints and tested pack digests in those native records.
The offline tool validates link structure; the maintainer must check that the
linked runtime fingerprints match the candidate being released.
Do not post player, shop, owner, inventory, session, coordinate or server-secret
information publicly. License attestation must preserve existing contributor
credits. `official_source` must point to the successful source workflow above.

Use a private copy of `review/v84-geyser-finalization.example.json`. Record five
distinct, shareable GitHub links under the wickidcow account without fragments
or query strings. Leave the original source hashes and staging run intact.
The tool checks URL structure. A maintainer must verify the linked observations.

**Keep the status pending until a maintainer has confirmed both the operator
guide's v4.1.84 qualification and the Geyser metadata.** Only then set the
private receipt's status to `APPROVED_FOR_JOINT_METADATA_FINALIZATION`. Earlier
Geyser-only receipts cannot authorize the guide change. The publisher still
requires its own independent checked-in approval lock.

### Offline candidate generation — after real client acceptance only

```bash
python3 tools/prepare_v84_geyser_final.py \
  --stage SlimefunLegacyRP_Geyser.zip \
  --models SlimefunRP-item-models-yml.zip \
  --evidence /private/reviewed-v84-geyser-evidence.json \
  --license LICENSE \
  --output /private/v84-companion-review \
  --confirm-reviewed
```

The tool writes both canonical ZIPs into one new directory after verifying
both outputs. It refuses an existing path. In the model ZIP, only the final
status line in `README.txt` changes. The YAML and checksum list stay identical.
In the Geyser ZIP the new model digest goes into `AUDIT/provenance.json`.
Other changes cover only the six current acceptance fields in
`AUDIT/ARMOR-ICON-VERIFICATION.json`, `README.txt` and `SHA256SUMS.txt`.
The tool adds the complete GPLv3 text in `LICENSE.txt` and a separate
`AUDIT/FINALIZATION-EVIDENCE.json`, producing **32 members**. The other 26
members, including **all** 2,734 mapping rows and the exact `1.0.11` Bedrock
`.mcpack`, are byte-identical. Within the current armor audit, all icon,
registration, source, range-selection and static-limit observations remain
unchanged. The JSON report includes both new SHA-256 digests. A synthetic
evidence receipt used only in unit tests is never a genuine production approval.

### Historical evidence remains historical

`AUDIT/RESTORED-MAPPINGS-VERIFICATION.json` describes the earlier `1.0.10`
restoration, including its then-pending client and rights fields. Its SHA-256
remains `5f8429007f4c7ab0d6b658b06a67126f73d06100ecb0885e557d37fac25b3e6e`.
Finalization must not relabel that historical review as accepted for `1.0.11`.
The current armor audit's six acceptance fields describe the successor's later
acceptance, and its preserved static limits describe what the original source
review established. The separate finalization receipt records the later
observations. The publisher refuses pending current armor acceptance even if
provenance and a separate approval lock have been marked approved.

This change covers inventory/guide icon routing. It does not establish
worn-armor, dye/tint, trim or animated-icon parity. Four highest-tier Supreme
icons use static frame zero. The audited control roster covers 277 native
armor registrations, five additional maintained source registrations and one
separately identified advisory Bump registration; it is not a complete
45-addon native armor census. Existing mapped numbers and known registered
controls are preserved. Geyser legacy custom-model-data entries remain minimum
thresholds, so unknown higher values in gaps can inherit an earlier mapping.
See [the armor repair audit](v84-armor-icon-repair.md) for exact scope and
limitations.

## Final coordinated source-to-release handoff

1. Independently review the five evidence records and both exact new ZIPs.
   Verify the model guide, nested mcpack hash and actual head/IE2 client behavior. Check pack
   precedence, duplicate Geyser item registration and historical items.
2. Update the checked-in official source approval lock's **models and Geyser SHA-256**
   values and exact evidence together in one reviewed approval commit. Upload
   those two final companion Git blobs and update their object IDs, sizes and
   digests in `review/v84-pack-blob-ingress.json` in the same commit. Preserve
   the original Java chunk descriptors, Java ZIP and core `item-models.yml` bytes.
3. Obtain a **new successful same-source** `v84-reviewed-pack-set` Actions run,
   containing the original Java ZIP, both reviewed companions and the matching
   `review-evidence.json`. The original chunked staging job accepts only the
   checked-in lock. When pending, it emits only the three original ZIPs. When
   explicitly approved, it also copies the exact five evidence links from that
   lock and runs the independent publication verifier before uploading. The
   job remains read-only and cannot publish. Preserve the existing 14 Java
   chunks; the complete Java Git object is not present in the source repository.
4. Review the newly published **stable official four-asset pack** (including
   the existing download alias). Record actual tag, source commit, release ID,
   four distinct asset IDs, size and digests. Do not mutate old published assets.
5. Make **one grouped** Legacy PR #747 pin/update and exact core/addon release
   qualification. The v84 texture and Geyser member checks must pass with real
   linked receipts, then publish the five canonical Legacy assets.
6. Keep the standalone Bedrock pack optional. Installation must leave QuickShop
   seller data, world machines and player inventories untouched.

**Current state:** the owner has approved Java visuals and attested to GPLv3
rights; the checked-in finalization example still says `PENDING_REVIEW` and
leaves all four client/runtime/rights receipt links empty. The official source
link identifies the pinned staging run only. Exact Bedrock-client, current
connected Geyser runtime and older QuickShop/storage data-integrity acceptance
remain required before a real finalization receipt. An offline native mapping
reader result is source evidence, not a connected-client observation. This
tool does not create an approval lock, public release or core integration
commit, and does not modify player data.

## Offline tests

Keep the three original ZIPs in one directory. The full suite checks the
official Java and Geyser validators against both matching and mixed companions.

```bash
export SFL_V84_STAGING_GEYSER=/private/staging/SlimefunLegacyRP_Geyser.zip
export SFL_V84_PRIVATE_PACK_DIR=/private/staging
export SFL_V84_PRIVATE_MANIFEST="$PWD/review/v84-pack-blob-ingress.json"
export SFL_V84_PRIVATE_LOCK="$PWD/.github/v84-release-approval.json"
python3 -m unittest tools.test_prepare_v84_geyser_final \
  tools.test_assemble_v84_reviewed_pack_blobs tools.test_verify_v84_source_set
python3 -O -m unittest tools.test_prepare_v84_geyser_final \
  tools.test_assemble_v84_reviewed_pack_blobs tools.test_verify_v84_source_set
```

Without those ZIPs the corresponding tests skip. Synthetic approved receipts
and locks exist only in memory or temporary test directories; the checked-in
example and lock remain pending. Tests verify historical audit preservation,
current pending-acceptance refusal, exact nested bytes, 32 output members,
matching/mixed companion handling and the independent publication gate in both
normal and optimized Python. An optional stale historical model companion
test reports a skip when that earlier private fixture is unavailable. Run the
full suite before promotion and record any such fixture limitation.
