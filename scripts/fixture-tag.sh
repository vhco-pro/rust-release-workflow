#!/usr/bin/env bash
set -euo pipefail

# Never push the test tag. Each job runs on a disposable checkout.
tag=v0.0.0-release-fixture
sha=$(git rev-parse HEAD)
git tag "$tag" "$sha"
GITHUB_REF_TYPE=tag GITHUB_REF_NAME="$tag" GITHUB_SHA="$sha" \
  python scripts/release.py "$@"
