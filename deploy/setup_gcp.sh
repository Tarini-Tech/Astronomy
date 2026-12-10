#!/usr/bin/env bash
# One-time GCP setup for the panchang-engine Cloud Run service.
#
#   PROJECT_ID=my-project deploy/setup_gcp.sh            # dry run: prints every command
#   PROJECT_ID=my-project deploy/setup_gcp.sh --apply    # runs them
#
# Run it as a project owner. Safe to re-run: existing resources are kept.
# What it creates (nothing else gets access to anything):
#   panchang-engine-run@     the service's identity; holds no roles at all
#   panchang-engine-deploy@  used only by GitHub Actions through WIF: push to the
#                            AR repo, deploy this one service, act as run@,
#                            mint identity tokens as smoke@. No setIamPolicy,
#                            so a deploy can never make the service public.
#   panchang-engine-smoke@   run.invoker on this service, for the smoke test
#   WIF pool "github" / provider "panchang-engine": accepts only GitHub's
#     OIDC tokens for Tarini-Tech/Astronomy (by numeric id), ref main,
#     environment production.
#   The service itself, created private with Google's hello image, so the
#     first CI deploy is an ordinary update.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
REGION=asia-south1
SERVICE=panchang-engine
REPO=panchang-engine
POOL=github
PROVIDER=panchang-engine
GH_REPO=Tarini-Tech/Astronomy
GH_REPO_ID=1384096385          # gh api repos/Tarini-Tech/Astronomy --jq .id
GH_OWNER_ID=323899915          # gh api orgs/Tarini-Tech --jq .id
RUN_SA=panchang-engine-run@${PROJECT_ID}.iam.gserviceaccount.com
DEPLOY_SA=panchang-engine-deploy@${PROJECT_ID}.iam.gserviceaccount.com
SMOKE_SA=panchang-engine-smoke@${PROJECT_ID}.iam.gserviceaccount.com

APPLY=0
[ "${1:-}" = "--apply" ] && APPLY=1

run() {
  printf '+ %s\n' "$*"
  if [ "$APPLY" = 1 ]; then "$@"; fi
}
exists() { [ "$APPLY" = 1 ] && "$@" >/dev/null 2>&1; }

PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
G=(--project="$PROJECT_ID")

echo "== APIs"
run gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  iamcredentials.googleapis.com sts.googleapis.com containerscanning.googleapis.com "${G[@]}"

echo "== Artifact Registry repo (vulnerability scanning on push)"
exists gcloud artifacts repositories describe "$REPO" --location="$REGION" "${G[@]}" || \
  run gcloud artifacts repositories create "$REPO" --repository-format=docker \
    --location="$REGION" --description="panchang-engine images" "${G[@]}"

echo "== Service accounts"
for sa in run:"engine runtime (no roles)" deploy:"engine CI deploy (GitHub WIF)" smoke:"engine smoke test caller"; do
  name=panchang-engine-${sa%%:*}
  exists gcloud iam service-accounts describe "${name}@${PROJECT_ID}.iam.gserviceaccount.com" "${G[@]}" || \
    run gcloud iam service-accounts create "$name" --display-name="${sa#*:}" "${G[@]}"
done

echo "== The service, created private"
exists gcloud run services describe "$SERVICE" --region="$REGION" "${G[@]}" || \
  run gcloud run deploy "$SERVICE" --image=us-docker.pkg.dev/cloudrun/container/hello \
    --region="$REGION" --service-account="$RUN_SA" --no-allow-unauthenticated \
    --ingress=all --max-instances=1 "${G[@]}"

echo "== Least-privilege bindings, each on one resource"
run gcloud artifacts repositories add-iam-policy-binding "$REPO" --location="$REGION" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/artifactregistry.writer "${G[@]}"
run gcloud run services add-iam-policy-binding "$SERVICE" --region="$REGION" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/run.developer "${G[@]}"
run gcloud run services add-iam-policy-binding "$SERVICE" --region="$REGION" \
  --member="serviceAccount:$SMOKE_SA" --role=roles/run.invoker "${G[@]}"
run gcloud iam service-accounts add-iam-policy-binding "$RUN_SA" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/iam.serviceAccountUser "${G[@]}"
run gcloud iam service-accounts add-iam-policy-binding "$SMOKE_SA" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/iam.serviceAccountOpenIdTokenCreator "${G[@]}"

echo "== Workload Identity Federation: only this repo, main, environment production"
exists gcloud iam workload-identity-pools describe "$POOL" --location=global "${G[@]}" || \
  run gcloud iam workload-identity-pools create "$POOL" --location=global \
    --display-name="GitHub Actions" "${G[@]}"
CONDITION="assertion.repository_id=='${GH_REPO_ID}' && assertion.repository_owner_id=='${GH_OWNER_ID}' && assertion.repository=='${GH_REPO}' && assertion.ref=='refs/heads/main' && assertion.environment=='production'"
MAPPING="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.environment=assertion.environment"
if exists gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global \
     --workload-identity-pool="$POOL" "${G[@]}"; then
  run gcloud iam workload-identity-pools providers update-oidc "$PROVIDER" --location=global \
    --workload-identity-pool="$POOL" --attribute-mapping="$MAPPING" \
    --attribute-condition="$CONDITION" "${G[@]}"
else
  run gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global \
    --workload-identity-pool="$POOL" --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping="$MAPPING" --attribute-condition="$CONDITION" "${G[@]}"
fi
POOL_ID=projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}
run gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/${POOL_ID}/attribute.repository_id/${GH_REPO_ID}" "${G[@]}"

cat <<MSG

== Done$([ "$APPLY" = 1 ] || echo " (dry run: nothing was changed; re-run with --apply)")
Set these as variables (not secrets) on the GitHub environment "production":
  GCP_PROJECT_ID   = ${PROJECT_ID}
  GCP_WIF_PROVIDER = ${POOL_ID}/providers/${PROVIDER}
deploy/setup_github.sh does that, plus the branch and repo protections.
MSG
