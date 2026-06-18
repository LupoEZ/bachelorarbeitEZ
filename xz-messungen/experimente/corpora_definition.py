#!/usr/bin/env python3
"""Generate prepared XZ workload variants from local corpora.

This script materializes corpus variants under an output directory and also
creates flat `.tar` workload files that can be copied to the VM directory
`xz-measurements/workloads/`.

Default output layout:

- corpora-variations/
  - expanded/
      - sil/
      - sil_lofo_dickens/
      - sil_loco_text/
      - can/
      - can_lodo_large/
      - ew8/
      - ew8_p090/
      - ...
  - workloads/
      - sil.tar
      - sil_lofo_dickens.tar
      - sil_loco_text.tar
      - can.tar
      - can_lodo_large.tar
      - ew8.tar
      - ew8_p090.tar
      - ...
  - manifest.json

The expanded variant directories are for inspection. The `.tar` files in
`workloads/` are the actual inputs expected by the current orchestrator.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tarfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
XZ_ROOT_DIR = SCRIPT_DIR.parent
CORPORA_DIR = XZ_ROOT_DIR / "corpora"
DEFAULT_OUTPUT_ROOT = CORPORA_DIR / "corpora-variations"

SILESIA_SOURCE_DIR = CORPORA_DIR / "silesia"
CANTERBURY_SOURCE_DIR = CORPORA_DIR / "canterbury"
ENWIK8_SOURCE_FILE = CORPORA_DIR / "enwik8"

SILESIA_FILES: List[str] = [
    "dickens",
    "mozilla",
    "mr",
    "nci",
    "ooffice",
    "osdb",
    "reymont",
    "samba",
    "sao",
    "webster",
    "xml",
    "x-ray",
]

SILESIA_CATEGORIES: Dict[str, List[str]] = {
    "db": ["osdb", "sao", "nci"],
    "swart": ["samba", "ooffice", "mozilla"],
    "medimg": ["x-ray", "mr"],
    "textdoc": ["dickens", "reymont", "webster"],
    "markup": ["xml"],
}

CANTERBURY_DIRECTORIES: List[str] = [
    "cantrbry",
    "artificl",
    "large",
    "misc",
    "calgary",
]

ENWIK8_PERCENT_STEPS: List[int] = [100, 90, 80, 70, 60, 50, 40, 30, 20, 10]


@dataclass(frozen=True)
class VariantManifestEntry:
    workload_id: str
    corpus_family: str
    variant_kind: str
    description: str
    expanded_path: str
    tar_path: str


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _require_existing_path(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Missing {label}: {path}")


def _ensure_clean_output_dir(path: Path, force: bool) -> None:
    if path.exists():
        if not force:
            raise FileExistsError(
                f"Output directory already exists: {path}. "
                "Use --force to remove and recreate it."
            )
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def _copy_tree_filtered(src: Path, dst: Path, excluded_names: Iterable[str]) -> None:
    excluded = set(excluded_names)
    dst.mkdir(parents=True, exist_ok=True)
    for child in sorted(src.iterdir()):
        if child.name in excluded:
            continue
        target = dst / child.name
        if child.is_dir():
            shutil.copytree(child, target)
        else:
            shutil.copy2(child, target)


def _copy_tree_excluding_dirs(src: Path, dst: Path, excluded_dir_names: Iterable[str]) -> None:
    excluded = set(excluded_dir_names)
    dst.mkdir(parents=True, exist_ok=True)
    for child in sorted(src.iterdir()):
        if child.name in excluded:
            continue
        target = dst / child.name
        if child.is_dir():
            shutil.copytree(child, target)
        else:
            shutil.copy2(child, target)


def _write_enwik8_prefix(src: Path, dst: Path, keep_percent: int) -> None:
    size = src.stat().st_size
    keep_bytes = (size * keep_percent) // 100
    if keep_percent == 100:
        keep_bytes = size

    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("rb") as f_src, dst.open("wb") as f_dst:
        remaining = keep_bytes
        chunk_size = 1024 * 1024
        while remaining > 0:
            chunk = f_src.read(min(chunk_size, remaining))
            if not chunk:
                break
            f_dst.write(chunk)
            remaining -= len(chunk)

    written = dst.stat().st_size
    if written != keep_bytes:
        raise RuntimeError(
            f"Expected to write {keep_bytes} bytes to {dst}, but wrote {written} bytes"
        )


def _add_path_to_tar(tar: tarfile.TarFile, src_path: Path, arcname: str) -> None:
    tar.add(src_path, arcname=arcname, recursive=False)
    if src_path.is_dir():
        for child in sorted(src_path.iterdir(), key=lambda p: p.name):
            child_arcname = f"{arcname}/{child.name}"
            _add_path_to_tar(tar, child, child_arcname)


def _create_tar_from_variant_contents(variant_dir: Path, tar_path: Path) -> None:
    members = sorted(variant_dir.iterdir(), key=lambda p: p.name)
    tar_path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path, "w") as tar:
        for member in members:
            _add_path_to_tar(tar, member, member.name)


def _register_entry(
    entries: List[VariantManifestEntry],
    *,
    workload_id: str,
    corpus_family: str,
    variant_kind: str,
    description: str,
    expanded_variant_dir: Path,
    tar_path: Path,
    output_root: Path,
) -> None:
    entries.append(
        VariantManifestEntry(
            workload_id=workload_id,
            corpus_family=corpus_family,
            variant_kind=variant_kind,
            description=description,
            expanded_path=expanded_variant_dir.relative_to(output_root).as_posix(),
            tar_path=tar_path.relative_to(output_root).as_posix(),
        )
    )


def _build_silesia_variants(expanded_root: Path, workloads_root: Path, output_root: Path) -> List[VariantManifestEntry]:
    _require_existing_path(SILESIA_SOURCE_DIR, "Silesia corpus directory")
    entries: List[VariantManifestEntry] = []

    base_variant_dir = expanded_root / "sil"
    _copy_tree_filtered(SILESIA_SOURCE_DIR, base_variant_dir, excluded_names=[])
    base_tar_path = workloads_root / "sil.tar"
    _create_tar_from_variant_contents(base_variant_dir, base_tar_path)
    _register_entry(
        entries,
        workload_id="sil",
        corpus_family="silesia",
        variant_kind="base",
        description="Full Silesia corpus",
        expanded_variant_dir=base_variant_dir,
        tar_path=base_tar_path,
        output_root=output_root,
    )

    for file_name in SILESIA_FILES:
        variant_id = f"sil_lofo_{file_name}"
        variant_dir = expanded_root / variant_id
        _copy_tree_filtered(SILESIA_SOURCE_DIR, variant_dir, excluded_names=[file_name])
        tar_path = workloads_root / f"{variant_id}.tar"
        _create_tar_from_variant_contents(variant_dir, tar_path)
        _register_entry(
            entries,
            workload_id=variant_id,
            corpus_family="silesia",
            variant_kind="leave_one_file_out",
            description=f"Silesia without file {file_name}",
            expanded_variant_dir=variant_dir,
            tar_path=tar_path,
            output_root=output_root,
        )

    for category_name, category_files in SILESIA_CATEGORIES.items():
        variant_id = f"sil_loco_{category_name}"
        variant_dir = expanded_root / variant_id
        _copy_tree_filtered(SILESIA_SOURCE_DIR, variant_dir, excluded_names=category_files)
        tar_path = workloads_root / f"{variant_id}.tar"
        _create_tar_from_variant_contents(variant_dir, tar_path)
        _register_entry(
            entries,
            workload_id=variant_id,
            corpus_family="silesia",
            variant_kind="leave_one_category_out",
            description=f"Silesia without category {category_name}",
            expanded_variant_dir=variant_dir,
            tar_path=tar_path,
            output_root=output_root,
        )

    return entries


def _build_canterbury_variants(
    expanded_root: Path, workloads_root: Path, output_root: Path
) -> List[VariantManifestEntry]:
    _require_existing_path(CANTERBURY_SOURCE_DIR, "Canterbury corpus directory")
    entries: List[VariantManifestEntry] = []

    base_variant_dir = expanded_root / "can"
    _copy_tree_excluding_dirs(CANTERBURY_SOURCE_DIR, base_variant_dir, excluded_dir_names=[])
    base_tar_path = workloads_root / "can.tar"
    _create_tar_from_variant_contents(base_variant_dir, base_tar_path)
    _register_entry(
        entries,
        workload_id="can",
        corpus_family="canterbury",
        variant_kind="base",
        description="Full Canterbury corpus",
        expanded_variant_dir=base_variant_dir,
        tar_path=base_tar_path,
        output_root=output_root,
    )

    for directory_name in CANTERBURY_DIRECTORIES:
        variant_id = f"can_lodo_{directory_name}"
        variant_dir = expanded_root / variant_id
        _copy_tree_excluding_dirs(
            CANTERBURY_SOURCE_DIR,
            variant_dir,
            excluded_dir_names=[directory_name],
        )
        tar_path = workloads_root / f"{variant_id}.tar"
        _create_tar_from_variant_contents(variant_dir, tar_path)
        _register_entry(
            entries,
            workload_id=variant_id,
            corpus_family="canterbury",
            variant_kind="leave_one_directory_out",
            description=f"Canterbury without directory {directory_name}",
            expanded_variant_dir=variant_dir,
            tar_path=tar_path,
            output_root=output_root,
        )

    return entries


def _build_enwik8_variants(expanded_root: Path, workloads_root: Path, output_root: Path) -> List[VariantManifestEntry]:
    _require_existing_path(ENWIK8_SOURCE_FILE, "enwik8 source file")
    entries: List[VariantManifestEntry] = []

    for percent in ENWIK8_PERCENT_STEPS:
        variant_id = "ew8" if percent == 100 else f"ew8_p{percent:03d}"
        variant_dir = expanded_root / variant_id
        target_file = variant_dir / "enwik8"
        _write_enwik8_prefix(ENWIK8_SOURCE_FILE, target_file, percent)
        tar_path = workloads_root / f"{variant_id}.tar"
        _create_tar_from_variant_contents(variant_dir, tar_path)
        description = "Full enwik8 corpus" if percent == 100 else f"enwik8 truncated to {percent}%"
        _register_entry(
            entries,
            workload_id=variant_id,
            corpus_family="enwik8",
            variant_kind="size_ladder",
            description=description,
            expanded_variant_dir=variant_dir,
            tar_path=tar_path,
            output_root=output_root,
        )

    return entries


def _write_manifest(output_root: Path, entries: Sequence[VariantManifestEntry]) -> Path:
    manifest_path = output_root / "manifest.json"
    payload = {
        "created_utc": _utc_now_iso(),
        "python_version": os.sys.version,
        "output_root": str(output_root),
        "n_workloads": len(entries),
        "workloads": [
            {
                "workload_id": entry.workload_id,
                "corpus_family": entry.corpus_family,
                "variant_kind": entry.variant_kind,
                "description": entry.description,
                "expanded_path": entry.expanded_path,
                "tar_path": entry.tar_path,
            }
            for entry in entries
        ],
    }
    manifest_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest_path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate XZ workload variants and flat .tar artifacts from local corpora."
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help=f"Output directory for expanded variants and .tar workloads (default: {DEFAULT_OUTPUT_ROOT})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Delete the output directory first if it already exists.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    output_root = args.output_root.resolve()
    expanded_root = output_root / "expanded"
    workloads_root = output_root / "workloads"

    _ensure_clean_output_dir(output_root, force=args.force)
    expanded_root.mkdir(parents=True, exist_ok=True)
    workloads_root.mkdir(parents=True, exist_ok=True)

    entries: List[VariantManifestEntry] = []
    entries.extend(_build_silesia_variants(expanded_root, workloads_root, output_root))
    entries.extend(_build_canterbury_variants(expanded_root, workloads_root, output_root))
    entries.extend(_build_enwik8_variants(expanded_root, workloads_root, output_root))

    manifest_path = _write_manifest(output_root, entries)

    print(f"Generated {len(entries)} workload variants under: {output_root}")
    print(f"Expanded variants: {expanded_root}")
    print(f"Tar workloads: {workloads_root}")
    print(f"Manifest: {manifest_path}")
    print("Ready to copy .tar files from workloads/ to the VM workloads directory.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
