# Transfer the same requirements to two Base64 libraries

[The generator](generate.py) turns the first 20 digest-pinned [fixtures](../../research/base64-22.jsonl) into functions with literal Rattle postconditions. For each case the body calls the actual library. An AnTT proof tries to reuse the library's exact result clause. These requirements cover the mapped library values, including six rejections represented by `None`. The [separate process replay](../base64/README.md) checks exit status and output bytes.

The workshop uses `base64` and the `exact` clause. Coilback uses `coilback::base64` and the `value` clause. The argument and result literals are identical. The negative target deliberately demands `/w==` for byte 0xfb, where canonical Base64 requires `+w==`. Both projects must build the positive client and reject the wrong literal at the proof step.

To inspect the generated sources without a toolchain, create an empty directory and pass it to the generator.

```sh
directory=$(mktemp -d)
python3 native/clients/generate.py workshop "$directory"
cat "$directory/witness_cases/src/main.rt"
```

To run the full check on a trusted x86-64 Linux worker, use the [maximum experiment's setup](../max/README.md) and a new evidence directory.

```sh
native/clients/check.sh "$RATTLE" "$tools/client-evidence"
```

This fetches and builds the two exact revisions pinned in [check.sh](check.sh). Review those repositories and the script first. Only the generated clients, build diagnostics and binary hashes are retained. A failed proof on its own is inconclusive. Success on these examples cannot establish full RFC conformance.
