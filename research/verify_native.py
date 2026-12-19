"""Verify downloaded native evidence without running the archived programs.

This is an offline integrity check for the evidence uploaded by the native
GitHub Actions job. It reads ZIP members in memory, checks the recorded
digests and diagnostics, and independently rebuilds the 534-observation
Base64 digest from the pinned corpus and Python's canonical Base64 codec. It
never extracts a member, invokes a command, imports archive content, or treats
an evidence log as a proof of anything beyond the recorded run.

Run from the repository root with:

    python3 research/verify_native.py
    python3 research/verify_native.py --check-sources

The verifier accepts one or more rows in evidence/runs.json. Each row's id
selects evidence/<id>.zip and its SHA-256 identifies the archive bytes
supplied to this local check. The project commit in the archive is checked
against the row. The checker uses no Git command or network access.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import io
import json
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

ROOT = Path(__file__).resolve().parents[1]
PINNED_RATTLE: Final = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
WORKSHOP_COMMIT: Final = "7fe0833797b8d9f3d199d0a8feda5ad44aa407fa"
PINNED_COMPILER_SHA256: Final = "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0"
MAX_ARCHIVE_BYTES: Final = 64 * 1024 * 1024
MAX_MEMBER_BYTES: Final = 8 * 1024 * 1024
MAX_TOTAL_MEMBER_BYTES: Final = 32 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX_ANY = re.compile(r"^[0-9a-fA-F]*$")
CORPUS_SHA256: Final = "ee030b7fd915cf18548387a58ac1a4c2ccd89176cb8b17dc344493d644196498"
CORPUS_FIRST20_SHA256: Final = "0636a6a320512ccc1277b01733539cf35a662572a026555098efccf3452b6bad"
EXPECTED_FORMAT: Final = "rattle-witness/native-max/v1"
EXPECTED_MEMBERS: Final = frozenset(
    {
        "base64.txt",
        "max/evidence.json",
        "max/bad-exact-body.log",
        "max/exact.json",
        "max/positive.log",
        "max/restore.log",
        "max/weak-caller.log",
        "max/weak_constant.json",
        "max/weak_original.json",
    }
)


@dataclass(frozen=True, slots=True)
class Run:
    identifier: int
    sha256: str
    commit: str
    cache_restored: bool


def _duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise ValueError(f"non-finite JSON number {value}")


def _json(raw: bytes, *, where: str) -> object:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ValueError(f"{where}: invalid UTF-8 JSON") from exc


def _keys(value: object, expected: set[str], *, where: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"{where}: expected fields {sorted(expected)!r}")
    return value


def _hex(value: object, *, where: str, length: int = 64) -> str:
    if not isinstance(value, str) or len(value) != length:
        raise ValueError(f"{where}: expected {length}-character lowercase hex")
    pattern = HEX64 if length == 64 else HEX40
    if pattern.fullmatch(value) is None:
        raise ValueError(f"{where}: expected lowercase hex")
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_file(path: Path, *, where: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{where}: expected a regular file")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ValueError(f"{where}: cannot read file") from exc


def _load_runs(root: Path, explicit: Path | None) -> tuple[Run, ...]:
    path = explicit if explicit is not None else root / "evidence" / "runs.json"
    value = _json(_read_file(path, where="runs.json"), where="runs.json")
    if not isinstance(value, list) or not value:
        raise ValueError("runs.json: expected a nonempty array")
    result: list[Run] = []
    seen: set[int] = set()
    expected = {"id", "sha256", "commit", "cache_restored"}
    for index, item in enumerate(value):
        row = _keys(item, expected, where=f"runs.json[{index}]")
        identifier = row["id"]
        if type(identifier) is not int or identifier <= 0:
            raise ValueError(f"runs.json[{index}].id: expected a positive integer")
        if identifier in seen:
            raise ValueError(f"runs.json: duplicate run id {identifier}")
        seen.add(identifier)
        digest = _hex(row["sha256"], where=f"runs.json[{index}].sha256")
        commit = _hex(row["commit"], where=f"runs.json[{index}].commit", length=40)
        if type(row["cache_restored"]) is not bool:
            raise ValueError(f"runs.json[{index}].cache_restored: expected boolean")
        result.append(Run(identifier, digest, commit, row["cache_restored"]))
    return tuple(result)


def _safe_member_name(name: str) -> None:
    path = PurePosixPath(name)
    if (
        not name
        or path.is_absolute()
        or "\\" in name
        or any(part in {"", ".", ".."} for part in path.parts)
    ):
        raise ValueError(f"archive: unsafe member name {name!r}")


def _read_archive(path: Path, expected_sha: str) -> dict[str, bytes]:
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError(f"archive {path.name}: exceeds size limit")
    raw = _read_file(path, where=f"archive {path.name}")
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise ValueError(f"archive {path.name}: exceeds size limit")
    if _sha256(raw) != expected_sha:
        raise ValueError(f"archive {path.name}: SHA-256 does not match runs.json")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw), "r")
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise ValueError(f"archive {path.name}: invalid ZIP") from exc
    try:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise ValueError(f"archive {path.name}: duplicate member")
        if frozenset(names) != EXPECTED_MEMBERS:
            raise ValueError(f"archive {path.name}: unexpected member set")
        members: dict[str, bytes] = {}
        total = 0
        for info in infos:
            _safe_member_name(info.filename)
            if info.is_dir() or info.file_size > MAX_MEMBER_BYTES:
                raise ValueError(f"archive {path.name}: invalid member size/type")
            mode = (info.external_attr >> 16) & 0o170000
            if mode not in (0, 0o100000):
                raise ValueError(f"archive {path.name}: non-regular member {info.filename!r}")
            if info.flag_bits & 0x1:
                raise ValueError(f"archive {path.name}: encrypted member")
            total += info.file_size
            if total > MAX_TOTAL_MEMBER_BYTES:
                raise ValueError(f"archive {path.name}: total member size limit exceeded")
            try:
                data = archive.read(info)
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                raise ValueError(
                    f"archive {path.name}: unreadable member {info.filename!r}"
                ) from exc
            if len(data) != info.file_size:
                raise ValueError(f"archive {path.name}: truncated member {info.filename!r}")
            members[info.filename] = data
        return members
    finally:
        archive.close()


def _check_record(raw: bytes, *, name: str, allowed: list[int], observed: int) -> None:
    value = _json(raw, where=name)
    expected = {
        "format": "rattle-witness/v1",
        "function": "max",
        "outputs": [2, 255],
        "cases": [{"args": [1, 2], "allowed": allowed, "observed": observed}],
    }
    # Object equality alone equates True with 1 and integer values with floats.
    if json.dumps(value, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError(f"{name}: unexpected relation or observation")


def _validate_digest_map(value: object, *, where: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError(f"{where}: expected path/digest object")  # noqa: TRY004
    result: dict[str, str] = {}
    for path, digest in value.items():
        if not isinstance(path, str) or not path:
            raise ValueError(f"{where}: invalid source path")
        _safe_member_name(path)
        result[path] = _hex(digest, where=f"{where}[{path!r}]")
    return result


def _check_sources(root: Path, sources: dict[str, str]) -> None:
    source_root = root / "native" / "max"
    observed = {
        path.relative_to(source_root).as_posix()
        for path in source_root.rglob("*")
        if path.is_file()
        and (
            path.suffix in {".rt", ".antt", ".bazel"} or path.name in {".bazelrc", ".bazelversion"}
        )
        and not any(part.startswith("bazel-") for part in path.relative_to(source_root).parts)
    }
    if not observed or set(sources) != observed:
        raise ValueError("source file inventory differs from manifest")
    for relative, expected in sources.items():
        path = source_root.joinpath(*PurePosixPath(relative).parts)
        data = _read_file(path, where=f"source {relative}")
        if _sha256(data) != expected:
            raise ValueError(f"source {relative}: SHA-256 differs from manifest")


def _require_text(text: str, fragments: tuple[str, ...], *, where: str) -> None:
    missing = [fragment for fragment in fragments if fragment not in text]
    if missing:
        raise ValueError(f"{where}: missing diagnostic fragment {missing[0]!r}")


def _event_keys(event: object, expected: set[str], *, where: str) -> dict[str, object]:
    return _keys(event, expected, where=where)


def _check_max_manifest(
    raw: bytes,
    members: dict[str, bytes],
    root: Path,
    commit: str,
    check_sources: bool,
) -> dict[str, object]:
    value = _json(raw, where="max/evidence.json")
    manifest = _keys(
        value,
        {
            "compiler_sha256",
            "complete",
            "events",
            "format",
            "project",
            "rattle",
            "requirement_sha256",
            "sources",
        },
        where="max/evidence.json",
    )
    if manifest["format"] != EXPECTED_FORMAT or manifest["complete"] is not True:
        raise ValueError("max/evidence.json: incomplete or unexpected format")
    if manifest["rattle"] != PINNED_RATTLE or manifest["project"] != commit:
        raise ValueError("max/evidence.json: Rattle or project commit mismatch")
    compiler_sha = _hex(manifest["compiler_sha256"], where="max.compiler_sha256")
    if compiler_sha != PINNED_COMPILER_SHA256:
        raise ValueError("max.evidence.json: compiler digest mismatch")
    requirement = root / "examples" / "max" / "base.json"
    expected_requirement = _sha256(_read_file(requirement, where="examples/max/base.json"))
    if manifest["requirement_sha256"] != expected_requirement:
        raise ValueError("max/evidence.json: requirement digest mismatch")
    sources = _validate_digest_map(manifest["sources"], where="max.sources")
    if check_sources:
        _check_sources(root, sources)

    events = manifest["events"]
    if not isinstance(events, list) or len(events) != 9:
        raise ValueError("max.events: expected the nine recorded build/probe events")
    order = [
        "build",
        "execution",
        "execution",
        "execution",
        "execution",
        "build",
        "build",
        "build",
        "execution",
    ]
    if [e.get("kind") if isinstance(e, dict) else None for e in events] != order:
        raise ValueError("unexpected build and probe order")
    build_logs: dict[str, str] = {}
    expected_builds = (
        (
            0,
            False,
            (
                "exact",
                "weak_original",
                "weak_constant",
                "exact_caller",
                "exact_probe",
                "weak_original_probe",
                "weak_constant_probe",
            ),
            "positive",
            "max/positive.log",
        ),
        (1, True, ("weak_caller",), "weak-caller", "max/weak-caller.log"),
        (1, True, ("exact_bad",), "bad-exact-body", "max/bad-exact-body.log"),
        (0, False, ("exact", "exact_caller", "exact_probe"), "restore", "max/restore.log"),
    )
    expected_execution = (
        ("exact_caller", 2),
        ("exact_probe", 2),
        ("weak_original_probe", 2),
        ("weak_constant_probe", 255),
        ("exact_probe", 2),
    )
    build_index = 0
    execution_index = 0
    first_exact_probe: dict[str, object] | None = None
    for index, event in enumerate(events):
        where = f"max.events[{index}]"
        if not isinstance(event, dict) or "kind" not in event:
            raise ValueError(f"{where}: malformed event")
        kind = event["kind"]
        if kind == "build":
            if build_index >= len(expected_builds):
                raise ValueError(f"{where}: unexpected build event")
            status, negative, targets, label, member = expected_builds[build_index]
            row = _event_keys(
                event,
                {"kind", "log_sha256", "negative", "status", "targets"},
                where=where,
            )
            if (
                type(row["status"]) is not int
                or row["status"] != status
                or row["negative"] is not negative
                or row["targets"] != list(targets)
            ):
                raise ValueError(f"{where}: unexpected build status/targets")
            digest = _hex(row["log_sha256"], where=f"{where}.log_sha256")
            log_data = members[member]
            if _sha256(log_data) != digest:
                raise ValueError(f"{where}: log digest mismatch")
            try:
                log_text = log_data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(f"{where}: log is not UTF-8") from exc
            if label in build_logs:
                raise ValueError(f"{where}: duplicate build label")
            build_logs[label] = log_text
            build_index += 1
        elif kind == "execution":
            if execution_index >= len(expected_execution):
                raise ValueError(f"{where}: unexpected execution event")
            target, expected_exit = expected_execution[execution_index]
            row = _event_keys(
                event,
                {"exit", "kind", "sha256", "stderr", "stdout", "target"},
                where=where,
            )
            if (
                row["target"] != target
                or type(row["exit"]) is not int
                or row["exit"] != expected_exit
            ):
                raise ValueError(f"{where}: unexpected probe target/exit")
            _hex(row["sha256"], where=f"{where}.sha256")
            if row["stdout"] != "" or row["stderr"] != "":
                raise ValueError(f"{where}: probe emitted runtime data")
            if target == "exact_probe" and execution_index == 1:
                first_exact_probe = row
            if (
                target == "exact_probe"
                and execution_index == 4
                and (first_exact_probe is None or row != first_exact_probe)
            ):
                raise ValueError(f"{where}: restore probe data differs from first exact probe")
            execution_index += 1
        else:
            raise ValueError(f"{where}: unknown event kind")
    if build_index != len(expected_builds) or execution_index != len(expected_execution):
        raise ValueError("max.events: missing build or execution event")

    _require_text(
        build_logs["positive"],
        ("INFO: Build completed successfully",),
        where="max/positive.log",
    )
    _require_text(
        build_logs["restore"],
        ("INFO: Build completed successfully",),
        where="max/restore.log",
    )
    _require_text(
        build_logs["weak-caller"],
        (
            "Checking the theorem of //weak_caller:weak_caller failed",
            "expected type",
            "known.max.result",
            "Path ℕ known.max.result 2",
            "1 ≤ known.max.result × 2 ≤ known.max.result",
        ),
        where="max/weak-caller.log",
    )
    _require_text(
        build_logs["bad-exact-body"],
        (
            "Checking the theorem of //exact_bad:exact_bad failed",
            "exact_max",
            "result = 255",
        ),
        where="max/bad-exact-body.log",
    )

    _check_record(members["max/exact.json"], name="max/exact.json", allowed=[2], observed=2)
    _check_record(
        members["max/weak_original.json"],
        name="max/weak_original.json",
        allowed=[2, 255],
        observed=2,
    )
    _check_record(
        members["max/weak_constant.json"],
        name="max/weak_constant.json",
        allowed=[2, 255],
        observed=255,
    )
    return {
        "compiler_sha256": manifest["compiler_sha256"],
        "events": len(events),
        "source_count": len(sources),
        "records": ("exact", "weak_original", "weak_constant"),
    }


def _hex_field(value: object, *, where: str) -> bytes:
    if not isinstance(value, str) or len(value) % 2 or HEX_ANY.fullmatch(value) is None:
        raise ValueError(f"{where}: expected hexadecimal bytes")
    try:
        return bytes.fromhex(value)
    except ValueError as exc:
        raise ValueError(f"{where}: invalid hexadecimal bytes") from exc


def _strict_decode(payload: bytes) -> bytes:
    try:
        decoded = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("invalid Base64") from exc
    if base64.b64encode(decoded) != payload:
        raise ValueError("invalid Base64")
    return decoded


def _load_corpus(path: Path) -> tuple[list[dict[str, object]], str]:
    raw = _read_file(path, where="research/base64-22.jsonl")
    lines = raw.splitlines(keepends=True)
    if len(lines) != 22 or any(not line.endswith(b"\n") for line in lines):
        raise ValueError("research/base64-22.jsonl: expected 22 newline-terminated records")
    first_digest = _sha256(b"".join(lines[:20]))
    full_digest = _sha256(raw)
    if first_digest != CORPUS_FIRST20_SHA256 or full_digest != CORPUS_SHA256:
        raise ValueError("research/base64-22.jsonl: canonical SHA-256 mismatch")
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for line_number, line in enumerate(lines, 1):
        item = _json(line, where=f"research/base64-22.jsonl:{line_number}")
        row = _keys(
            item,
            {"exit", "id", "input_hex", "op", "stderr_hex", "stdout_hex"},
            where=f"corpus line {line_number}",
        )
        identifier = row["id"]
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError(f"corpus line {line_number}: invalid or duplicate id")
        seen.add(identifier)
        if not isinstance(row["op"], str) or row["op"] not in {"encode", "decode"}:
            raise ValueError(f"corpus line {line_number}: invalid operation")
        if type(row["exit"]) is not int or row["exit"] not in {0, 1}:
            raise ValueError(f"corpus line {line_number}: invalid exit status")
        for field in ("input_hex", "stderr_hex", "stdout_hex"):
            value = row[field]
            if not isinstance(value, str) or len(value) % 2 or HEX_ANY.fullmatch(value) is None:
                raise ValueError(f"corpus line {line_number}: invalid {field}")
        row["input_bytes"] = _hex_field(
            row["input_hex"], where=f"corpus line {line_number}.input_hex"
        )
        row["declared_stdout"] = _hex_field(
            row["stdout_hex"], where=f"corpus line {line_number}.stdout_hex"
        )
        row["declared_stderr"] = _hex_field(
            row["stderr_hex"], where=f"corpus line {line_number}.stderr_hex"
        )
        rows.append(row)
    return rows, full_digest


def _base64_observation_hash(root: Path) -> tuple[str, int]:
    rows, _ = _load_corpus(root / "research" / "base64-22.jsonl")
    observations: list[tuple[str, str, str, str, str, str]] = []
    for row in rows:
        payload = row["input_bytes"]
        assert isinstance(payload, bytes)
        if row["op"] == "encode":
            status, stdout, stderr = 0, base64.b64encode(payload), b""
        else:
            try:
                status, stdout, stderr = 0, _strict_decode(payload), b""
            except ValueError:
                status, stdout, stderr = 1, b"", b"invalid\n"
        if (status, stdout, stderr) != (
            row["exit"],
            row["declared_stdout"],
            row["declared_stderr"],
        ):
            raise ValueError(f"corpus row {row['id']}: canonical result mismatch")
        observations.append(
            (
                "corpus",
                row["id"],  # type: ignore[arg-type]
                row["op"],  # type: ignore[arg-type]
                str(status),
                stdout.hex(),
                stderr.hex(),
            )
        )
    for value in range(256):
        payload = bytes((value,))
        encoded = base64.b64encode(payload)
        observations.append(("one-byte", f"{value:02x}-encode", "encode", "0", encoded.hex(), ""))
        observations.append(("one-byte", f"{value:02x}-decode", "decode", "0", payload.hex(), ""))
    canonical = "".join("\t".join(item) + "\n" for item in observations).encode("ascii")
    return _sha256(canonical), len(observations)


def _parse_base64_report(raw: bytes, root: Path) -> dict[str, str]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("base64.txt: expected UTF-8 text") from exc
    lines = text.splitlines()
    values: dict[str, str] = {}
    for line in lines:
        if "=" not in line:
            raise ValueError("base64.txt: malformed key/value line")
        key, value = line.split("=", 1)
        if not key or key in values:
            raise ValueError("base64.txt: duplicate or empty key")
        values[key] = value
    expected_keys = {
        "status",
        "workshop_commit",
        "corpus_sha256",
        "cli_source_sha256",
        "native_exe_sha256",
        "disk_cache",
        "corpus_rows",
        "one_byte_encode",
        "one_byte_decode",
        "probes_total",
        "observations_sha256",
        "mismatches",
    }
    if set(values) != expected_keys:
        raise ValueError("base64.txt: unexpected fields")
    if values["status"] != "PASS" or values["workshop_commit"] != WORKSHOP_COMMIT:
        raise ValueError("base64.txt: status or workshop commit mismatch")
    if values["corpus_sha256"] != CORPUS_SHA256:
        raise ValueError("base64.txt: corpus digest mismatch")
    for field in ("cli_source_sha256", "native_exe_sha256", "observations_sha256"):
        _hex(values[field], where=f"base64.txt.{field}")
    if values["disk_cache"] not in {"enabled", "disabled"}:
        raise ValueError("base64.txt: invalid disk_cache value")
    expected_hash, observations = _base64_observation_hash(root)
    if values["observations_sha256"] != expected_hash:
        raise ValueError("base64.txt: observations digest mismatch")
    expected_counts = {
        "corpus_rows": "22",
        "one_byte_encode": "256",
        "one_byte_decode": "256",
        "probes_total": str(observations),
        "mismatches": "0",
    }
    for field, expected in expected_counts.items():
        if values[field] != expected:
            raise ValueError(f"base64.txt.{field}: expected {expected}")
    return values


def verify(
    root: Path | None = None,
    *,
    runs_path: Path | None = None,
    check_sources: bool = False,
) -> dict[str, object]:
    """Verify every archive named by evidence/runs.json."""

    repo = (ROOT if root is None else Path(root)).resolve()
    runs = _load_runs(repo, runs_path)
    evidence = repo / "evidence"
    if evidence.is_symlink() or not evidence.is_dir():
        raise ValueError("evidence: expected a real directory")
    archives = {
        path.name: path
        for path in evidence.glob("*.zip")
        if path.is_file() and not path.is_symlink()
    }
    expected_names = {f"{run.identifier}.zip" for run in runs}
    if set(archives) != expected_names:
        raise ValueError("evidence: archive names do not match runs.json")

    checked: list[dict[str, object]] = []
    for run in runs:
        members = _read_archive(archives[f"{run.identifier}.zip"], run.sha256)
        max_result = _check_max_manifest(
            members["max/evidence.json"],
            members,
            repo,
            run.commit,
            check_sources,
        )
        _parse_base64_report(members["base64.txt"], repo)
        checked.append(
            {
                "id": run.identifier,
                "commit": run.commit,
                "cache_restored": run.cache_restored,
                "archive_sha256": run.sha256,
                "max": max_result,
                "base64_observations": 534,
            }
        )
    return {
        "format": "rattle-witness/native-evidence-verification/v1",
        "archives": checked,
        "source_check": check_sources,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=ROOT, help="repository root (default: checkout)"
    )
    parser.add_argument("--runs", type=Path, help="override evidence/runs.json")
    parser.add_argument(
        "--check-sources", action="store_true", help="recompute manifest source digests"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = verify(args.root, runs_path=args.runs, check_sources=args.check_sources)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"verify-native: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
