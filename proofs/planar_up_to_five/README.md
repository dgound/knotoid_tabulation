# Portable proof verification

## Related symmetry-table evidence

The final symmetry-up-to-reversal table and its finite-data evidence are documented in [`../symmetry_up_to_reversal/README.md`](../symmetry_up_to_reversal/README.md). This is a separate catalogue-table update; it does not alter or extend the 23-stage proof runner.

Run the complete suite or one package with:

```sh
./run.sh all /absolute/path/to/new-output
./run.sh four_pairs /absolute/path/to/new-output
./run.sh primeness /absolute/path/to/new-output
```

The output directory must be new or empty. Each declared stage runs in a
disposable copy of its package, with generated files retained between stages.
The runner records a log per stage, a `verification.json` summary, and only
fresh files declared by that stage's `expected_outputs` list. Original package
files are never used as output evidence.

On Linux, use Python 3.10 or newer. On macOS, `run.sh` uses an existing Podman
machine with at most 2 GiB of configured memory. It checks that the workspace
is mounted at the same absolute path in the VM; set `KNTOID_VM_ROOT` if it is
mounted beneath a different parent, and `KNTOID_VM` to select another machine.
The runner refuses to execute without Linux `RLIMIT_AS` and `RLIMIT_CPU` hard
limits. Every stage receives a 256 MiB address-space cap, a 120-second CPU cap,
and a 120-second wall-clock timeout; timed-out process groups are killed.

Dependencies needed by the proof scripts are included in the packages. The
four-pair checks recompute the affine-coloring counts and diagram comparisons.
The primeness package preserves its supplied DBC polynomial records as input
and independently reruns the supported checks; those supplied values are not
represented as freshly computed output. The accompanying proof notes state the
mathematical arguments. The scripts check their finite computations and stated
conditions; they are not a formal proof assistant or a machine proof of the
mathematical theorems.

The suite passed all 23 stages: 11 four-pair checks and 12 primeness checks
covering 1,137 catalogue entries. See [VALIDATION.md](VALIDATION.md) for the
observed counts. Catalogue entries are not necessarily distinct isotopy
classes. Each new run produces a fresh `verification.json`.
