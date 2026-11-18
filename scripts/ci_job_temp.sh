#!/usr/bin/env bash
# Job-local temporary storage for the ACE canonical Python CI; no root access.
set -euo pipefail

die() { echo "::error title=ACE CI temporary storage::$*" >&2; exit 1; }
root() {
  [[ -n "${RUNNER_TEMP:-}" && "${RUNNER_TEMP}" == 