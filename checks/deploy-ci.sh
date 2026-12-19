#!/usr/bin/env bash
set -euo pipefail
: "${IMAGE:?The build step must set IMAGE}"

work=$(mktemp -d)
export KUBECONFIG="$work/config"
trap 'rm -rf "$work"' EXIT

kind create cluster --name wisecow-ci --wait 180s

kind load docker-image "$IMAGE" --name wisecow-ci

kubectl set image -f k8s/deployment.yaml wisecow="$IMAGE" --local -o yaml |
  kubectl apply -f -

kubectl apply -f k8s/service.yaml

kubectl rollout status deployment/wisecow --timeout=180s

openssl req -x509 -newkey rsa:2048 -noenc -days 1 \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -keyout "$work/tls.key" \
  -out "$work/tls.crt"

kubectl create secret tls wisecow-tls \
  --cert="$work/tls.crt" \
  --key="$work/tls.key"

kubectl apply -f k8s/tls.yaml

kubectl rollout status deployment/wisecow-https --timeout=180s

kubectl get pods,services

kubectl port-forward service/wisecow-https 8443:443 &
pid=$!

trap 'kill "$pid" 2>/dev/null || true; rm -rf "$work"' EXIT

curl -fsS --retry 10 --retry-all-errors --retry-delay 2 \
  --max-time 10 --cacert "$work/tls.crt" \
  https://127.0.0.1:8443/ -o "$work/page"

grep -q '<pre>' "$work/page"

echo "Wisecow passed the Kubernetes HTTPS test."
