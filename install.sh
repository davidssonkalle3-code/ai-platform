#!/usr/bin/env bash
# Sätter upp ai-platform. Kan köras igen: befintligt kluster och lösenord behålls.
# Kräver: docker, kind, kubectl, helm, nvidia-ctk och openssl samt filerna nedan.
set -euo pipefail
cd "$(dirname "$0")"

# --- Förkontroller ---
for c in docker kind kubectl helm nvidia-ctk openssl; do
  command -v "$c" >/dev/null || { echo "Saknar verktyg: $c"; exit 1; }
done
for f in kind-config.yaml bootstrap.sh gpu-node.sh gitops/team-alpha/ai-team-alpha.yaml \
         manifests/minio.yaml gitops/ollama/ollama.yaml manifests/monitoring-values.yaml \
         gitops/dashboards/dashboard-ai.yaml; do
  [ -f "$f" ] || { echo "Saknar fil: $f"; exit 1; }
done
mem=$(awk '/MemTotal/ {print int($2/1024/1024)}' /proc/meminfo)
[ "$mem" -ge 10 ] || { echo "WSL2 har ${mem} GiB. Sätt memory=12GB i .wslconfig."; exit 1; }

# --- inotify (annars startar inte device plugin) ---
printf 'fs.inotify.max_user_watches=524288\nfs.inotify.max_user_instances=512\n' |
  sudo tee /etc/sysctl.d/99-kind.conf >/dev/null
sudo sysctl --system >/dev/null

# --- Kluster, Calico och GPU-nod ---
if kind get clusters 2>/dev/null | grep -qx ai-platform; then
  echo "Klustret finns redan, hoppar över bootstrap."
else
  bash bootstrap.sh
fi
kubectl config use-context kind-ai-platform
kubectl wait --for=condition=Ready nodes --all --timeout=300s
bash gpu-node.sh

# --- Device plugin ---
kubectl label node ai-platform-worker2 nvidia.com/gpu.present=true --overwrite
helm repo add nvdp https://nvidia.github.io/k8s-device-plugin --force-update
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
helm repo update
helm upgrade --install nvdp nvdp/nvidia-device-plugin \
  -n nvidia-device-plugin --create-namespace \
  --set-json 'tolerations=[{"key":"dedicated","operator":"Equal","value":"gpu","effect":"NoSchedule"}]' \
  --wait --timeout 5m

# --- Namespaces och lösenord (skapas bara om de saknas) ---
ensure_ns() { kubectl get ns "$1" >/dev/null 2>&1 || kubectl create ns "$1"; }
ensure_ns ml-storage
ensure_ns monitoring
kubectl get secret minio-root -n ml-storage >/dev/null 2>&1 ||
  kubectl create secret generic minio-root -n ml-storage \
    --from-literal=MINIO_ROOT_USER=admin \
    --from-literal=MINIO_ROOT_PASSWORD="$(openssl rand -hex 16)"
kubectl get secret grafana-admin -n monitoring >/dev/null 2>&1 ||
  kubectl create secret generic grafana-admin -n monitoring \
    --from-literal=admin-user=admin \
    --from-literal=admin-password="$(openssl rand -hex 16)"

# --- Tjänster ---
kubectl apply -f gitops/team-alpha/ai-team-alpha.yaml
kubectl apply -f manifests/minio.yaml
kubectl apply -f gitops/ollama/ollama.yaml
kubectl rollout status deploy/minio -n ml-storage --timeout=600s
kubectl rollout status deploy/ollama -n ai-inference --timeout=900s
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --version 94.5.0 -n monitoring -f manifests/monitoring-values.yaml \
  --wait --timeout 15m
kubectl apply -f gitops/dashboards/dashboard-ai.yaml

echo
echo "Klart. Silo: http://localhost:30901  Grafana: http://localhost:30080/d/ai-platform  Ollama: http://localhost:31434"
echo "Lösenord: kubectl get secret <namn> -n <namespace> -o jsonpath='{.data.<nyckel>}' | base64 -d"
echo "  minio-root / ml-storage / MINIO_ROOT_PASSWORD"
echo "  grafana-admin / monitoring / admin-password"
