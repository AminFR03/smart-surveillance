#!/usr/bin/env bash
# Create required Kubernetes secrets in 'platform' and 'app' namespaces.
# Replace <CHANGE_ME_...> placeholders before running in production.
set -euo pipefail

POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-<CHANGE_ME_POSTGRES_PASSWORD>}" # pragma: allowlist secret
MINIO_USER="${MINIO_USER:-<CHANGE_ME_MINIO_USER>}"
MINIO_PASSWORD="${MINIO_PASSWORD:-<CHANGE_ME_MINIO_PASSWORD>}" # pragma: allowlist secret

kubectl create namespace platform --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace app --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic platform-postgres-secret \
    -n platform \
    --from-literal=postgres-password="${POSTGRES_PASSWORD}" \
    --from-literal=user-password="${POSTGRES_PASSWORD}" \
    --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic platform-minio-secret \
    -n platform \
    --from-literal=root-user="${MINIO_USER}" \
    --from-literal=root-password="${MINIO_PASSWORD}" \
    --dry-run=client -o yaml | kubectl apply -f -

DATABASE_URL="postgresql+psycopg://surveillance:${POSTGRES_PASSWORD}@postgresql.platform.svc.cluster.local:5432/surveillance"

kubectl create secret generic cloud-api-secret \
    -n app \
    --from-literal=DATABASE_URL="${DATABASE_URL}" \
    --from-literal=MINIO_ACCESS_KEY="${MINIO_USER}" \
    --from-literal=MINIO_SECRET_KEY="${MINIO_PASSWORD}" \
    --dry-run=client -o yaml | kubectl apply -f -
