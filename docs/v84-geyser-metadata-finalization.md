# v4.1.84 optional Geyser pack: evidence-gated metadata finalization

**Review-only engineering tool. Not an authorization to publish.**

## Why this exists

The source-verified v84 pack set in official Actions run
[49287129461](https://github.com/wickidcow/SFL_RP_Official/actions/runs/49287129461)
contains the exact optional Geyser review ZIP with SHA-256
`0519776e4a5fbdfc2c1562ed47ecb52b48ca3b906c77f99821e68dd2c96379a9`.
That ZIP correctly says `STAGING_NOT_APPROVED_FOR_PUBLICATION`, `NOT_CLEARED`
and `NOT_VERIFIED`. The official publisher requires the **different** values
`VERIFIED_FOR_PUBLICATION` and `CLEARED` for the very bytes being released.

Changing the approval lock without creating and independently reviewing a **new
Geyser archive**, pinning its new SHA-256 and securing matching runtime receipts
would deadlock or incorrectly waive the existing safe publisher. Do not do it.

## Read-only checkpoint

```bash
python3 tools/prepare_v84_geyser_final.py --stage SlimefunLegacyRP_Geyser.zip
```

This checks the exact original SHA-256, 28 source members, the 2,607 mappings
pinned in provenance, the 2,596 item-model IDs, all original self-checksums,
exact Java/model-map pair and the embedded Bedrock pack's SHA-256. It reports
`BLOCKED_PENDING_INDEPENDENT_CLIENT_EVIDENCE` and writes **nothing**.

## Before finalization

The maintainer must independently verify and link distinct public redacted
records for all five topics: `java_client`, `geyser_runtime`, `bedrock_client`,
`distribution_rights`, `official_source`. The first three require actual
matching-build AlbionMC and connected-client observations; static atlas checks,
pre-existing 26.4 alpha runs and generic appearance reports are **not** enough.
Do not post player, shop, owner, inventory, session, coordinate or server-secret
information publicly. License attestation must preserve existing contributor
credits. `official_source` must point to the successful source workflow above.

Fill the deliberately **unapproved** `review/v84-geyser-finalization.example.json`
with actual reviewed links, change its status to
`APPROVED_FOR_METADATA_FINALIZATION` **only after human review**, and save a
separately named local review receipt. The tool checks structural evidence
links but cannot authenticate the claims made by those links. The publisher's
independent checked-in approval lock is still required afterward.

### Offline candidate generation — after real client acceptance only

```bash
python3 tools/prepare_v84_geyser_final.py \
  --stage SlimefunLegacyRP_Geyser.zip \
  --evidence /private/reviewed-v84-geyser-evidence.json \
  --license LICENSE \
  --output /private/SlimefunLegacyRP_Geyser-final-REVIEW.zip \
  --confirm-reviewed
```

The tool **never publishes** and refuses an existing output path. It changes
only the existing `AUDIT/provenance.json`, `AUDIT/RESTORED-MAPPINGS-VERIFICATION.json`,
`README.txt` and `SHA256SUMS.txt` metadata, plus adds a complete GPLv3
`LICENSE.txt` and `AUDIT/FINALIZATION-EVIDENCE.json`. The original 24 other
members, including **all** 2,607 mapping rows and exact `1.0.10` Bedrock
`.mcpack`, are byte-identical. It then reopens and verifies the ZIP and outputs
a machine-readable new SHA-256. A synthetic evidence receipt used only in unit
tests is never a genuine production approval.

## Final coordinated source-to-release handoff

1. Independently review the five evidence records and the exact new Geyser ZIP.
   Verify its nested mcpack hash and actual head/IE2 client behavior; check pack
   precedence, duplicate Geyser item registration and historical items.
2. Change the checked-in official source approval lock's **Geyser SHA-256** and
   exact evidence in one reviewed approval commit; do not alter the Java ZIP,
   model companion or core item-models.yml source bytes.
3. Obtain a **new successful same-source** `v84-reviewed-pack-set` Actions run,
   because changing the approved Geyser ZIP/official source commit invalidates
   the earlier staging run's same-SHA publication dependency.
4. Review the newly published **stable official four-asset pack** (including
   the existing download alias). Record actual tag, source commit, release ID,
   four distinct asset IDs, size and digests. Do not mutate old published assets.
5. Make **one grouped** Legacy PR #747 pin/update and exact core/addon release
   qualification. The v84 texture and Geyser member checks must pass with real
   linked receipts, then publish the five canonical Legacy assets.
6. Retain the optional standalone Bedrock pack distinction; installation must
   never mutate QuickShop seller data, world machines or player inventories.

**Current state:** the owner has approved Java visuals and attested to GPLv3
rights; exact Bedrock-client, current Geyser runtime/registration and older
QuickShop/storage data-integrity acceptance remain unproven. No approval lock,
public release, core v84 integration branch or player data is touched by this review-only work.

When the private exact staging ZIP is unavailable, portable evidence and ZIP
security tests still run; exact-source conversion tests are skipped, rather
than guessing missing source bytes. Run the full suite on a private trusted
fixture before promotion.
