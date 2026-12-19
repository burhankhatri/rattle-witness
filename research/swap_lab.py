"""Synthetic Base64 alphabet-transposition experiment.

This module is deliberately a small, offline Python experiment.  It does not
invoke a Rattle binary (or any other external codec): each candidate fault is
implemented by translating the standard Base64 alphabet with one pair of
symbols exchanged.  The fixture records status, stdout, and stderr, and a
candidate passes a record only when all three observed values match exactly.

The public :func:`run` function validates the supplied, packaged JSONL corpus
and returns a JSON-serialisable result.  Running this file prints that result
as one deterministic, sorted JSON object.
"""

from __future__ import annotations

from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from typing import Any


ALPHABET = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
IDENTITY_TRANSLATION = bytes(range(256))
EXPECTED_CASES = 22
ORIGINAL_CASES = 20
TOTAL_PAIRS = 2016
EXPECTED_FIRST_20_SHA256 = (
    "0636a6a320512ccc1277b01733539cf35a662572a026555098efccf3452b6bad"
)
EXPECTED_FULL_SHA256 = (
    "ee030b7fd915cf18548387a58ac1a4c2ccd89176cb8b17dc344493d644196498"
)

_FIELDS = frozenset({"id", "op", "input_hex", "exit", "stdout_hex", "stderr_hex"})
_HEX = re.compile(r"^[0-9a-fA-F]*$")


def _is_hex(value: object) -> bool:
    """Return whether *value* is a whitespace-free, even-length hex string."""

    return (
        isinstance(value, str)
        and len(value) % 2 == 0
        and _HEX.fullmatch(value) is not None
    )


def _validate_row(row: object, line_number: int) -> dict[str, Any]:
    """Validate one decoded JSON row and return it as a typed dictionary."""

    if not isinstance(row, dict):
        raise ValueError(f"line {line_number}: expected a JSON object")
    if frozenset(row) != _FIELDS:
        raise ValueError(
            f"line {line_number}: schema fields must be "
            f"{sorted(_FIELDS)!r}"
        )

    case_id = row["id"]
    operation = row["op"]
    status = row["exit"]
    if not isinstance(case_id, str) or not case_id:
        raise ValueError(f"line {line_number}: id must be a non-empty string")
    if not isinstance(operation, str) or operation not in {"encode", "decode"}:
        raise ValueError(f"line {line_number}: op must be encode or decode")
    if type(status) is not int or status not in {0, 1}:
        raise ValueError(f"line {line_number}: exit must be integer 0 or 1")
    for field in ("input_hex", "stdout_hex", "stderr_hex"):
        if not _is_hex(row[field]):
            raise ValueError(
                f"line {line_number}: {field} must be an even-length hex string"
            )

    # Make a shallow copy so callers cannot accidentally alter the object
    # retained by the validator while a suite is running.
    return dict(row)


def _load_rows(path: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Read and validate the exact 22-record corpus at *path*.

    The digest covers the raw JSONL bytes, including line endings.  Checking
    the digest before parsing means a changed or substituted corpus cannot be
    silently treated as the supplied experiment.
    """

    raw = path.read_bytes()
    lines = raw.splitlines(keepends=True)
    if len(lines) != EXPECTED_CASES:
        raise ValueError(
            f"expected {EXPECTED_CASES} JSONL records, got {len(lines)}"
        )
    if any(not line.endswith(b"\n") for line in lines):
        raise ValueError("every JSONL record must end with a newline")

    first_twenty_digest = sha256(b"".join(lines[:ORIGINAL_CASES])).hexdigest()
    full_digest = sha256(raw).hexdigest()
    if first_twenty_digest != EXPECTED_FIRST_20_SHA256:
        raise ValueError("first 20 records have an unexpected SHA-256 digest")
    if full_digest != EXPECTED_FULL_SHA256:
        raise ValueError("22-record corpus has an unexpected SHA-256 digest")

    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(lines, 1):
        try:
            decoded = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"line {line_number}: invalid JSON") from exc
        rows.append(_validate_row(decoded, line_number))

    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("case IDs must be unique")

    return rows, {
        "first_20_sha256": first_twenty_digest,
        "full_22_sha256": full_digest,
    }


def _expected(row: dict[str, Any]) -> tuple[int, bytes, bytes]:
    """Return the fixture's status/stdout/stderr triple."""

    return (
        row["exit"],
        bytes.fromhex(row["stdout_hex"]),
        bytes.fromhex(row["stderr_hex"]),
    )


def decode_strict(encoded: bytes, translation: bytes = IDENTITY_TRANSLATION) -> bytes:
    """Decode canonical padded Base64 under an alphabet translation.

    ``translation`` maps standard alphabet bytes to the candidate alphabet,
    exactly as used for encoding.  Inputs are written in the candidate
    alphabet, so they are translated back before decoding.  A successful
    decode is accepted only if re-encoding produces the original input; this
    rejects nonzero pad bits and other alternate spellings.

    ``ValueError`` is raised for invalid or noncanonical input.
    """

    try:
        raw = b64decode(encoded.translate(translation), validate=True)
        if b64encode(raw).translate(translation) != encoded:
            raise ValueError("noncanonical Base64 encoding")
        return raw
    except (Base64Error, ValueError) as exc:
        raise ValueError("invalid Base64") from exc


def _passes(row: dict[str, Any], translation: bytes) -> bool:
    """Compare one fixture row's expected and observed triples."""

    data = bytes.fromhex(row["input_hex"])
    expected = _expected(row)
    if row["op"] == "encode":
        actual = (0, b64encode(data).translate(translation), b"")
    else:
        try:
            actual = (0, decode_strict(data, translation), b"")
        except ValueError:
            actual = (1, b"", b"invalid\n")
    return actual == expected


def _swap(first: int, second: int) -> bytes:
    """Build a 256-byte translation table exchanging two alphabet symbols."""

    if not (0 <= first < 64 and 0 <= second < 64) or first == second:
        raise ValueError("a swap requires two distinct Base64 alphabet indices")
    return bytes.maketrans(
        bytes((ALPHABET[first], ALPHABET[second])),
        bytes((ALPHABET[second], ALPHABET[first])),
    )


def _suite_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Run every one-symbol transposition against *rows*."""

    missed = 0
    for first, second in combinations(range(64), 2):
        translation = _swap(first, second)
        if all(_passes(row, translation) for row in rows):
            missed += 1
    return {"cases": len(rows), "detected": TOTAL_PAIRS - missed, "missed": missed}


def _round_trip_counts(translation: bytes) -> dict[str, int]:
    """Count self and cross-alphabet one-byte round trips for all 256 values."""

    standard_self = 0
    swapped_self = 0
    standard_encode_swapped_decode = 0
    swapped_encode_standard_decode = 0
    for value in range(256):
        raw = bytes((value,))
        standard_encoded = b64encode(raw)
        swapped_encoded = standard_encoded.translate(translation)
        try:
            if decode_strict(standard_encoded) == raw:
                standard_self += 1
        except ValueError:
            pass
        try:
            if decode_strict(swapped_encoded, translation) == raw:
                swapped_self += 1
        except ValueError:
            pass
        try:
            if decode_strict(standard_encoded, translation) == raw:
                standard_encode_swapped_decode += 1
        except ValueError:
            pass
        try:
            if decode_strict(swapped_encoded) == raw:
                swapped_encode_standard_decode += 1
        except ValueError:
            pass
    return {
        "total": 256,
        "standard_self": standard_self,
        "swapped_self": swapped_self,
        "standard_encode_swapped_decode": standard_encode_swapped_decode,
        "swapped_encode_standard_decode": swapped_encode_standard_decode,
    }


def run(path: Path) -> dict[str, Any]:
    """Run the synthetic Python-only transposition experiment at ``path``.

    Args:
        path: JSONL file containing the exact 22-record ``base64-22`` corpus.

    Returns:
        A JSON-serialisable dictionary containing input digests, the standard
        baseline result, pair totals, per-suite detected/missed counts, the
        B/C one-byte example, and all-256 round-trip counts.  No input path is
        included in the result, keeping it deterministic and free of absolute
        filesystem names.

    Raises:
        ValueError: if the corpus is not the supplied, schema-valid fixture or
            if the standard alphabet fails its unmodified baseline.
    """

    corpus = Path(path)
    rows, digests = _load_rows(corpus)

    baseline_passed = all(_passes(row, IDENTITY_TRANSLATION) for row in rows)
    if not baseline_passed:
        raise ValueError("standard alphabet failed the unmodified baseline")

    bc_translation = _swap(1, 2)  # B/C, the pair used in the reference check.
    bc_example_input = bytes((4,))
    bc_example_standard = b64encode(bc_example_input)
    bc_example_swapped = bc_example_standard.translate(bc_translation)

    return {
        "experiment": "synthetic Python only",
        "input": {
            "first_20_cases": ORIGINAL_CASES,
            "full_22_cases": EXPECTED_CASES,
            **digests,
        },
        "baseline": {"alphabet": "standard", "cases": EXPECTED_CASES, "passed": True},
        "total_pairs": TOTAL_PAIRS,
        "suites": {
            "original_20": _suite_counts(rows[:ORIGINAL_CASES]),
            "expanded_22": _suite_counts(rows),
        },
        "bc_swap": {
            "pair": "B/C",
            "indices": [1, 2],
            "passes_original": all(_passes(row, bc_translation) for row in rows[:ORIGINAL_CASES]),
            "one_byte": {
                "input_hex": bc_example_input.hex(),
                "standard": bc_example_standard.decode("ascii"),
                "swapped": bc_example_swapped.decode("ascii"),
            },
        },
        "round_trips": _round_trip_counts(bc_translation),
    }


def main() -> None:
    """Print the default corpus experiment as deterministic sorted JSON."""

    default_path = Path(__file__).with_name("base64-22.jsonl")
    print(json.dumps(run(default_path), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
