# Terraform - Infrastructure as Code

## Structure

```
terraform/
├── modules/
│   ├── network/       # VPC / Network
│   ├── k8s-cluster/   # Kubernetes cluster (managed or K3s on VM)
│   └── storage/       # Object storage bucket
└── envs/
    └── prod/          # Production environment
```

## Usage

```bash
cd deploy/terraform/envs/prod
terraform init
terraform plan
terraform apply
```

Never commit `*.tfstate` or secrets into Git.
