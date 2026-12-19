"""Fetch four immutable upstream build inputs and prepare controlled variants."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

REV = "8848ef59dcb02ea04e4e2f64e2b7c172910a0c96"
URL = f"https://raw.githubusercontent.com/oryxonchain/rattleR/{REV}/kernel/"
PINS = {
    "src/lib.rt": "9458b4153185891de2416121d2f27c76ae45a47d6a07695ebbaab151aa1ee6e2",
    "specs/Lib.antt": "c2f2b401c63006b7d85cb49b43cad5e95cd48376e780c0fb3005d8bddfbbcd27",
    "proofs/Lib.antt": "2424b0c1ff7beb7598c10cd1ad5c12ba502e3e56764f34bdae0fcb9377bf81a4",
    "BUILD.bazel": "84289314f6fed783f965b8f7dedf18dcebc35fbbcf7ef340367ae7d233efdafe",
}
VARIANTS = ("original", "odd", "even_rule", "odd_with_rule")


def verify(data: bytes, name: str = "src/lib.rt") -> bytes:
    if hashlib.sha256(data).hexdigest() != PINS[name]:
        raise ValueError(f"unexpected upstream content in {name}")
    return data


def fetch(dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=False)
    for name in PINS:
        with urlopen(URL + name, timeout=45) as response:
            data = verify(response.read(100_000), name)
        path = dst / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as fp:
            fp.write(data)


def variant(source: bytes, mode: str) -> bytes:
    """Keep upstream unchanged on disk and derive each build afresh."""
    text = verify(source).decode("utf-8")
    if mode not in VARIANTS:
        raise ValueError(mode)
    if mode in ("odd", "odd_with_rule"):
        if text.count("q % 2 == 1") != 2:
            raise ValueError("expected exactly two parity checks")
        text = text.replace("q % 2 == 1", "q % 2 == 0")
    if mode in ("even_rule", "odd_with_rule"):
        for divisor, cap in [(6, 1500), (30, 300)]:
            marker = f"    ensures {{ result ≤ {cap} }}"
            if text.count(marker) != 1:
                raise ValueError("expected one output bound")
            tie = f"    ensures {{ s % {divisor} ≡ {divisor // 2} → result % 2 ≡ 0 }}"
            text = text.replace(marker, marker + "\n" + tie)
    return text.encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    fetch(args.destination)
    print(json.dumps({"revision": REV, "files": PINS}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
