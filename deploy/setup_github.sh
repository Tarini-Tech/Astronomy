#!/usr/bin/env bash
# GitHub protections for Tarini-Tech/Astronomy: open source, not open
# contribution. Nobody outside the org can change what is deployed.
#
#   PROJECT_ID=my-project WIF_PROVIDER=projects/N/locations/global/workloadIdentityPools/github/providers/panchang-engine \
#     deploy/setup_github.sh            # dry run: prints every API call
#   ... deploy/setup_github.sh --apply  # makes them (needs repo admin)
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
: "${WIF_PROVIDER:?set WIF_PROVIDER (printed by setup_gcp.sh)}"
R=repos/Tarini-Tech/Astronomy
REVIEWER_ID=9620169             # purvapande: gh api users/purvapande --jq .id

APPLY=0
[ "${1:-}" = "--apply" ] && APPLY=1
api() {   # api METHOD PATH [json-body]
  printf '+ gh api -X %s %s %s\n' "$1" "$2" "${3:-}"
  if [ "$APPLY" = 1 ]; then
    if [ -n "${3:-}" ]; then gh api -X "$1" "$2" --input - <<<"$3" >/dev/null
    else gh api -X "$1" "$2" >/dev/null; fi
  fi
}

echo "== Repository: squash merges only, no wiki, branches deleted after merge"
api PATCH "$R" '{"has_wiki":false,"has_projects":false,"allow_merge_commit":false,"allow_rebase_merge":false,"allow_squash_merge":true,"delete_branch_on_merge":true}'

echo "== Security: secret scanning + push protection, Dependabot, private reporting, CodeQL"
api PATCH "$R" '{"security_and_analysis":{"secret_scanning":{"status":"enabled"},"secret_scanning_push_protection":{"status":"enabled"}}}'
api PUT "$R/vulnerability-alerts"
api PUT "$R/automated-security-fixes"
api PUT "$R/private-vulnerability-reporting"
api PATCH "$R/code-scanning/default-setup" '{"state":"configured","query_suite":"default"}'

echo "== Actions: read-only token, cannot approve PRs, only pinned GitHub/Google actions"
api PUT "$R/actions/permissions/workflow" '{"default_workflow_permissions":"read","can_approve_pull_request_reviews":false}'
api PUT "$R/actions/permissions" '{"enabled":true,"allowed_actions":"selected","sha_pinning_required":true}'
api PUT "$R/actions/permissions/selected-actions" '{"github_owned_allowed":true,"verified_allowed":false,"patterns_allowed":["google-github-actions/auth@*","google-github-actions/setup-gcloud@*"]}'
api PUT "$R/actions/permissions/fork-pr-contributor-approval" '{"approval_policy":"all_external_contributors"}'

echo "== Ruleset on main: PR + passing tests, no force push, no deletion, no bypass"
api POST "$R/rulesets" '{
  "name": "main", "target": "branch", "enforcement": "active", "bypass_actors": [],
  "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
  "rules": [
    {"type": "deletion"}, {"type": "non_fast_forward"}, {"type": "required_linear_history"},
    {"type": "pull_request", "parameters": {"required_approving_review_count": 0,
      "dismiss_stale_reviews_on_push": true, "require_code_owner_review": false,
      "require_last_push_approval": false, "required_review_thread_resolution": true}},
    {"type": "required_status_checks", "parameters": {"strict_required_status_checks_policy": true,
      "required_status_checks": [{"context": "test"}]}}
  ]}'

echo "== Environment production: a reviewer approves every deploy; only main may deploy"
api PUT "$R/environments/production" "{\"reviewers\":[{\"type\":\"User\",\"id\":${REVIEWER_ID}}],\"prevent_self_review\":false,\"deployment_branch_policy\":{\"protected_branches\":false,\"custom_branch_policies\":true}}"
api POST "$R/environments/production/deployment-branch-policies" '{"name":"main","type":"branch"}'
api POST "$R/environments/production/variables" "{\"name\":\"GCP_PROJECT_ID\",\"value\":\"${PROJECT_ID}\"}"
api POST "$R/environments/production/variables" "{\"name\":\"GCP_WIF_PROVIDER\",\"value\":\"${WIF_PROVIDER}\"}"

echo
[ "$APPLY" = 1 ] && echo "Done." || echo "Dry run: nothing was changed. Re-run with --apply."
echo "Re-running --apply: the POSTs for the ruleset, branch policy and variables fail"
echo "if they already exist; change those in Settings instead."
