# Protect one call independently

Start with an example reviewed outside the proposed code change. The entry for `max(1, 2)` in [the baseline](../examples/max/base.json) allows only 2. Use that same file when testing a different implementation.

## Generate the client

With the Python package installed, create an unused directory inside a local Rattle Bazel module. For this example the module must already have a library at `//exact:exact` that exports `max`.

```sh
rattle-witness caller examples/max/base.json --crate exact --args 1 2 --out native/max/new_client
```

The generator creates a manual Bazel binary, a Rattle caller with its own literal postcondition and an AnTT proof that tries to reuse the library's anonymous equality clause. It does not execute code or consult the proposed implementation.

The current template covers total functions taking one to three u8 arguments and returning a u8. It assumes a direct library import, an anonymous result-equality postcondition and a matching Rattle-generated call fact. It uses the single permitted value in the selected case. An excluded call, conflicting observation or non-singleton permission set is rejected. The output directory name becomes the Bazel target and must be a short lowercase identifier.

## Detect a decoy or changed expectation

These two callers are committed to the study and generated from the same requirement. From the repository root, check their contents without modifying any files.

```sh
rattle-witness caller examples/max/base.json --crate exact --args 1 2 --out native/max/exact_caller --check
rattle-witness caller examples/max/base.json --crate weak_original --args 1 2 --out native/max/weak_caller --check
```

Changing the body to return the literal directly, adding a file, changing the dependency or editing the proof makes the source check fail. Protect the baseline, generator and workflow in code review. This consistency check cannot defend against changes to all three.

## Verify the requirement

Use the [native experiment](../native/max/README.md) to run the pinned Rattle toolchain on trusted sources. A passing source check only establishes that the expected files match. A failed proof may mean the proof template was unsuitable, a supporting lemma was absent, or the postcondition changed. The native example checks the exact and weak predicates directly and runs an alternative body to distinguish these possibilities. It makes no general claim about arbitrary Rattle code.
