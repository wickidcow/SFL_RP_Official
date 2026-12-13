"""Fail-closed v84 Golden Sword resource-pack patch; staging only, never publishes."""
import argparse
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

JAVA_IN = 'a7cfeb06c4aac8764c34f4db9a522daa5c0a5b111873745c7d967ef00ccbc242'
MODELS_IN = 'ba74a44352c49cb22bcf6963b8851294522ff4697b1e9755f6703a7573d6801a'
JAVA_OUT = 'c0f4d9dc0c5044f655bfc12757246b6185ee06eea74248ed1b5db3997452cd21'
MODELS_OUT = 'fbae515996690d991e703ba0d52a31b2d642d7b653fe7b59fbec6c523b95dbe4'
YAML_SHA = 'f1d7d96e4e8fb60247a956b2114c2444dee4fe8f9e5c241ad008ac868f91485c'
YAML_OUT = 'b7f8a5c3fc7ff2d1f377c84c4d7792301fbc0dde313dc28da0a93abcdf01972c'
YAML_PACK_HEADER = b'# Java pack SHA-256: '
SWORDS = {
    2200237: ('slimefun:slimefun/weapons/blade_of_vampires', 'slimefun:item/slimefun/weapons/blade_of_vampires'),
    2201249: ('extra_gear:swords/gilded_iron_sword', 'extra_gear:item/swords/gilded_iron_sword'),
    2201427: ('bump:magical_weapons/guard_sword', 'bump:item/magical_weapons/guard_sword'),
    2201430: ('bump:magical_weapons/sky_sword', 'bump:item/magical_weapons/sky_sword'),
}
LAYERS = ('assets/minecraft/items/golden_sword.json',
          'sfl_26_1_plus/assets/minecraft/items/golden_sword.json')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def pack(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = z.namelist()
    check(len(set(names)) == len(names) and z.testzip() is None, 'duplicate/bad archive member')
    check(all(not n.startswith('/') and '..' not in n.split('/') and '\\' not in n for n in names),
          'unsafe ZIP path')
    return z


def rewrite(raw, changes):
    result = io.BytesIO()
    with pack(raw) as src, zipfile.ZipFile(result, 'w') as dst:
        check(set(changes).issubset(src.namelist()), 'unknown source member')
        for old in src.infolist():
            info = zipfile.ZipInfo(old.filename, old.date_time)
            for attr in ('compress_type', 'create_system', 'external_attr', 'internal_attr',
                         'comment', 'extra', 'flag_bits'):
                setattr(info, attr, getattr(old, attr))
            dst.writestr(info, changes.get(old.filename, src.read(old.filename)), compresslevel=9)
        dst.comment = src.comment
    return result.getvalue()


def walk(obj):
    if isinstance(obj, dict):
        if obj.get('threshold') in SWORDS:
            yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def candidate(java, models):
    check(sha(java) == JAVA_IN and sha(models) == MODELS_IN, 'unreviewed input bytes')
    with pack(java) as original, pack(models) as yaml_zip:
        meta = json.loads(original.read('pack.mcmeta'))
        overlays = meta['overlays']['entries']
        check(meta['pack']['min_format'] == [75, 0] and meta['pack']['max_format'] == [9999, 0]
              and [x['min_format'] for x in overlays] == [84, 88]
              and all(x['max_format'] >= 104 for x in overlays), '26.4 resource format 104 not admitted')
        check(not any(n.startswith('assets/minecraft/shaders/') for n in original.namelist()),
              'custom shaders need separate 26.4 review')
        yaml = yaml_zip.read('item-models.yml')
        check(sha(yaml) == YAML_SHA, 'model map mismatch')
        original_header = YAML_PACK_HEADER + JAVA_IN.encode()
        check(yaml.count(original_header) == 1, 'unreviewed Java pack header in model map')
        updated_yaml = yaml.replace(original_header, YAML_PACK_HEADER + JAVA_OUT.encode(), 1)
        check(sha(updated_yaml) == YAML_OUT, 'updated model map differs from reviewed bytes')
        check(yaml.splitlines()[5:] == updated_yaml.splitlines()[5:], 'numeric assignments changed')
        fixes = {}
        for name in LAYERS:
            data = original.read(name)
            document = json.loads(data)
            entries = list(walk(document))
            check(sum(e.get('threshold') in SWORDS for e in entries) == 4, 'sword selector count mismatch')
            for number, (old, new) in SWORDS.items():
                check(sum(e.get('threshold') == number and e['model'].get('model') == old for e in entries) == 1,
                      'unexpected selector identity')
                model_name, model_path = new.split(':', 1)
                model = json.loads(original.read(f'assets/{model_name}/models/{model_path}.json'))
                texture_name, texture_path = model['textures']['layer0'].split(':', 1)
                check(f'assets/{texture_name}/textures/{texture_path}.png' in original.namelist(),
                      'missing target texture')
                token = re.compile(rb'("model"\s*:\s*")' + re.escape(old.encode()) + rb'(")')
                check(len(token.findall(data)) == 1, 'unexpected sword model occurrence')
                data = token.sub(lambda m: m[1] + new.encode() + m[2], data, count=1)
            check(len(list(walk(json.loads(data)))) == 4, 'invalid rewritten selector')
            fixes[name] = data
        updated_java = rewrite(java, fixes)
        checks = yaml_zip.read('SHA256SUMS.txt')
        check(checks.count(JAVA_IN.encode()) == 1 and checks.count(YAML_SHA.encode()) == 1,
              'unreviewed companion checksum file')
        check(sha(updated_java) == JAVA_OUT, 'Java pack no longer matches reviewed fixed output')
        updated_checks = (checks.replace(JAVA_IN.encode(), sha(updated_java).encode())
                          .replace(YAML_SHA.encode(), sha(updated_yaml).encode()))
        updated_models = rewrite(models, {'item-models.yml': updated_yaml, 'SHA256SUMS.txt': updated_checks})
        check(sha(updated_java) == JAVA_OUT and sha(updated_models) == MODELS_OUT,
              'output bytes differ from reviewed deterministic candidates')
        with pack(updated_java) as result, pack(updated_models) as companion:
            check(result.namelist() == original.namelist() and
                  {n for n in original.namelist() if original.read(n) != result.read(n)} == set(LAYERS),
                  'unrelated Java resource pack member changed')
            check(companion.read('item-models.yml') == updated_yaml and
                  companion.read('README.txt') == yaml_zip.read('README.txt'),
                  'YAML did not synchronize or owner guide changed')
            check(companion.read('SHA256SUMS.txt').decode().splitlines() ==
                  [YAML_OUT + '  item-models.yml', JAVA_OUT + '  SlimefunLegacyRPv2.zip'],
                  'companion checksum layout differs')
        return updated_java, updated_models


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_java', type=Path)
    parser.add_argument('source_models', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    java, models = candidate(args.source_java.read_bytes(), args.source_models.read_bytes())
    args.destination.mkdir(parents=True, exist_ok=True)
    (args.destination / 'SlimefunLegacyRPv2.zip').write_bytes(java)
    (args.destination / 'SlimefunRP-item-models-yml.zip').write_bytes(models)
    print(f'STAGING ONLY; Java SHA256 {sha(java)}; YAML companion SHA256 {sha(models)}')


if __name__ == '__main__':
    main()
