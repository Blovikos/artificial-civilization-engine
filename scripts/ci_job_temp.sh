#!/usr/bin/env bash
# ACE canonical Python CI: job-exclusive disk-backed temporary storage.
set -euo pipefail
die() { echo "::error title=ACE CI temp storage::$*" >&2; exit 1; }
root() {
  [[ -n "${RUNNER_TEMP:-}" && "$RUNNER_TEMP" == /* && -d "$RUNNER_TEMP" && ! -L "$RUNNER_TEMP" ]] ||
    die "RUNNER_TEMP must be an existing absolute non-symlink directory"
  local r
  r="$(realpath -e -- "$RUNNER_TEMP")"
  [[ "$r" != / && "$r" != /tmp && "$r" != /var/tmp ]] || die "Unsafe RUNNER_TEMP: $r"
  printf '%s\n' "$r"
}
mount_check() {
  local r="$1" source fstype
  source="$(findmnt -T "$r" -n -o SOURCE)" || die "findmnt cannot inspect $r"
  fstype="$(findmnt -T "$r" -n -o FSTYPE)" || die "findmnt cannot inspect $r"
  case "$fstype" in ext4|xfs|btrfs) ;; *) die "Expected disk-backed filesystem, found $fstype ($source) at $r" ;; esac
  [[ "$source" == /dev/* && -w "$r" ]] || die "Not a writable block-backed mount: $r ($source)"
  echo "ACE_CI_MOUNT runner=${RUNNER_NAME:-unknown} root=$r source=$source fstype=$fstype"
}
capacity() {
  local r="$1" free_bytes free_inodes need_bytes need_inodes
  free_bytes="$(df -B1 --output=avail -- "$r" | tail -n 1 | tr -d ' ')"
  free_inodes="$(df -i --output=iavail -- "$r" | tail -n 1 | tr -d ' ')"
  [[ "$free_bytes" =~ ^[0-9]+$ && "$free_inodes" =~ ^[0-9]+$ ]] || die "Cannot measure free bytes/inodes"
  # Conservative initial reserve for two concurrent jobs, not a measured peak.
  need_bytes="${ACE_CI_MIN_AVAILABLE_BYTES:-17179869184}"   # 16 GiB
  need_inodes="${ACE_CI_MIN_AVAILABLE_INODES:-100000}"
  [[ "$need_bytes" =~ ^[0-9]{1,17}$ && "$need_inodes" =~ ^[0-9]{1,15}$ ]] || die "Invalid capacity thresholds"
  echo "ACE_CI_CAPACITY runner=${RUNNER_NAME:-unknown} free_bytes=$free_bytes free_inodes=$free_inodes required_bytes=$need_bytes required_inodes=$need_inodes"
  (( free_bytes >= need_bytes && free_inodes >= need_inodes )) ||
    die "ENOSPC capacity preflight failed before pytest; inspect disk, inode and concurrent jobs"
}
identity() {
  [[ "${GITHUB_RUN_ID:-}" =~ ^[0-9]+$ && "${GITHUB_RUN_ATTEMPT:-}" =~ ^[0-9]+$ &&
    "${GITHUB_JOB:-}" =~ ^(paid-food-fast|test)$ && "${ACE_PYTHON_VERSION:-}" =~ ^3\.(11|12)$ ]] ||
    die "Unexpected run, attempt, job or Python identity"
  printf '%s:%s:%s:%s\n' "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$GITHUB_JOB" "$ACE_PYTHON_VERSION"
}
safe_candidate() {
  local r="$1" p="$2" resolved
  [[ -n "$p" && "$p" == /* && -d "$p" && ! -L "$p" ]] || die "Unsafe or missing job temp"
  resolved="$(realpath -e -- "$p")"
  [[ "$(dirname -- "$resolved")" == "$r" && "$(basename -- "$resolved")" == ace-ci-job-* ]] ||
    die "Refusing removal outside own runner temp root"
  [[ "$(stat -c %u -- "$resolved")" == "$(id -u)" &&
     "$(stat -c %d -- "$resolved")" == "$(stat -c %d -- "$r")" ]] ||
    die "Refusing removal: owner or device mismatch"
  [[ -f "$resolved/.ace-ci-owner" && ! -L "$resolved/.ace-ci-owner" ]] ||
    die "Refusing removal: marker missing or symlink"
}
current_candidate() {
  safe_candidate "$1" "${ACE_CI_TMPDIR:-}"
  [[ "$(<"$ACE_CI_TMPDIR/.ace-ci-owner")" == "$(identity)" ]] ||
    die "Refusing removal of temp owned by another run/job/matrix"
}
snapshot() {
  local stage="$1" r="$2"
  echo "ACE_CI_SNAPSHOT stage=$stage runner=${RUNNER_NAME:-unknown} job=${GITHUB_JOB:-unknown} python=${ACE_PYTHON_VERSION:-unknown} run=${GITHUB_RUN_ID:-unknown}"
  findmnt -T "$r" -n -o TARGET,SOURCE,FSTYPE
  df -hT -- "$r" /tmp
  df -i -- "$r" /tmp
  if [[ -n "${ACE_CI_TMPDIR:-}" && -d "$ACE_CI_TMPDIR" ]]; then du -sh -- "$ACE_CI_TMPDIR" || true; fi
  if [[ -d /tmp/pytest-of-runner ]]; then du -sB1 -- /tmp/pytest-of-runner || true
  else echo "ACE_CI_LEGACY_TMP /tmp/pytest-of-runner absent"; fi
}
case "${1:-}" in
  init)
    r="$(root)"; mount_check "$r"; capacity "$r"; snapshot before-init "$r"
    owner="$(identity)"
    dir="$(mktemp -d -- "$r/ace-ci-job-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}-${GITHUB_JOB}-XXXXXXXX")"
    chmod 700 -- "$dir"
    printf '%s\n' "$owner" > "$dir/.ace-ci-owner"; chmod 600 -- "$dir/.ace-ci-owner"
    [[ -n "${GITHUB_ENV:-}" ]] || die "Missing GITHUB_ENV"
    {
      printf 'ACE_CI_TMPDIR=%s\n' "$dir"
      printf 'TMPDIR=%s\n' "$dir"
      printf 'TEMP=%s\n' "$dir"
      printf 'TMP=%s\n' "$dir"
    } >> "$GITHUB_ENV"
    echo "ACE_CI_CREATED runner=${RUNNER_NAME:-unknown} path=$dir owner=$owner"
    ;;
  check)
    r="$(root)"; mount_check "$r"; current_candidate "$r"; capacity "$r"
    ;;
  snapshot)
    r="$(root)"; snapshot "${2:-manual}" "$r"
    ;;
  run)
    shift; (($# > 0)) || die "run requires a command"
    r="$(root)"; mount_check "$r"; current_candidate "$r"; capacity "$r"
    [[ "${TMPDIR:-}" == "$ACE_CI_TMPDIR" && "${TMP:-}" == "$ACE_CI_TMPDIR" &&
       "${TEMP:-}" == "$ACE_CI_TMPDIR" ]] || die "TMPDIR/TMP/TEMP mismatch"
    snapshot before-pytest "$r"
    "$@" &
    child=$!
    ( while kill -0 "$child" 2>/dev/null; do
        sleep 30; kill -0 "$child" 2>/dev/null || break
        snapshot during-pytest "$r" || true
      done ) &
    monitor=$!
    set +e; wait "$child"; status=$?; set -e
    kill "$monitor" 2>/dev/null || true
    wait "$monitor" 2>/dev/null || true
    snapshot after-pytest "$r"
    exit "$status"
    ;;
  cleanup)
    [[ -n "${ACE_CI_TMPDIR:-}" ]] || { echo "ACE_CI_CLEANUP no initialized job temp"; exit 0; }
    r="$(root)"; current_candidate "$r"; snapshot before-cleanup "$r"
    target="$ACE_CI_TMPDIR"
    rm -rf --one-file-system -- "$target"
    [[ ! -e "$target" && ! -L "$target" ]] || die "Job temp cleanup incomplete"
    echo "ACE_CI_CLEANUP removed=$target"; snapshot after-cleanup "$r"
    ;;
  stale-list)
    r="$(root)"; mount_check "$r"
    echo "ACE_CI_STALE_LIST DRY RUN: older than 48 hours; check GitHub completion first"
    find "$r" -mindepth 1 -maxdepth 1 -type d -name 'ace-ci-job-*' -mmin +2880 -print
    ;;
  stale-remove)
    r="$(root)"; mount_check "$r"
    target="${2:-}"; safe_candidate "$r" "$target"
    owner="$(cat -- "$target/.ace-ci-owner")"
    [[ "$owner" =~ ^[0-9]+:[0-9]+:(paid-food-fast|test):3\.(11|12)$ ]] ||
      die "Unexpected stale owner marker"
    [[ "${ACE_CI_STALE_CONFIRMED_RUN_ID:-}" == "${owner%%:*}" &&
       "${ACE_CI_STALE_CONFIRMED_COMPLETED:-}" == yes ]] ||
      die "Requires matching verified completed GitHub run ID and explicit confirmation"
    [[ -n "$(find "$target" -maxdepth 0 -mmin +2880 -print)" ]] ||
      die "Stale candidate is less than 48 hours old"
    echo "ACE_CI_STALE_REMOVE completed run verified externally: $owner $target"
    rm -rf --one-file-system -- "$target"
    ;;
  *) die "Usage: $0 init|check|snapshot STAGE|run CMD...|cleanup|stale-list|stale-remove PATH" ;;
esac
