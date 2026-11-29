# Create required Kubernetes secrets in 'platform' and 'app' namespaces.
# Replace <CHANGE_ME_...> placeholders before running in production.
param(
    [string]$PostgresPassword = "<CHANGE_ME_POSTGRES_PASSWORD>", # pragma: allowlist secret
    [string]$MinioUser = "<CHANGE_ME_MINIO_USER>",
    [string]$MinioPassword = "<CHANGE_ME_MINIO_PASSWORD>" # pragma: allowlist secret
)

kubectl create namespace platform --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace app --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic platform-postgres-secret `
    -n platform `
    --from-literal=postgres-password="$PostgresPassword" `
    --from-literal=user-password="$PostgresPassword" `
    --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic platform-minio-secret `
    -n platform `
    --from-literal=root-user="$MinioUser" `
    --from-literal=root-password="$MinioPassword" `
    --dry-run=client -o yaml | kubectl apply -f -

$DatabaseUrl = "postgresql+psycopg://surveillance:${PostgresPassword}@postgresql.platform.svc.cluster.local:5432/surveillance"

kubectl create secret generic cloud-api-secret `
    -n app `
    --from-literal=DATABASE_URL="$DatabaseUrl" `
    --from-literal=MINIO_ACCESS_KEY="$MinioUser" `
    --from-literal=MINIO_SECRET_KEY="$MinioPassword" `
    --dry-run=client -o yaml | kubectl apply -f -
