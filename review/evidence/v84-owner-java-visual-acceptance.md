# v84 owner-reported Java visual acceptance

The project owner accepted the resource pack as displaying correctly after
AlbionMC testing in the v4.1.84 development conversation on **December 13, 2026
at 11:26:10 p.m. Eastern** (2026-12-14 04:26:10 UTC). This preserves the
acceptance already given; another release-permission request is unnecessary.

The Java ZIP currently staged for the coordinated release is unchanged:

| Input | SHA-256 |
| --- | --- |
| `SlimefunLegacyRPv2.zip` | `c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21` |
| Canonical `item-models.yml` | `b7f8a5c3fc7ff2d1f377c84c4d7792301fbc0dde313dc28da0a93abcdf01972c` |

[Official staging run 49460754253](https://github.com/wickidcow/SFL_RP_Official/actions/runs/49460754253)
independently establishes the current source artifact's identity. The later
Bedrock 1.0.11 armor correction changes neither of the inputs above.

## Observation limits

The recovered owner report does not record the client's precise version, the
served ZIP digest, or whether the observed pack was isolated or combined with
AlbionMC's other assets. The hashes above identify the current release inputs;
they must not be presented as a hash captured from that receiving client.

The owner report is visual acceptance at its stated scope. It is not a new
Bedrock 1.0.11 test, a Forge-client crash test, or a transaction/data-integrity
test for historical shops. Any stronger matching-build claim still needs its
own actual observation. The independent approval lock and current runtime/client
fields are not changed by recording this prior acceptance.
