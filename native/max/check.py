"""Check a fixed Rattle experiment on an isolated, trusted Linux worker."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from rattle_witness import caller, records
from rattle_witness.snapshot import snapshot

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
PIN = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
BASE = REPO / "examples/max/base.json"
POSITIVE = (
    "exact",
    "weak_original",
    "weak_constant",
    "exact_caller",
    "exact_probe",
    "weak_original_probe",
    "weak_constant_probe",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_sources() -> None:
    expectation = records.loads(BASE.read_bytes())
    for crate, client in [("exact", "exact_caller"), ("weak_original", "weak_caller")]:
        caller.generate(expectation, (1, 2), crate=crate, directory=ROOT / client, check=True)
    for left, right in [("exact", "exact_bad"), ("weak_original", "weak_constant")]:
        spec = Path("specs/Lib.antt")
        if (ROOT / left / spec).read_bytes() != (ROOT / right / spec).read_bytes():
            raise ValueError(f"{left} and {right} differ in their predicate definitions")

    def signature_and_body(crate: str) -> tuple[str, str]:
        text = (ROOT / crate / "src/lib.rt").read_text()
        declaration, separator, body = text.partition("\n{\n")
        if not separator or "#[total]" not in declaration:
            raise ValueError(f"{crate} lacks the expected total function")
        return declaration[declaration.index("#[total]") :], body

    exact, original = signature_and_body("exact")
    weak, again = signature_and_body("weak_original")
    if again != original:
        raise ValueError("original and weakened bodies differ")
    if signature_and_body("weak_constant") != (weak, "    255\n}\n"):
        raise ValueError("the alternative must change only the weak body")
    if signature_and_body("exact_bad") != (exact, "    255\n}\n"):
        raise ValueError("the negative control must change only the exact body")
    for crate in (*POSITIVE, "weak_caller", "exact_bad"):
        rule = (ROOT / crate / "BUILD.bazel").read_text()
        if re.search(r"\b(?:proved|unproved|axioms|cc_deps|rust_deps)\s*=", rule):
            raise ValueError(f"unexpected proof or foreign-code override in {crate}")
    for stem in ("exact", "weak_original", "weak_constant"):
        probe = (ROOT / (stem + "_probe") / "src/main.rt").read_text()
        if f"use {stem}::max;" not in probe or "max(1, 2)" not in probe:
            raise ValueError(f"wrong runtime probe for {stem}")
    print("Matched both generated callers, predicate copies and probe bindings.", flush=True)


def check_diagnostic(target: str, output: str) -> bool:
    """Reject setup, parsing, dependency and infrastructure failures as controls."""
    theorem = f"Checking the theorem of //{target}:{target} failed"
    if theorem not in output:
        return False
    if target == "weak_caller":
        return (
            "known.max.ensures.value" in output
            and "Path ℕ known.max.result 2" in output
            and "1 ≤ known.max.result × 2 ≤ known.max.result" in output
        )
    if target == "exact_bad":
        return (
            "goal returns" in output
            and "specs.exact_max x y result" in output
            and "result = 255" in output
            and "the goal does not follow" in output
        )
    return False


def native(module: Path, out: Path) -> None:
    module = module.resolve(strict=True)
    rev = subprocess.check_output(["git", "-C", module, "rev-parse", "HEAD"], text=True).strip()
    if rev != PIN:
        raise ValueError("unexpected Rattle checkout revision")
    compiler = module / "build/rattle"
    out.mkdir(parents=True, exist_ok=False)
    flags = [
        "bazel",
        "--batch",
        "build",
        "--color=no",
        "--jobs=2",
        "--keep_going",
        f"--override_module=rattle={module}",
    ]
    if os.environ.get("RATTLE_DISK_CACHE"):
        flags.append("--disk_cache=" + os.environ["RATTLE_DISK_CACHE"])
    events = []
    manifest = {
        "format": "rattle-witness/native-max/v1",
        "rattle": rev,
        "compiler_sha256": digest(compiler),
        "project": subprocess.check_output(
            ["git", "-C", REPO, "rev-parse", "HEAD"], text=True
        ).strip(),
        "requirement_sha256": digest(BASE),
        "sources": {
            str(p.relative_to(ROOT)): digest(p)
            for p in sorted(ROOT.rglob("*"))
            if p.is_file()
            and not any(s.startswith("bazel-") for s in p.relative_to(ROOT).parts)
            and (p.suffix in {".rt", ".antt", ".bazel"} or p.name in {".bazelrc", ".bazelversion"})
        },
        "events": events,
        "complete": False,
    }

    def save() -> None:
        (out / "evidence.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")

    def build(name: str, targets: tuple[str, ...], *, negative: bool = False) -> None:
        argv = [*flags, *(f"//{t}:{t}" for t in targets)]
        log = out / f"{name}.log"
        print("Building", " ".join(targets), flush=True)
        with log.open("wb") as stream:
            status = subprocess.run(
                argv, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, timeout=2400, check=False
            ).returncode
        output = log.read_text(errors="replace")
        events.append(
            {
                "kind": "build",
                "targets": targets,
                "negative": negative,
                "status": status,
                "log_sha256": digest(log),
            }
        )
        save()
        if negative:
            print(output[-4500:])
            if status != 1 or not check_diagnostic(targets[0], output):
                raise ValueError(f"{name} did not produce the expected proof rejection")
        elif status:
            print(output[-14000:], file=sys.stderr)
            raise ValueError(f"{name} did not build")
        else:
            print(output[-650:])

    def probe(target: str, expected: int) -> int:
        path = ROOT / "bazel-bin" / target / target
        run = subprocess.run([path], capture_output=True, timeout=10, check=False)
        observed = {
            "kind": "execution",
            "target": target,
            "sha256": digest(path),
            "exit": run.returncode,
            "stdout": run.stdout.hex(),
            "stderr": run.stderr.hex(),
        }
        events.append(observed)
        save()
        print(json.dumps(observed, sort_keys=True))
        if run.returncode != expected or run.stdout or run.stderr:
            raise ValueError(f"unexpected behavior from {target}")
        return run.returncode

    save()
    build("positive", POSITIVE)
    observed_results = {}
    for name, status in (
        ("exact_caller", 2),
        ("exact_probe", 2),
        ("weak_original_probe", 2),
        ("weak_constant_probe", 255),
    ):
        observed_results[name] = probe(name, status)
    build("weak-caller", ("weak_caller",), negative=True)
    build("bad-exact-body", ("exact_bad",), negative=True)
    build("restore", ("exact", "exact_caller", "exact_probe"))
    probe("exact_probe", 2)
    # Project the two directly checked candidate values onto the CLI format.
    # These finite permissions are specified here. They are not extracted by a parser.
    for name in ("exact", "weak_original", "weak_constant"):
        record = snapshot(
            "max",
            inputs=[(1, 2)],
            outputs=[2, 255],
            permits=lambda _args, y: y == 2 or name != "exact",
            observe=lambda _args: observed_results[name + "_probe"],
        )
        (out / (name + ".json")).write_bytes(record)
    manifest["complete"] = True
    save()
    print("PASS native max. Exact caller, two rejected controls and three probes matched.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--static-only", action="store_true")
    group.add_argument("--rattle", type=Path, help="pinned Rattle module root")
    parser.add_argument("--out", type=Path, default=REPO / "out/max")
    args = parser.parse_args()
    try:
        check_sources()
        if args.static_only:
            print("Checked source only. No native verdict.")
        else:
            native(args.rattle, args.out.resolve())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"Incomplete maximum experiment: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
