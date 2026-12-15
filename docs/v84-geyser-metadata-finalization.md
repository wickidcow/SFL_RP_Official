# v4.1.84 model guide and optional Geyser pack finalization

**Review-only engineering tool. Not an authorization to publish.**

## Why this exists

The source-verified v84 pack set in official Actions run
[49287129461](https://github.com/wickidcow/SFL_RP_Official/actions/runs/49287129461)
contains the exact optional Geyser review ZIP with SHA-256
`0519776e4a5fbdfc2c1562ed47ecb52b48ca3b906c77f99821e68dd2c96379a9`.
That ZIP correctly says `STAGING_NOT_APPROVED_FOR_PUBLICATION`, `NOT_CLEARED`
and `NOT_VERIFIED`. The official publisher requires the **different** values
`VERIFIED_FOR_PUBLICATION` and `CLEARED` for the very bytes being released.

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

This checks the exact original SHA-256, 28 source members, the 2,607 mappings
pinned in provenance, the 2,596 item-model IDs, all original self-checksums,
exact model ZIP, map, guide footer, Java checksum and embedded Bedrock pack's SHA-256. It reports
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
Other changes cover `AUDIT/RESTORED-MAPPINGS-VERIFICATION.json`,
`README.txt` and `SHA256SUMS.txt`. The tool adds the complete GPLv3 text in
`LICENSE.txt` and a separate `AUDIT/FINALIZATION-EVIDENCE.json`. The other 24
members, including **all** 2,607 mapping rows and exact `1.0.10` Bedrock
`.mcpack`, are byte-identical. The JSON report includes both new SHA-256
digests. A synthetic evidence receipt used only in unit
tests is never a genuine production approval.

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
rights; exact Bedrock-client, current Geyser runtime/registration and older
QuickShop/storage data-integrity acceptance remain unproven. No approval lock,
public release, core v84 integration branch or player data is touched by this review-only work.

## Offline tests

Keep the three original ZIPs in one directory. The full suite checks the
official Java and Geyser validators against both matching and mixed companions.

```bash
export SFL_V84_STAGING_GEYSER=/private/staging/SlimefunLegacyRP_Geyser.zip
python3 -m unittest tools.test_prepare_v84_geyser_final
python3 -O -m unittest tools.test_prepare_v84_geyser_final
```

Without those ZIPs the corresponding tests skip. Run the full suite before promotion.
