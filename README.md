# Rust release workflow

Build and publish a Rust CLI from an exact, existing Git tag. The reusable
workflow repeats Rust CI, builds natively on each configured platform, assembles
a CycloneDX dependency SBOM and checksums, and optionally publishes a signed
GitHub Release.

## Consumer configuration

The caller checks out no code before invoking the reusable workflow. Each job
checks out the source identified by the tag event or manual tag selection. Use
the published full commit SHA for the workflow and its `implementation-ref`
input. The latter identifies the same revision of the release helper scripts.

The shared-component convention normally places release scripts in a standalone
composite action. The four-repository Rust suite retains these scripts in the
reusable workflow repository. The explicit `implementation-ref` supplies the
exact helper revision to a secondary checkout. The application template checks
that this SHA equals the workflow pin.

A caller needs a committed `Cargo.lock`, pinned `rust-toolchain.toml`, `LICENSE`,
and this release configuration in the repository root:

```toml
binary = "my-app"

[[targets]]
runner = "ubuntu-24.04"
triple = "x86_64-unknown-linux-gnu"
```

The `binary` must be a Cargo binary. Enable any of these native targets by
adding its runner and triple to `release.toml`. A selected target is tested on its
native runner before the release build.

| Runner | Rust target |
| --- | --- |
| ubuntu-24.04 | x86_64-unknown-linux-gnu |
| ubuntu-24.04-arm | aarch64-unknown-linux-gnu |
| macos-15 | aarch64-apple-darwin |
| macos-15-intel | x86_64-apple-darwin |
| windows-2025 | x86_64-pc-windows-msvc |

The repository's `dist/`, `artifacts/`, and `.release-component/` paths are
reserved by the workflow. The built executable must return its embedded release
version through `--version`. The build sets the `RELEASE_VERSION` environment
variable to the exact tag without `v`; the application can consume it with
`option_env!("RELEASE_VERSION")`.

## Caller workflow

```yaml
name: Rust CD
on:
  push:
    tags: ['v*.*.*']
  workflow_dispatch:
permissions: {}
jobs:
  release:
    permissions:
      contents: write
    uses: vhco-pro/rust-release-workflow/.github/workflows/rust-release.yml@a7c945baccc2ba209854051f618424c4678ca33e # v0.1.0
    with:
      implementation-ref: a7c945baccc2ba209854051f618424c4678ca33e
      publish: ${{ vars.RUST_RELEASE_ENABLED == 'true' }}
      signing-fingerprint: ${{ vars.RELEASE_SIGNING_FINGERPRINT }}
    secrets:
      pgp-private-key: ${{ secrets.PGP_PRIVATE_KEY }}
```

When updating the workflow, update both SHA references together to the commit of
the same published [release](https://github.com/vhco-pro/rust-release-workflow/releases).

Rehearsal is the default (`publish: false`). It validates the tag, runs the same
CI and native packaging path, renders release notes and leaves the assembled
unsigned artifacts in the `rust-release-unsigned` workflow artifact. No signing
credential is needed.

To publish, configure `PGP_PRIVATE_KEY` as an ASCII-armored private key that can
sign without interactive pinentry and `RELEASE_SIGNING_FINGERPRINT` as the
uppercase fingerprint of the primary key. Enable publishing only when the
signing identity is configured. The publishing job verifies the checksum
manifest, signs it with the approved fingerprint, and calls the shared release
action once. Existing releases are handled according to the shared release
action's exact-file-set contract.

The named `source-scan` boolean and `min-line-coverage` string inputs can
configure the repeated Rust CI. The defaults are `false` and `'80'`.

The `tag` and `release-url` workflow outputs report the validated tag and the
published release, respectively. `release-url` is empty on rehearsal.

## Verification

Run `python3 -m unittest discover -s tests -p 'test_*.py'` for local contract
checks and `actionlint` for workflow syntax. The hosted release gate checks the
fixture project, runs native builds across the five targets, stages their actual
archives with the generated SBOM and verifies checksums signed by an isolated,
disposable test key. The fixture's local tag is never pushed.

The [v0.1.0 release gate](https://github.com/vhco-pro/rust-release-workflow/actions/runs/50425339153)
passed all five native package jobs, artifact staging, signing and component
publication.

License: Apache-2.0.
