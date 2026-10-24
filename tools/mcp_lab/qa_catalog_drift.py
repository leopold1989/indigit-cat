import argparse
from pathlib import Path

from .contracts import canonical
from .errors import LabError
from .files import seal
from .guard_catalog import REGISTRATIONS
from .guard_wire import digest, strict


def capture(baseline: Path, source: Path, output: Path) -> None:
    before, after = baseline.read_bytes(), source.read_bytes()
    if digest(before) not in REGISTRATIONS or digest(after) not in REGISTRATIONS:
        raise LabError('artifact_corrupt', 'drift baseline does not match registered source')
    old, new = strict(before), strict(after)
    output.mkdir(parents=True, exist_ok=False)
    seal(output / 'catalog.previous.json', before)
    seal(output / 'catalog.current.json', after)
    differences = []
    old_models = {entry['slug']: entry for entry in old['models']}
    new_models = {entry['slug']: entry for entry in new['models']}
    if set(old) != set(new):
        raise LabError('identity_mismatch', 'catalog structure changed; originals retained')
    added = sorted(set(new_models) - set(old_models))
    removed = sorted(set(old_models) - set(new_models))
    if removed:
        raise LabError('identity_mismatch', 'catalog model inventory shrank; originals retained')
    for slug, entry in old_models.items():
        other = new_models[slug]
        for key in sorted(entry.keys() | other.keys()):
            if (key in entry) != (key in other) or entry.get(key) != other.get(key):
                differences.append({'slug': slug, 'field': key, 'before': entry.get(key), 'after': other.get(key)})
    seal(output / 'difference.json', canonical({'oldSha256': digest(before), 'newSha256': digest(after),
         'modelCount': len(new_models), 'previousModelCount': len(old_models),
         'addedModels': added, 'removedModels': removed, 'differences': differences,
         'inventoryGrowthOnly': not differences,
         'availabilityOnly': all(item['field'] in {'available_access_programs', 'availability_nux'} for item in differences)}))
    print((output / 'difference.json').read_text())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    capture(args.baseline, args.source, args.output)
