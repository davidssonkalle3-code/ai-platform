#!/usr/bin/env bash
set -euo pipefail
docker exec -i ai-platform-worker2 bash <<'NODE'
set -euo pipefail
apt-get update
apt-get install -y curl gpg ca-certificates
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --yes --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' > /etc/apt/sources.list.d/nvidia-container-toolkit.list
apt-get update
apt-get install -y nvidia-container-toolkit
nvidia-ctk runtime configure --runtime=containerd --set-as-default
systemctl restart containerd
NODE
kubectl wait --for=condition=Ready node/ai-platform-worker2 --timeout=180s
