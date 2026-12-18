#!/usr/bin/env bash
# One-time GCP setup for the Food App project.
#
# What it does:
#   1. Enables the Google Cloud APIs the app uses.
#   2. Creates the Firestore database (location is PERMANENT).
#   3. Creates the backend's service account (the identity Cloud Run runs as).
#   4. Grants that service account only the four roles it needs (least privilege).
#
# Safe to re-run: each step either skips work that's already done or is a no-op.
# Run it from the repo root in Git Bash:   bash infra/setup.sh
#
# It does NOT:
#   - add Firebase to the project (done in the Firebase console in Step 2)
#   - create a budget alert (done by hand in the Console: Billing -> Budgets & alerts)

set -euo pipefail   # stop on the first error, on unset variables, and on failures inside pipes

# --- Config -------------------------------------------------------------------
PROJECT_ID="numeric-drummer-515122-g4"
REGION="europe-west2"                 # London: Cloud Run + Firestore
SA_NAME="food-app-backend"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

# Every command passes --project explicitly instead of relying on `gcloud config`,
# so the script can't accidentally act on another project.

echo "==> Project: ${PROJECT_ID}  Region: ${REGION}"

# --- 1. Enable APIs -----------------------------------------------------------
# Enabling is free; you pay only for usage. Idempotent: already-enabled APIs are skipped.
echo "==> 1/4 Enabling APIs (can take a minute or two)..."
gcloud services enable \
  aiplatform.googleapis.com \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  firestore.googleapis.com \
  secretmanager.googleapis.com \
  firebase.googleapis.com \
  iam.googleapis.com \
  cloudtrace.googleapis.com \
  telemetry.googleapis.com \
  --project="${PROJECT_ID}"
#   aiplatform       Vertex AI: calls to Gemini
#   run              Cloud Run: runs the backend container
#   cloudbuild       builds the Docker image in the cloud
#   artifactregistry stores built images (a private Docker Hub)
#   firestore        the database
#   secretmanager    secure storage for any secrets
#   firebase         lets Firebase (Auth, App Hosting) attach to this project
#   iam              needed to manage service accounts from the CLI

# --- 2. Firestore database ----------------------------------------------------
# "(default)" is the database the client libraries use when you don't name one.
# The location can never be changed after creation, so it's guarded.
echo "==> 2/4 Firestore database..."
if gcloud firestore databases describe --database="(default)" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    already exists, skipping"
else
  gcloud firestore databases create \
    --database="(default)" \
    --location="${REGION}" \
    --type=firestore-native \
    --project="${PROJECT_ID}"
fi

# --- 3. Service account -------------------------------------------------------
# A non-human identity for the backend. We avoid the default compute service
# account because it has the broad "Editor" role on the whole project.
echo "==> 3/4 Service account ${SA_EMAIL}..."
if gcloud iam service-accounts describe "${SA_EMAIL}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "    already exists, skipping"
else
  gcloud iam service-accounts create "${SA_NAME}" \
    --display-name="Food App backend (Cloud Run)" \
    --project="${PROJECT_ID}"
fi

# --- 4. IAM roles -------------------------------------------------------------
# Each binding says: <member> has <role> on <this project>.
# Re-adding an existing binding is a no-op. --condition=None stops gcloud prompting,
# and --format=none hides the full policy it would otherwise print.
echo "==> 4/4 Granting roles to the service account..."
ROLES=(
  roles/aiplatform.user               # call Gemini on Vertex AI
  roles/datastore.user                # read/write Firestore
  roles/secretmanager.secretAccessor  # read secret values (not create/delete)
  roles/logging.logWriter             # write logs to Cloud Logging
  roles/telemetry.tracesWriter        # write traces to Cloud Trace
  roles/firebaseauth.admin            # delete the sign-in account ("Delete profile", Slice 4)
)
for ROLE in "${ROLES[@]}"; do
  echo "    ${ROLE}"
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="${ROLE}" \
    --condition=None \
    --format=none
done

echo
echo "Done. Check the results with:"
echo "  gcloud services list --enabled --project=${PROJECT_ID}"
echo "  gcloud firestore databases list --project=${PROJECT_ID}"
echo "  gcloud projects get-iam-policy ${PROJECT_ID} --flatten=bindings[].members --filter=bindings.members:${SA_EMAIL} --format='table(bindings.role)'"
