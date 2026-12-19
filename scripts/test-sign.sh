#!/usr/bin/env bash
set -euo pipefail

# A synthetic key is generated in temporary storage for this fixture only.
fixture_keyring=$(mktemp -d "${RUNNER_TEMP:?}/fixture-keyring.XXXXXX")
export GNUPGHOME="$fixture_keyring"
cleanup() {
  gpgconf --kill gpg-agent || true
  rm -r -- "$fixture_keyring"
}
trap cleanup EXIT

gpg --batch --passphrase '' --quick-generate-key 'Rust workflow test <fixture@example.invalid>' ed25519 sign 0
fingerprint=$(gpg --batch --with-colons --list-secret-keys |
  awk -F: '$1 == "fpr" { print $10; exit }')
PGP_PRIVATE_KEY=$(gpg --batch --armor --export-secret-keys "$fingerprint")
export PGP_PRIVATE_KEY
RELEASE_SIGNING_FINGERPRINT="$fingerprint" bash scripts/sign.sh
unset PGP_PRIVATE_KEY
(cd dist && sha256sum --check checksums.txt && gpg --batch --verify checksums.txt.asc checksums.txt)
