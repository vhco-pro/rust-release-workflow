# Repository instructions

Read the personal conventions at
https://github.com/vhco-pro/docs/blob/719ea4802750760f4d63fd99d6af057382a2eaa7/AGENTS.md
and follow the task routes there. For changes to this project, read
conventions/coding.md, conventions/testing.md, conventions/github-actions.md,
conventions/delivery.md, conventions/repository-security.md and
knowledge/shared-delivery.md at that revision.

## Product profile

The project publishes a reusable native Rust release workflow. The included
minimal Rust application is its executable test fixture.

## Local verification

Run `python3 -m unittest discover -s tests -p 'test_*.py'`,
`bash -n scripts/sign.sh` and `actionlint`. The hosted test workflow also
runs the release fixture on the five declared native targets.

## Repository maintenance

Use the [maintenance settings](.vh-adlc/maintenance.yaml) for this repository.
The owner has opted in to vh-adlc enabling the applicable GitHub security settings.
