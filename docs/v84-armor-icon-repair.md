# v84 armor inventory icon repair

This is a static staging repair for the reported Bedrock chestpieces that look
like data cards. It does not establish live Bedrock rendering, pack admission,
distribution rights or release approval.

## Reproduced defect

The exact preceding v84 archive lacks the nine Supreme chestplate carrier/CMD
pairs, although their Java models and artwork exist. Its plain legacy Geyser
rules select the greatest qualifying lower threshold. On diamond/netherite
chestplates, the preceding threshold is the historical Witch Data Card
`2200672`. Eight registered iron chestplates from ExtraGear instead select the
historical Villager Data Card `2200671`: Aluminum, Cobalt, Lead, Magnesium,
Silver, Steel, Tin and Zinc. These reproduce both reported classes of symptom
without assuming which live server generation the reporter installed.

The [pinned Geyser implementation](https://github.com/GeyserMC/Geyser/tree/418025ba1d2e4f73c1019877bd72b442ba37d130)
establishes the rule: `LegacyDefinitionReader` adds a lower-bound predicate,
`GeyserRangeDispatchPredicate` compares `value >= threshold`,
`ItemRegistryPopulator` orders comparable thresholds descending, and
`CustomItemTranslator` takes the first match. Legacy CMD is not exact equality.
The fix uses this existing supported format and does not introduce speculative
upper-bound, negation or scale semantics.

## Confirmed scope

The patch adds **127 explicit carrier/CMD/icon routes**, including 34 chest-slot
routes. It covers all 36 Supreme pieces; complete ExtraGear metal armor sets;
the other core armor, jetpacks, jetboots and goggles in the confirmed census;
Chef's Hat; four SlimeTinker armor guide dummies; and the source-backed advisory
Bump Random Helmet. All canonical item IDs and numeric assignments are unchanged.

The roster is the intersection of actual registrations, exact Java model
routes, available canonical artwork and absent exact Bedrock mapping pairs.
Java cross-carrier aliases are not treated as registration evidence. The Java
resolver follows nested armor-trim selectors to their untrimmed model, including
active overlay definitions when present.

Registration evidence is retained byte-for-byte in
`review/v84-armor-registration-audit.json` (SHA-256
`1386bb5e4183664a09476ead4ec49432355326a5cbb202e55214acf34ca493fd`). It records
277 matching native registry entries on the 26.3 and 26.4 probes, plus five
explicit source-only entries. The physical census covers core and twelve
selected addons, not all 45 maintained addons. It comes from
[run 49452552355](https://github.com/wickidcow/SF_MagicExpansion/actions/runs/49452552355),
artifacts `16839021994` and `16839201148`; the receipt retains their full digests.

Source-only material evidence includes:

- [Chef's Hat](https://github.com/wickidcow/SF_Gastronomicon/blob/6e10ac801c928c7d6a0618a0aed7a9e39517bb15/src/main/java/io/github/schntgaispock/gastronomicon/core/slimefun/GastroStacks.java):
  leather helmet, not the other helmet carriers that also contain Java aliases.
- [SlimeTinker guide items](https://github.com/wickidcow/SF_SlimeTinkerIE2/blob/3fd20d42cdf506f1cab298331e2389fbe8616712/src/main/java/io/github/sefiraat/slimetinker/items/Guide.java):
  four leather armor dummies. These are separate from crafted dynamic armor and
  skull-based material parts.
- [Bump Random Helmet](https://github.com/SlimefunGuguProject/Bump/blob/8952c73f2b81df82621b9bd7d609b89cf025c5be/src/main/java/io/github/slimefunguguproject/bump/implementation/BumpItems.java):
  diamond helmet at the unchanged core assignment `2201401`. This advisory
  addon is outside the maintained native census. An explicit route is necessary
  because adding Soulbound Helmet `2200279` would otherwise change its fallback.

Four vanilla Chain armor entries have no stored CMD and no custom Java artwork.
They remain vanilla. The generic `IE_MOB_DATA_CARD` template also has no stored
CMD; its detached proposed `2303000` assignment is a documented conflict, not a
valid armor route. The new audit records that writing this invalid assignment
would change its fallback from Hazmat to the Tinker chest dummy. The repair does
not assign that number or claim to repair IE card variants. Its actual no-CMD
state and all existing card mappings remain unchanged.

## Preserved content and rendering limits

All 2,607 original mapping definitions are byte-identical. All pre-existing
Bedrock artwork, attachables, render controllers and other inner-pack files
are byte-identical except the item atlas and manifest. The new icons comprise
123 verbatim Java PNGs and four pixel-exact first frames from the highest-tier
Supreme rainbow strips. The original Java pack, YAML and full animation strips
are unchanged. No item flipbook, recoloring, resampling or new artwork is added.

The four animation sources are explicitly verified as indexed 16-by-576 PNGs
with 36 frames and `frametime: 2`; frame zero is their first active frame.
The cropping code preserves palette, transparency and the first frame's original
filtered scanlines. Other accepted textures are static 16-by-16 images without
animation metadata. Unknown dimensions, encodings or schedules fail closed.

Armor protection display uses the actual carrier's values: leather 1/3/2/1,
iron 2/6/5/2, golden 2/5/3/1, diamond/netherite 3/8/6/3, in
helmet/chestplate/leggings/boots order.

Leather dye interaction is deliberately not asserted. The pinned Geyser reader
does not infer custom-item dyeability from a leather carrier. Its optional
`dyeable` setting applies a whole-icon tint by default, while the Java models
can contain an untinted overlay. This repair leaves that option unset and
preserves canonical PNG bytes. Dye interaction, tint-layer parity, worn armor,
trims and the four animated inventory icons remain explicit client-review
limitations. No synthetic static check is represented as client acceptance.

## Reproduction and checks

The preparation tool accepts only these original immutable input hashes:

| Input | SHA-256 |
| --- | --- |
| `SlimefunLegacyRPv2.zip` | `c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21` |
| `SlimefunRP-item-models-yml.zip` | `fbae515996690d991e703ba0d52a31b2d642d7b653fe7b59fbec6c523b95dbe4` |
| Original `SlimefunLegacyRP_Geyser.zip` | `0519776e4a5fbdfc2c1562ed47ecb52b48ca3b906c77f99821e68dd2c96379a9` |

```sh
python3 tools/prepare_v84_supreme_armor.py \
  --java /path/to/original/SlimefunLegacyRPv2.zip \
  --models /path/to/original/SlimefunRP-item-models-yml.zip \
  --geyser /path/to/original/SlimefunLegacyRP_Geyser.zip \
  --output /path/to/new-review-directory

SFL_V84_SUPREME_SOURCE_DIR=/path/to/original \
  python3 -m unittest tools.test_prepare_v84_supreme_armor -q
SFL_V84_SUPREME_SOURCE_DIR=/path/to/original \
  python3 -O -m unittest tools.test_prepare_v84_supreme_armor -q
```

The tool never overwrites an existing output, changes its inputs, invokes a
network, changes a release or authors an approval. The legacy filenames of the
three new Python modules are retained for stable core integration; their roster
now covers the complete confirmed scope above.

The 20 focused tests pass normally and with Python optimization enabled. They
include an individual missing-route and substituted-card-PNG refusal for every
one of the 127 additions, source/YAML/carrier/atlas drift controls, material
protection checks, deterministic repeat output, identity/version coherence,
checksums, retained original art, and no-overwrite/no-approval controls.

The registered selection gate checks 554 stored observations (226 numeric and
328 absent-CMD), 247 nonconflicting assigned-model cases and the advisory Bump
source case. It distinguishes intended target changes from unchanged known
non-targets. It also checks all 348 old mapped numbers on the changed armor
carriers; mappings on all other carriers are unchanged. A test that substitutes
an actual stored `2303000` on the generic IE card fails rather than hiding the
regression behind its conflict classification. Unknown numbers continue to use
Geyser's existing lower-bound behavior; no exact-equality claim is made.

## Staging successor identities

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Outer Geyser ZIP | 1,284,070 | `80f09d20715f925e82c0c23d0a19dee484aa1df2b66dc4e4edc24796895a1e69` |
| `SlimefunBedrockRP_1.0.11.mcpack` | 1,941,360 | `98d5aad27023c74789cbc233cb80925ca141cbf8b5f54617473d434a5976735f` |

The single embedded mcpack retains the original header and module UUIDs and
increments both versions from 1.0.10 to 1.0.11. The outer archive has 30 files,
2,734 mapping rows and 3,178 atlas entries. There are 2,401 assigned IDs whose
number appears in at least one mapping; this is a numeric coverage metric, not
proof of exact-carrier or full-addon client coverage.

The ZIP's README requires a disposable test server, removal of older active
Slimefun pack copies, replacement of both matching mappings and the one mcpack,
a full Geyser restart, and client pack acceptance. It also requires one coherent
Slimefun mapping generation: obsolete Slimefun-only pilot/skull copies are moved
outside the active directory after backup, while shared Albion/Valhalla files
are reviewed separately and unrelated content is preserved. Older filenames
are review hints, not an instruction to bulk-delete files. No ID, CMD, inventory,
database or Resource-Pack Doctor operation is needed to install this mapping
repair. Any older independently acquired Slimefun mappings still require a
duplicate-identifier check in the actual receiving Geyser setup.

`AUDIT/ARMOR-ICON-VERIFICATION.json` is the current derivation record. The earlier
six-item restoration record remains unchanged historical evidence for the
preceding generation. Current provenance and every new approval field remain
pending. A later real metadata finalization must bind its exact new input
identities and handle the new audit's approval fields; the old v84 evidence
cannot silently qualify the changed mcpack.
