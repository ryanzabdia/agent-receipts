#!/usr/bin/env bash
# Runs the receipt check in CI. Used by action.yml; works in any CI that sets the same variables.
#   CLAIMS          path to the claims file (default .receipts/claims.json)
#   BASE_INPUT      git ref to compare against (optional)
#   PR_BASE         the pull request's base commit (optional, used when BASE_INPUT is empty)
#   FAIL_ON         fail | review
#   REQUIRE_CLAIMS  true | false
#   ACTION_PATH     folder that holds this repository
# Writes the Markdown receipt to $RUNNER_TEMP/agent-receipt.md, appends it to the job summary,
# and sets the outputs `verdict` and `exit-code`.
set -u

CLAIMS="${CLAIMS:-.receipts/claims.json}"
OUT_DIR="${RUNNER_TEMP:-${TMPDIR:-/tmp}}"
RECEIPT="$OUT_DIR/agent-receipt.md"
OUTPUT_FILE="${GITHUB_OUTPUT:-/dev/null}"
SUMMARY_FILE="${GITHUB_STEP_SUMMARY:-/dev/null}"
PY="$(command -v python3 || command -v python)"

set_outputs() {
  echo "verdict=$1" >> "$OUTPUT_FILE"
  echo "exit-code=$2" >> "$OUTPUT_FILE"
}

if [ ! -f "$CLAIMS" ]; then
  if [ "${REQUIRE_CLAIMS:-false}" = "true" ]; then
    printf '<!-- agent-receipts -->\n### Receipt: missing\n\nNo claims file at `%s`. The agent must commit its claims with the change.\n' "$CLAIMS" > "$RECEIPT"
    cat "$RECEIPT" >> "$SUMMARY_FILE"
    set_outputs INVALID 3
  else
    echo "agent-receipts: no claims file at $CLAIMS, skipping."
    set_outputs SKIPPED 0
  fi
  exit 0
fi

BASE="${BASE_INPUT:-${PR_BASE:-}}"
ARGS=(check --format markdown --no-record --claims "$CLAIMS" --output "$RECEIPT" --fail-on "${FAIL_ON:-fail}")
if [ -n "$BASE" ]; then
  if ! git cat-file -e "$BASE^{commit}" 2>/dev/null; then
    echo "::warning title=agent-receipts::Base $BASE is not in the checkout. Use actions/checkout with fetch-depth: 0."
  fi
  ARGS+=(--base "$BASE")
fi

"$PY" "$ACTION_PATH/scripts/receipts.py" "${ARGS[@]}"
code=$?

verdict=INVALID
if [ -f "$RECEIPT" ]; then
  for v in PASS REVIEW FAIL; do
    if grep -q "^\*\*$v\*\*" "$RECEIPT"; then verdict=$v; fi
  done
  cat "$RECEIPT" >> "$SUMMARY_FILE"
  cat "$RECEIPT"
fi
set_outputs "$verdict" "$code"
exit 0
