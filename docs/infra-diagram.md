# Schéma d'infrastructure Cloud — Smart Surveillance

```mermaid
flowchart LR
    subgraph Parking["Parking (PC1 / PC2 / PC3)"]
        CAM["cam01-03.mp4\n(caméras virtuelles)"]
        FE["fog-edge\n(YOLOv8n + ByteTrack)"]
        FH["fog-hub\n(règles + outbox SQLite)"]
        LMQTT["Mosquitto local\n:1883"]
        CAM --> FE --> LMQTT --> FH
        FH -->|Bridge TLS :8883| CMQTT
    end

    subgraph AzureVM["VM Azure B2s — Ubuntu 24.04 + K3s"]
        subgraph NS_Platform["namespace: platform"]
            CMQTT["Mosquitto Cloud\n:1883 interne\n:8883 externe"]
            PG["PostgreSQL\npostgres:16"]
            MINIO["MinIO\ncgr.dev/chainguard/minio"]
        end
        subgraph NS_App["namespace: app"]
            API["alerts-api\nFastAPI :8000"]
            DASH["dashboard\nnginx :8080"]
        end
        subgraph NS_Monitoring["namespace: monitoring"]
            PROM["Prometheus"]
            GRAF["Grafana\n:3000"]
        end
        subgraph NS_ArgoCD["namespace: argocd"]
            ARGO["ArgoCD"]
        end
        TRAEFIK["Traefik Ingress\n(K3s intégré)"]

        CMQTT --> API
        API --> PG
        API --> MINIO
        DASH -->|/api/*| API
        PROM -->|/metrics| API
        ARGO -->|sync Git| NS_App
        ARGO -->|sync Git| NS_Platform
        TRAEFIK -->|api.<IP>.sslip.io HTTPS| API
        TRAEFIK -->|dashboard.<IP>.sslip.io HTTPS| DASH
        TRAEFIK -->|grafana.<IP>.sslip.io HTTPS| GRAF
    end

    subgraph GitOps["CI/CD (GitHub Actions)"]
        PUSH["git push main"] --> GHA["release-images.yml\nbuild + push multi-arch"]
        GHA --> GHCR["GHCR\nghcr.io/aminfr03/*"]
        GHA -->|PR bump tag| VALUES["deploy/environments/prod/\nvalues-*.yaml"]
        VALUES -->|sync auto ArgoCD| AzureVM
    end

    subgraph Terraform["Terraform (provisioning)"]
        TF["azurerm ~> 4.0"] --> AzureVM
    end

    subgraph CertManager["cert-manager + Let's Encrypt"]
        CERT["ClusterIssuer\nletsencrypt-prod"] -->|ACME HTTP-01| TRAEFIK
    end
```

## URLs publiques (après `terraform apply`)

| Service | URL |
|---|---|
| Dashboard | `https://dashboard.<IP>.sslip.io` |
| API (health) | `https://api.<IP>.sslip.io/health/ready` |
| MinIO Console | `https://minio.<IP>.sslip.io` |
| Grafana | `https://grafana.<IP>.sslip.io` |

## Namespaces Kubernetes

| Namespace | Contenus |
|---|---|
| `platform` | Mosquitto, PostgreSQL, MinIO |
| `app` | alerts-api, dashboard |
| `monitoring` | kube-prometheus-stack (Prometheus + Grafana + Alertmanager) |
| `argocd` | ArgoCD (root-app + 3 apps cloud) |
| `cert-manager` | cert-manager + ClusterIssuer Let's Encrypt |
