#!/usr/bin/env bash
set -euo pipefail

: "${PGP_PRIVATE_KEY:?A release signing key is required}"
: "${RELEASE_SIGNING_FINGERPRINT:?The approved signing fingerprint is required}"

GNUPGHOME=$(mktemp -d "${RUNNER_TEMP:?}/rust-signing.XXXXXX")
export GNUPGHOME
cleanup() {
  local status=0
  gpgconf --kill gpg-agent || status=$?
  rm -r -- "$GNUPGHOME" || status=$?
  return "$status"
}
trap cleanup EXIT

printf '%s\n' "$PGP_PRIVATE_KEY" | gpg --batch --import
unset PGP_PRIVATE_KEY
fingerprint=$(gpg --batch --with-colons --list-secret-keys |
  awk -F: '$1 == "sec" { primary = 1; next } primary && $1 == "fpr" { print $10; primary = 0 }')
[[ "$fingerprint" =~ ^([0-9A-F]{40}|[0-9A-F]{64})$ ]]
[[ "$fingerprint" == "$RELEASE_SIGNING_FINGERPRINT" ]]

cd dist
sha256sum --check checksums.txt
gpg --batch --pinentry-mode loopback --local-user "$fingerprint" \
  --armor --detach-sign --output checksums.txt.asc checksums.txt
gpg --batch --verify checksums.txt.asc checksums.txt
