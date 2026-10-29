#!/usr/bin/env bash
# Bouwt en deployt de DEMO van Reporth v3 (demo.reporth.be) als aparte Cloud Run-service.
# Zelfde image-opbouw als deploy.sh, maar met DEMO_MODE=true en zonder Entra-login of admins.
# Gebruik: DEMO_ARTS_EMAIL=<arts uit groep AZDemo> DEMO_CAMPUS_CODE=<campus_code> ./deploy_demo.sh
# Bevat geen secrets; die komen uit Secret Manager (zie README, sectie Demo).
set -euo pipefail

: "${DEMO_ARTS_EMAIL:?Zet DEMO_ARTS_EMAIL (een actieve arts met RIZIV-nummer uit groep AZDemo)}"
DEMO_CAMPUS_CODE="${DEMO_CAMPUS_CODE:-}"  # leeg = de bezoeker kiest de campus zelf

PROJECT_ID=orthopediereportingproject
REGION=europe-west1
SERVICE=reporth-demo
REPO=reporth

RUN_SA="${SERVICE}@${PROJECT_ID}.iam.gserviceaccount.com"
BUILD_SA="${SERVICE}-build@${PROJECT_ID}.iam.gserviceaccount.com"

# Eigen sessiesleutel voor de demo; de rest is gedeeld met productie (zelfde database, Gemini en Contentful).
SECRET_SESSION=reporth-demo-session-secret
SECRET_DB=reporth-v3-database-url
SECRET_CONTENTFUL=reporth-v3-contentful-token
SECRET_GEMINI=reporth-v3-gemini-api-key
SECRETS=("${SECRET_SESSION}" "${SECRET_DB}" "${SECRET_CONTENTFUL}" "${SECRET_GEMINI}")

SQL_INSTANCE=orthopediereportingproject:europe-west1:orthopedie-reporting-db
GEMINI_BRIEF_MODEL=gemini-3-flash-preview

IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE}:$(date +%Y%m%d-%H%M%S)"

echo "==> Project ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}"

echo "==> Secrets controleren"
for s in "${SECRETS[@]}"; do
  if ! gcloud secrets describe "${s}" >/dev/null 2>&1; then
    echo "Secret '${s}' bestaat niet. Maak het eerst aan (zie README, sectie Demo)." >&2
    exit 1
  fi
done

echo "==> Serviceaccounts"
gcloud iam service-accounts describe "${RUN_SA}" >/dev/null 2>&1 \
  || gcloud iam service-accounts create "${SERVICE}" --display-name "Reporth demo (Cloud Run)"
gcloud iam service-accounts describe "${BUILD_SA}" >/dev/null 2>&1 \
  || gcloud iam service-accounts create "${SERVICE}-build" --display-name "Reporth demo (Cloud Build)"

retry() {
  for i in 1 2 3 4 5 6; do
    "$@" >/dev/null 2>&1 && return 0
    echo "    nog niet gelukt, opnieuw over 10 s (${i}/6)"
    sleep 10
  done
  "$@" >/dev/null
}

echo "==> IAM-rechten (idempotent)"
retry gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member "serviceAccount:${BUILD_SA}" --role roles/run.builder --condition None
retry gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member "serviceAccount:${RUN_SA}" --role roles/cloudsql.client --condition None
for s in "${SECRETS[@]}"; do
  retry gcloud secrets add-iam-policy-binding "${s}" \
    --member "serviceAccount:${RUN_SA}" --role roles/secretmanager.secretAccessor
done

echo "==> Image bouwen: ${IMAGE}"
gcloud builds submit . \
  --region "${REGION}" \
  --config cloudbuild.yaml \
  --substitutions "_IMAGE=${IMAGE}" \
  --service-account "projects/${PROJECT_ID}/serviceAccounts/${BUILD_SA}" \
  --default-buckets-behavior REGIONAL_USER_OWNED_BUCKET

echo "==> Deployen naar Cloud Run (DEMO_MODE=true)"
# Bewust geen ENTRA_*, ADMIN_EMAILS of DEV_LOGIN_EMAIL: config.py weigert te starten als die er bij de demo bij staan.
# max-instances 2: de dagelijkse Gemini-limiet telt per instantie.
gcloud run deploy "${SERVICE}" \
  --image "${IMAGE}" \
  --region "${REGION}" \
  --service-account "${RUN_SA}" \
  --add-cloudsql-instances "${SQL_INSTANCE}" \
  --allow-unauthenticated \
  --memory 512Mi \
  --min-instances 0 \
  --max-instances 2 \
  --set-env-vars "^;^DEMO_MODE=true;DEMO_ARTS_EMAIL=${DEMO_ARTS_EMAIL};DEMO_CAMPUS_CODE=${DEMO_CAMPUS_CODE};GEMINI_BRIEF_MODEL=${GEMINI_BRIEF_MODEL};SESSION_HTTPS_ONLY=true" \
  --set-secrets "SESSION_SECRET=${SECRET_SESSION}:latest,DATABASE_URL=${SECRET_DB}:latest,CONTENTFUL_ACCESS_TOKEN=${SECRET_CONTENTFUL}:latest,GEMINI_API_KEY=${SECRET_GEMINI}:latest"

echo "==> Service-URL"
gcloud run services describe "${SERVICE}" --region "${REGION}" --format 'value(status.url)'
echo "Custom domein: https://demo.reporth.be (zie README, sectie Demo)"
