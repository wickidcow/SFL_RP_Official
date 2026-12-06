from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath



# Explicit, SHA-locked recipe for the owner-reported v4.0.1 rendering defect.
# It is activated only by the reviewed marker under overrides/, never on a
# normal no-change build. The marker itself is not part of the resource pack.
PLAYER_HEAD_REPAIR_MARKER = ".fix-player-head-models-v4.0.1"
PLAYER_HEAD_REPAIR_HASHES = {
    "assets/minecraft/items/player_head.json": (
        "5aed80c543e6028160035f875a44aa1340c9433d6aa9b6da5fdd5e5a70ef6efe",
        "397f843a7f849c2d3bdc79f5643c817eae853ee3026c2fbae272d7af4454e5a0",
    ),
    "sfl_26_1_plus/assets/minecraft/items/player_head.json": (
        "571dcca2c1c5f1b7e47a4dd26731686cff3570d67c115aadcd7eddd8162da7f0",
        "ad3e8c947dd5a0bfe558d98b881180cb5df173572e9b1c34d65d67fd447fb61a",
    ),
}


def repair_player_head_models(root: Path) -> None:
    """Use each existing custom model instead of the skin-profile renderer."""
    for relative, (before, after) in PLAYER_HEAD_REPAIR_HASHES.items():
        path = root / relative
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        if digest == after:
            continue
        if digest != before:
            raise ValueError(f"Unreviewed player-head definition: {relative}")

        document = json.loads(original)
        count = 0
        for entry in document["model"]["entries"]:
            model = entry["model"]
            if (
                model.get("type") != "minecraft:special"
                or model.get("model", {}).get("type") != "minecraft:player_head"
            ):
                continue
            namespace, separator, name = model["base"].partition(":")
            if not separator or namespace == "minecraft":
                continue

            # v4.0.1 stores these intended generated/handheld models under
            # models/item/. Necrotic Skull retains its original cuboid model.
            candidates = (name, f"item/{name}") if not name.startswith("item/") else (name,)
            available = [
                candidate for candidate in candidates
                if (root / f"assets/{namespace}/models/{candidate}.json").is_file()
            ]
            if len(available) != 1:
                raise ValueError(f"Ambiguous or missing custom head model: {model['base']}")
            target = root / f"assets/{namespace}/models/{available[0]}.json"
            target_model = json.loads(target.read_text(encoding="utf-8"))
            for texture in target_model.get("textures", {}).values():
                if texture.startswith("#"):
                    continue
                texture_namespace, _, texture_name = texture.partition(":")
                if not (root / f"assets/{texture_namespace}/textures/{texture_name}.png").is_file():
                    raise ValueError(f"Missing custom head texture: {texture}")
            entry["model"] = {"type": "minecraft:model", "model": f"{namespace}:{available[0]}"}
            count += 1

        payload = (json.dumps(document, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
        if count != 825 or hashlib.sha256(payload).hexdigest() != after:
            raise ValueError(f"Player-head repair differs from reviewed candidate: {relative}")
        path.write_bytes(payload)
        print(f"{relative}: {count} custom player-head models repaired")


def safe_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe ZIP member: {name}")
    return path


def extract_safe(zip_path: Path, destination: Path) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            path = safe_member(info.filename)
            if not path.parts:
                continue
            target = destination.joinpath(*path.parts)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def deletion_entries(delete_list: Path | None) -> list[str]:
    if delete_list is None or not delete_list.exists():
        return []
    entries: list[str] = []
    for raw in delete_list.read_text(encoding="utf-8").splitlines():
        entry = raw.strip()
        if not entry or entry.startswith("#"):
            continue
        safe_member(entry)
        entries.append(entry)
    return entries


def override_files(overrides: Path | None) -> list[Path]:
    if overrides is None or not overrides.exists():
        return []

    # Repository documentation belongs beside the override tree, not inside the
    # generated resource pack. Keeping README.md out also preserves byte-for-byte
    # no-op reproduction of the tested baseline.
    ignored = {"README.md", ".gitkeep"}
    return sorted(
        path
        for path in overrides.rglob("*")
        if path.is_file() and path.relative_to(overrides).as_posix() not in ignored
    )


def apply_deletions(root: Path, entries: list[str]) -> None:
    for entry in entries:
        rel = safe_member(entry)
        target = root.joinpath(*rel.parts)
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()


def apply_overrides(root: Path, overrides: Path | None, files: list[Path]) -> None:
    if overrides is None:
        return
    for source in files:
        rel = source.relative_to(overrides)
        if rel.as_posix() == PLAYER_HEAD_REPAIR_MARKER:
            continue
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def pack_icon_changed(base: Path, pack_icon: Path | None) -> bool:
    if pack_icon is None or not pack_icon.is_file():
        return False
    with zipfile.ZipFile(base) as zf:
        try:
            current = zf.read("pack.png")
        except KeyError:
            return True
    return current != pack_icon.read_bytes()


def apply_pack_icon(root: Path, pack_icon: Path | None) -> None:
    if pack_icon is None or not pack_icon.is_file():
        return
    shutil.copyfile(pack_icon, root / "pack.png")


def write_deterministic_zip(root: Path, output: Path) -> None:
    # Fixed timestamps make identical changed input trees deterministic in CI.
    # A true no-op never reaches this function: the known-good ZIP is copied
    # byte-for-byte instead so its exact tested artifact hash is preserved.
    epoch = (2026, 1, 1, 0, 0, 0)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = path.relative_to(root).as_posix()
            info = zipfile.ZipInfo(rel, date_time=epoch)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zf.writestr(
                info,
                path.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build a future SlimefunLegacyRP.zip by layering reviewed changes "
            "over a known-good release. With no reviewed changes, the baseline "
            "ZIP is copied byte-for-byte."
        )
    )
    parser.add_argument("base", type=Path, help="Known-good SlimefunLegacyRP.zip")
    parser.add_argument("output", type=Path, help="Output SlimefunLegacyRP.zip")
    parser.add_argument(
        "--overrides",
        type=Path,
        default=Path("overrides"),
        help="Files copied over the base pack",
    )
    parser.add_argument(
        "--delete-list",
        type=Path,
        default=Path("deletions.txt"),
        help="Pack-relative paths to remove",
    )
    parser.add_argument(
        "--pack-icon",
        type=Path,
        default=Path("pack.png"),
        help="Repository-root pack.png applied when it differs from the baseline",
    )
    args = parser.parse_args()

    deletions = deletion_entries(args.delete_list)
    overrides = override_files(args.overrides)
    icon_changed = pack_icon_changed(args.base, args.pack_icon)

    args.output.parent.mkdir(parents=True, exist_ok=True)

    # Critical regression guard: a no-op build must be the exact tested ZIP,
    # not merely a logically equivalent re-compressed archive.
    if not deletions and not overrides and not icon_changed:
        if args.output.exists():
            args.output.unlink()
        shutil.copyfile(args.base, args.output)
        print(f"No reviewed changes: copied {args.base} byte-for-byte to {args.output}")
        return 0

    with tempfile.TemporaryDirectory(prefix="sfl-rp-") as temp:
        root = Path(temp) / "pack"
        root.mkdir()
        extract_safe(args.base, root)
        apply_deletions(root, deletions)
        apply_overrides(root, args.overrides, overrides)
        if args.overrides is not None and (args.overrides / PLAYER_HEAD_REPAIR_MARKER).is_file():
            repair_player_head_models(root)
        apply_pack_icon(root, args.pack_icon)
        write_deterministic_zip(root, args.output)

    print(
        f"Built reviewed candidate with {len(overrides)} override file(s), "
        f"{len(deletions)} deletion(s), and "
        f"{'a changed' if icon_changed else 'the existing'} pack icon: {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
