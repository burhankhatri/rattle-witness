# Native experiment 01 | Protocol to freeze before execution

**Design record**
This protocol was written before the implementation. See the [native maximum case](../native/max/README.md), [Base64 replay](../native/base64/README.md) and [workflow history](https://github.com/burhankhatri/rattle-witness/actions/workflows/native.yml) for execution evidence. The proposed independent evaluation has not been performed.

## Sources to pin

- [Rattle](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) at 3237c1496bb7566637d2bacf51c67d8c984d4e56. Start from the public [max example](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/separate/a/src/lib.rt) and its [specification](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/separate/a/specs/Lib.antt).
- [Workshop](https://github.com/pete-builds/rattle-workshop/tree/7fe0833797b8d9f3d199d0a8feda5ad44aa407fa/projects) at 7fe0833797b8d9f3d199d0a8feda5ad44aa407fa. Its Bazel module assumes a container path. Record any local path override and hash the resolved toolchain.
- [Coilback](https://github.com/iluebbe/coilback/tree/49cc8f4d2ae870c7ee5205b36151911dd74ccbbb) at 49cc8f4d2ae870c7ee5205b36151911dd74ccbbb. Use its [existing deliberate faults](https://github.com/iluebbe/coilback/blob/49cc8f4d2ae870c7ee5205b36151911dd74ccbbb/tests/bugs.py) as development controls only.

Read the [build guide](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source), [caller guidance](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL_DETAILS.md#checking-what-a-contract-says) and [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md). Use trusted reviewed sources, an isolated x86-64 Linux host with AVX2, private caches and no credentials. Budget 32 GiB for the source bootstrap. Never run received reports as scripts.

## Before implementation

- [ ] Fix the literal requirement max(1, 2) returns 2. Store the independent caller and its expected result in the protected harness. No imported implementation helpers may supply the expected value.
- [ ] Use a total, pure library function with two u8 arguments and a u8 result. The initial rule is equality to the larger argument. The revision allows any result at least as large as both arguments. Preserve totality, types, scope, termination and all other claims.
- [ ] Put the two predicates under unique names in reviewed specification modules. A library and the corresponding witness must use the same predicate, with the same imports. Record source paths, transitive definitions and build settings. Review the binding at the checker boundary. A text search cannot establish binding.
- [ ] Keep the independently expected literal separate from both predicates. Review the caller body to ensure it returns the actual function result. A decoy caller returning 2 directly must fail harness integrity checks.
- [ ] Freeze the compiler and harness hashes and time budget. Use separate, ordinary builds for the protected caller and a minimally constrained executable that exposes the library result. Never make the runtime observation depend on success of the original proof attempt.

## Four conditions

| Condition | Public claim | Body | Expected evidence |
|---|---|---|---|
| A | Exact maximum | Original | The independent caller obtains a final verdict for 2. The runtime probe observes 2. |
| B | Upper bound | Original | The implementation checks under the weaker rule. The probe observes 2. Record the original caller verdict separately. |
| C | Same upper bound | Always return 255 | The replacement verifies under precisely B's contract. The probe observes 255. |
| D | Exact maximum restored | First 255, then original | The bad body must never obtain the exact verdict. Restore and reproduce A from clean sources. |

For the chosen input, check both preconditions. In a separate AnTT check, show that the revised predicate holds at (1, 2, 255) and that the original predicate excludes (1, 2, 255). Check the predicates used by the library itself. The weak postcondition alone cannot tell a modular caller that it will receive exactly 255. A runtime observation of 255 is recorded separately from its permission.

**A confirmed result needs positive evidence.** Require A's checked literal, B and C's verified common claim, the concrete C observation, the predicate witness and a successful restoration. A build failure, timeout, missing lemma or changed import is not a counterexample. If B's protected caller still verifies, stop and inspect hidden assumptions, target identity and the binding of its claim before drawing any conclusion. For a lost-call example, require a checked old precondition and the negation of the revised one. Never execute outside a function's valid precondition.

## Second experiment

1. Keep the workshop's seeded comparison and negative controls. Map the fixture to the library result, not to an unproved CLI convention. For input 0xfb independently demand the bytes for +w==. For text Zh== require the library rejection value. CLI stderr and exit status remain runtime checks.
2. Check the unchanged contract and a semantically equivalent rewrite. In a local variant retain only the encoder's length and alphabet promises and keep the body unchanged. Test whether /w== is now permitted for 0xfb. Removing only one clause can leave an equivalent guarantee derivable from others.
3. For a separate joint edit swap B and C in the implementation and specification. The caller still demands BA== for 0x04. Report a result under the actual predicates or mark it unresolved. A change to a helper definition can matter even if the public clause text stays identical.
4. Repeat using a second library with a small binding adapter. Compare against hand-authored callers and the project's own tests. Record any project-specific branch needed by the comparison module.

## Evidence package for each run

Preserve the source commit plus local diff, platform, flags, configuration and tool revisions, manifest of transitive specifications, caller hash, input and literal result, target graph, build mode, axiom list, verdict evidence, stdout and stderr, artifact hashes, timeout policy, run identifier and tool exit status. Record stopwatch and resource data separately. For a CLI probe whose exit status carries its data, document that encoding before running it. A successful simulation, incremental check, unproved build or verification of a different artifact cannot certify the caller.

## Proposed evaluation after transfer

Prepare four cases per family across two libraries, two from each library. The twelve loss cases cover a weaker postcondition, a stronger precondition and a joint edit admitting a previously excluded output. The eight non-loss cases cover unchanged contracts with body-only edits and equivalent refactors. Four further cases invalidate evidence or prevent a conclusive check. Use fresh cases selected by someone independent after freezing the code. A designated reviewer holds labels until scoring. Preserve disputed labels and pause if an expected class cannot be substantiated.

Give each comparator the same host, code, cases and predeclared budget. Include existing project tests, a source comparison, mutation testing where supported, the manual caller and the proposed approach. Use one cold and five warm measurements per supported comparison. Record unsupported cases as assigned and unresolved, never as successes. Store one observation per row in evaluation-template.csv. The template contains column names only.

The provisional technical gate is at least 10 correct confirmations among 12 losses, zero false confirmations among eight non-losses and zero confirmations on the four invalid or incomplete runs. Show per-project counts and every missed example. These are engineering thresholds for a small designed corpus. A passed gate does not establish a population error rate.

Separately record setup time, ongoing authoring and review minutes, edits retained and a later independent run. Offer five voluntary trials after a native replay. Continue investment only if two unrelated maintainers reuse the check on a later change and identify work it saves. If there is no meaningful advantage over the handwritten approach, publish the example and stop.
