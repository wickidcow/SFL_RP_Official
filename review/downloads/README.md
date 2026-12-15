# v84 Bedrock armor test download

This directory provides a direct download of the exact candidate already verified by [official staging run 49460754253](https://github.com/wickidcow/SFL_RP_Official/actions/runs/49460754253). It is a client-test candidate, not a published Slimefun Legacy release. The independent publication approval remains pending.

- File: `SlimefunLegacyRP_Geyser-v84-Armor-Fix.zip`
- Size: 1,284,070 bytes
- SHA-256: `80f09d20715f925e82c0c23d0a19dee484aa1df2b66dc4e4edc24796895a1e69`
- Embedded pack: `SlimefunBedrockRP_1.0.11.mcpack`
- Embedded pack SHA-256: `98d5aad27023c74789cbc233cb80925ca141cbf8b5f54617473d434a5976735f`

The filename is descriptive; the ZIP bytes are identical to the canonical `SlimefunLegacyRP_Geyser.zip` in that successful source artifact. All 2,607 original mapping rows are preserved. The candidate adds 127 explicit armor and gear routes, including all 36 Supreme pieces. The pinned Geyser 2.12.2 build 1333 reader accepted all 2,734 definitions with zero threshold-selection mismatches; no connected Bedrock client was involved in that check.

## Install on the test server

Back up the Geyser folder, then follow the ZIP's README. Replace both the supplied Slimefun custom mappings and pack. Keep only this Slimefun pack generation active; move older Slimefun pack copies outside Geyser's active packs directory. Preserve unrelated or shared mappings. Fully restart Geyser and accept the pack again on Bedrock.

The rendering correction does not require Doctor or changes to inventories, shops, databases or item IDs.

## Small first client check

Check these in the guide or inventory after the restart:

| Item ID | Carrier | Expected inventory icon |
| --- | --- | --- |
| `SUPREME_TITANIUM_CHESTPLATE` | Diamond chestplate | Its Supreme chestplate artwork |
| `SUPREME_CHESTPLATE_SUPREME` | Netherite chestplate | Highest-tier Supreme chestplate, static first frame |
| `ALUMINUM_CHESTPLATE` | Iron chestplate | Aluminum chestplate |
| `COPPER_CHESTPLATE` | Leather chestplate | Copper chestplate |

Also check an existing Villager Data Card as an unchanged control. Record the Bedrock client version, Geyser version/build, server build and which icons appeared. A screenshot of these items is useful; omit player or server-private information.

This check concerns inventory/guide icons. Worn armor, dye/tint, trims and animation parity are not established by the static mapping tests.
