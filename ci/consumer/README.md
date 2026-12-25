# Consumer test

A separate Bazel module that uses `rattle_graph` and `rattle_linalg` as a stranger would, from the Rattle on Legs registry. It has no source or patch of either.

`check.sh` builds these with proofs, and then runs `//:consumer_test`:

| Target | What it is |
|---|---|
| `@rattle_graph//:csr` | The published crate with `row_degree` |
| `@rattle_linalg//dense:dense` | The published crate with `matvec` |
| `//:consumer` | Calls both. Its `product` is proved from `matvec`'s contract, and its `out_degree` is only proved total. |

Neither package sets a `visibility`. Rattle's `rattle_library` makes a crate public by default, so other modules can use both.

## Running it

You need what [Rattle needs](https://github.com/anthropics/rattle), Bazelisk as `bazel`, and a clone of Rattle at the commit in `check.sh`, in which `rattle/bootstrap.sh` has built the compiler. From the repository's root:

```sh
ci/consumer/check.sh /path/to/rattle-clone --jobs=2
```

Bazel keeps results between runs. For a clean one, first run `bazel --ignore_all_rc_files clean --expunge` in this folder.

[The workflow](../../.github/workflows/consumer.yml) does the same on a new runner, with the compiler that `bootstrap.yml` cached. It fails if that cache has expired.

## Checking v0.1.0

1. Once the registry has 0.1.0, set both versions in `MODULE.bazel` to `0.1.0`.
2. If the releases need another Rattle commit, change it in `check.sh`, and the commit, hash and cache key in the workflow. `bootstrap.yml` has to build that compiler first.
3. Run `check.sh`, or push to `ci/source-toolchain`. `mod show_repo` prints each archive's URL and integrity, so compare those with the release's.

To check a release's archive before the registry has it, replace that package's `single_version_override` with this. Each module is in its repository's `native/` folder:

```starlark
archive_override(
    module_name = "rattle_graph",
    integrity = "sha256-...",
    strip_prefix = "rattle-graph-0.1.0/native",
    urls = ["https://github.com/0xR3da/rattle-graph/archive/refs/tags/v0.1.0.tar.gz"],
)
```

## What a pass doesn't show

- It covers these two versions, one Rattle commit and x86-64 Linux.
- The tests run a few values. The packages' own tests are proved with their crates, but not run here.
- The registry is trusted to keep serving the same files, since there is no lockfile.
