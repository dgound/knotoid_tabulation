#!/usr/bin/env python3
"""Safely unpack and authenticate the pinned primeness replay fixtures."""
import hashlib
import json
from pathlib import Path
import tarfile

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1]
ARCHIVE = PACKAGE / "data/fixtures.tar.gz"
MANIFEST = PACKAGE / "data/fixture_manifest.json"
BLOCK = 1024 * 1024


def digest_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(BLOCK), b""):
            h.update(block)
    return h.hexdigest()


def main():
    manifest = json.loads(MANIFEST.read_text())
    assert manifest["schema"] == "knotoid-primeness-fixture-manifest-v1"
    assert ARCHIVE.stat().st_size == manifest["archive_bytes"]
    assert digest_file(ARCHIVE) == manifest["archive_sha256"]
    expected = {item["path"]: item for item in manifest["members"]}
    assert len(expected) == len(manifest["members"])
    HERE.mkdir(parents=True, exist_ok=True)
    seen = set()
    with tarfile.open(ARCHIVE, "r|gz") as archive:
        for member in archive:
            name = member.name
            path = Path(name)
            assert not path.is_absolute() and ".." not in path.parts and name in expected
            assert member.isfile() and not member.issym() and not member.islnk()
            record = expected[name]
            assert member.size == record["bytes"]
            target = HERE.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            h = hashlib.sha256()
            source = archive.extractfile(member)
            assert source is not None
            with target.open("wb") as dest:
                while True:
                    block = source.read(BLOCK)
                    if not block:
                        break
                    h.update(block)
                    dest.write(block)
            assert h.hexdigest() == record["sha256"], name
            seen.add(name)
    assert seen == set(expected), (len(seen), len(expected))
    report = {"verified_fixture_files": len(seen),
              "uncompressed_bytes": sum(x["bytes"] for x in expected.values()),
              "archive_sha256": manifest["archive_sha256"],
              "status": "verified"}
    (PACKAGE / "data/prepared_fixtures.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
