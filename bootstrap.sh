#!/usr/bin/env bash
# Fas 1: kluster + Calico + GPU-nod. Förutsätter Docker Engine i Ubuntu (WSL2),
# kind, kubectl och nvidia-container-toolkit. Kör från samma mapp som kind-config.yaml.
set -euo pipefail

CALICO=https://raw.githubusercontent.com/projectcalico/calico/v3.33.1/manifests

# 1. Förbered Docker för GPU i Kind (ändrar värdens Docker-konfiguration)
sudo nvidia-ctk runtime configure --runtime=docker --set-as-default
sudo nvidia-ctk config --set accept-nvidia-visible-devices-as-volume-mounts=true --in-place
sudo systemctl restart docker
docker run --rm -v /dev/null:/var/run/nvidia-container-devices/all ubuntu:24.04 nvidia-smi -L

# 2. Skapa klustret (noderna blir Ready först när Calico är igång)
kind create cluster --config kind-config.yaml

# 3. Calico (v1-CRD:er gäller Kubernetes 1.36 och senare)
kubectl create -f "$CALICO/v3_projectcalico_org.yaml"
kubectl create -f "$CALICO/tigera-operator.yaml"
kubectl create -f "$CALICO/custom-resources.yaml"

kubectl wait --for=create ns/calico-system --timeout=180s
kubectl wait --for=create ds/calico-node -n calico-system --timeout=180s
kubectl rollout status ds/calico-node -n calico-system --timeout=600s
kubectl wait --for=condition=Ready nodes --all --timeout=300s

# 4. Reservera GPU-noden
kubectl taint nodes -l dedicated=gpu dedicated=gpu:NoSchedule --overwrite

# 5. Verifiera
kubectl get nodes -o wide -L dedicated
docker exec ai-platform-worker2 nvidia-smi -L
