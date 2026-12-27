# Published archives

Tests what the READMEs of `rattle-graph` and `rattle-linalg` say about installing v0.1.0, once both releases are public. It is the `consumer` part of [the release gate](../release/README.md), but Bazel downloads the two archives from GitHub.

[`overrides.MODULE.bazel`](overrides.MODULE.bazel) has the `archive_override` of each README. `check.sh` does this with it:

1. It downloads both archives from the URLs there, over HTTPS. The gate's `unpack.py` then compares them with [the hashes that the gate passed](../consumer/SHA256SUMS), before Bazel starts.
2. It adds the overrides to the consumer's `MODULE.bazel`, in a copy of the gate, and runs the copy's `check.sh`. So Bazel has to download both archives too, with the READMEs' `integrity` and `strip_prefix`. The gate proves both crates and the consumer, and runs `//:consumer_test`. `//refused` has to fail.
3. The gate also gives Bazel a registry with the same two modules. So this fails unless Bazel's `mod show_repo` printed both URLs.

Each README's snippet starts with `bazel_dep(name = "rattle")`, and Bazel takes that only once in a file. That's why only the overrides are here. The consumer has the `bazel_dep` lines already.

## Running it

You need what [the release gate](../release/README.md#running-it) needs, and curl. From the repository's root:

```sh
ci/published/check.sh /path/to/rattle-clone --jobs=2
```

Bazel doesn't download a file if it already has one with that hash, as it may after a run of the release gate. A new runner in CI has none.

To test the script itself, with stand-ins for Bazel and curl, so that it downloads nothing and checks no proof:

```sh
python3 -m unittest tests.test_published_archives
```

Nothing here reads the projects' READMEs. To compare the overrides with them, in bash:

```sh
blocks() { sed -n '/^archive_override(/,/^)/p' "$@"; }
diff <(blocks ci/published/overrides.MODULE.bazel) <(blocks /path/to/rattle-graph/README.md /path/to/rattle-linalg/README.md)
```

## In CI

[The workflow](../../.github/workflows/published.yml) runs when a push to `ci/source-toolchain` changes it or this folder. The push that adds them does that too, so both releases have to be public by then. No other workflow runs for these files, and the gates' files don't run this one.

It uses the compiler that `bootstrap.yml` cached, and fails if that cache has expired.

## What a pass doesn't show

- It covers one Rattle commit and x86-64 Linux, and what [the release gate says of its consumer](../release/README.md#what-a-pass-doesnt-show) holds here too.
- The archives' own tests don't run again. The release gate ran them, on files with the same hashes.
- It shows what GitHub served at that time.
