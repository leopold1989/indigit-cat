#!/bin/bash
# Mac Symphony launcher with credential isolation for claims.
# Tracker token is exported for Symphony's GitHub adapter only.
# Claims token is verified in Keychain and must NOT be exported into this
# process (hooks load it themselves via Keychain; Codex never sees it).
set -euo pipefail

root="$(cd -- "$(dirname -- "$0")" && pwd -P)"
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

# Prefer repo-local workflow when launched from a checkout; allow override.
WORKFLOW="${INDIGIT_SYMPHONY_WORKFLOW:-$root/WORKFLOW.mac.md}"
export INDIGIT_CODEX_BIN="${INDIGIT_CODEX_BIN:-$(command -v codex || true)}"
export INDIGIT_SYMPHONY_ROOT="${INDIGIT_SYMPHONY_ROOT:-$HOME/symphony-workspaces/indigit-cat-mac}"

if [[ -z "${INDIGIT_CODEX_BIN}" || ! -x "${INDIGIT_CODEX_BIN}" ]]; then
  printf '%s\n' 'Configure INDIGIT_CODEX_BIN to a working Codex CLI.' >&2
  exit 1
fi

# Never leak a claims token into Symphony or Codex child environments.
unset INDIGIT_CLAIM_TOKEN || true

if [[ -z "${INDIGIT_TRACKER_TOKEN:-}" ]]; then
  if ! INDIGIT_TRACKER_TOKEN="$(/usr/bin/security find-generic-password -a "$(/usr/bin/id -un)" -s indigit-cat-symphony-github -w 2>/dev/null)"; then
    printf '%s\n' 'Add the indigit-cat-symphony-github item to the macOS login Keychain.' >&2
    exit 1
  fi
fi
if [[ ! "$INDIGIT_TRACKER_TOKEN" =~ ^(github_pat_|gh[pous]_)[A-Za-z0-9_]+$ ]]; then
  printf '%s\n' 'Enter a GitHub access token in the indigit-cat-symphony-github Keychain item.' >&2
  exit 1
fi
export INDIGIT_TRACKER_TOKEN

# Claims token stays in Keychain only (indigit-cat-symphony-claims).
if ! /usr/bin/security find-generic-password -a "$(/usr/bin/id -un)" -s indigit-cat-symphony-claims -w >/dev/null 2>&1; then
  printf '%s\n' 'Add the indigit-cat-symphony-claims Keychain item (Contents R/W on indigit-cat).' >&2
  exit 1
fi

if [[ "${1:-}" == "--check" ]]; then
  repo_api="https://api.github.com/repos/leopold1989/indigit-cat"
  url="$repo_api/issues?state=open&labels=symphony%3Apilot%2Cdispatch%3Aready%2Crun%3Amac&per_page=1"
  printf 'header = "Authorization: Bearer %s"\n' "$INDIGIT_TRACKER_TOKEN" | /usr/bin/curl --disable --config - --fail --silent --show-error --connect-timeout 10 --max-time 20 --header 'Accept: application/vnd.github+json' --output /dev/null "$url"
  printf '%s\n' 'GitHub Issues read access verified.'
  # Claims branch probe without exporting claims token into the shell env permanently.
  claim_tok="$(/usr/bin/security find-generic-password -a "$(/usr/bin/id -un)" -s indigit-cat-symphony-claims -w)"
  printf 'header = "Authorization: Bearer %s"\n' "$claim_tok" | /usr/bin/curl --disable --config - --fail --silent --show-error --connect-timeout 10 --max-time 20 --header 'Accept: application/vnd.github+json' --output /dev/null \
    "$repo_api/git/ref/heads/symphony-claims" || true
  unset claim_tok
  printf '%s\n' 'Claims Keychain item present (symphony-claims probe best-effort).'
  GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" git ls-remote --exit-code git@github.com:leopold1989/indigit-cat.git refs/heads/main
  "$INDIGIT_CODEX_BIN" login status
  exit 0
fi

if [[ $# -ne 0 ]]; then
  printf 'Usage: %s [--check]\n' "$0" >&2
  exit 2
fi

symphony_bin="${INDIGIT_SYMPHONY_BIN:-}"
if [[ -z "$symphony_bin" ]]; then
  if [[ -x "$root/bin/symphony" ]]; then
    symphony_bin="$root/bin/symphony"
  elif command -v symphony >/dev/null 2>&1; then
    symphony_bin="$(command -v symphony)"
  else
    printf '%s\n' 'Set INDIGIT_SYMPHONY_BIN to the Symphony executable.' >&2
    exit 1
  fi
fi

if [[ -n "${INDIGIT_SYMPHONY_LOGS:-}" ]]; then
  exec "$symphony_bin" \
    --i-understand-that-this-will-be-running-without-the-usual-guardrails \
    --logs-root "$INDIGIT_SYMPHONY_LOGS" \
    "$WORKFLOW"
fi
exec "$symphony_bin" \
  --i-understand-that-this-will-be-running-without-the-usual-guardrails \
  "$WORKFLOW"
