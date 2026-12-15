# v84 owner-directed Bedrock visual follow-up

On **December 14, 2026 Eastern**, the project owner responded to the request
to test the repaired Bedrock armor icons:

> keep working on just pushing v84 release. keep this moving forward... can always come back to it

This directs the project to continue the v4.1.84 release and defer the requested
Bedrock client visual check. It supersedes the earlier requirement to wait for
that client result before publishing the optional pack. It does not report a
successful client test.

## Exact scope

The request identified the armor test ZIP directly, along with its mappings
and embedded `SlimefunBedrockRP_1.0.11.mcpack`. The test candidate has:

| Input | SHA-256 |
| --- | --- |
| Geyser staging ZIP, 1,284,070 bytes | `80f09d20715f925e82c0c23d0a19dee484aa1df2b66dc4e4edc24796895a1e69` |
| Embedded 1.0.11 mcpack | `98d5aad27023c74789cbc233cb80925ca141cbf8b5f54617473d434a5976735f` |
| Unchanged Java ZIP | `c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21` |
| Unchanged model map | `b7f8a5c3fc7ff2d1f377c84c4d7792301fbc0dde313dc28da0a93abcdf01972c` |

The final metadata-only companion may have a new outer ZIP digest. Its complete
embedded mcpack, mapping files, item IDs, model numbers and icon bytes must stay
identical to this reviewed candidate.

## Release treatment

- Keep the Geyser pack separate and optional in v4.1.84.
- Record Bedrock visual acceptance as **deferred by the owner**, never as a
  verified client result.
- State the actual automated mapping and runtime checks separately from
  connected-client rendering. A standalone loader check does not establish an
  AlbionMC backend session, actual receiving-client behavior or cache order.
- Preserve all source, archive, mapping, artwork, release-identity and
  data-preservation checks. This decision changes no core/addon runtime gate.
- Keep worn-armor, dye/tint, trims and animation limitations explicit. The four
  highest-tier Supreme inventory icons use the original static first frame.

This exception applies to this exact v4.1.84 optional pack and its documented
metadata-only finalization. It does not silently qualify another version or a
later change to the embedded pack, and it does not authorize rewriting shops,
inventories, databases or historical release assets.
