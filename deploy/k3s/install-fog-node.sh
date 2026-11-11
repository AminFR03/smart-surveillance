#!/usr/bin/env bash
# Install K3s agent on a fog node and join it to the cluster with role=fog label
# Usage: K3S_URL=https://cloud:6443 K3S_TOKEN=<token> ./install-fog-node.sh
set -euo pipefail

: "${K3S_URL:?K3S_URL must be set (e.g. https://cloud-server:6443)}"
: "${K3S_TOKEN:?K3S_TOKEN must be set (get it from /var/lib/rancher/k3s/server/node-token on the server)}"

echo "Joining cluster at ${K3S_URL} ..."
curl -sfL https://get.k3s.io |   K3S_URL="${K3S_URL}"   K3S_TOKEN="${K3S_TOKEN}"   sh -s - agent --node-label role=fog

echo "Done. Verify with: kubectl get nodes"
echo "Hint: if the fog node is behind NAT, set up WireGuard or Tailscale first."
