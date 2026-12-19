# Wisecow on Kubernetes

Wisecow displays a random saying above an ASCII cow. This project packages the [original Bash application](https://github.com/nyrahul/wisecow) in Docker, runs two replicas on Kubernetes and uses NGINX to serve HTTPS. Two Python scripts check Linux resource usage and application availability.

[GitHub Actions runs](https://github.com/femiodanyetobiloba-prog/Wisecow/actions) · [Workflow](.github/workflows/wisecow.yml) · [Deployment script](checks/deploy-ci.sh) · [Tests](tests/)

## Verification

| Check | Observed result |
| --- | --- |
| Local Docker endpoint | HTTP 200 on port 4499 |
| Kubernetes rollout | Two application pods and one NGINX pod ready |
| HTTPS | HTTP 200 with the local certificate verified |
| Python test suite | 10 tests passed |
| GitHub Actions | Wisecow CI run #3 passed on `main` in 1m 37s |

## Run locally

Run the commands in Bash on Linux or Ubuntu under WSL. The Docker example needs Git, Docker with Linux containers, and curl. For the rest of the walkthrough, install Python 3.9 or later, kind, kubectl and OpenSSL 3. The Python checks use only the standard library.

Clone the project once. Run all subsequent commands from the repository root.

```bash
git clone https://github.com/femiodanyetobiloba-prog/Wisecow.git
cd Wisecow
```

```bash
docker build -t wisecow:local .
docker run -d --name wisecow-demo -p 127.0.0.1:4499:4499 wisecow:local
docker logs wisecow-demo
curl --retry 5 --retry-connrefused --max-time 10 http://127.0.0.1:4499/
```

Open [the local app](http://127.0.0.1:4499/) to see the cow. The [Dockerfile](Dockerfile) installs `fortune`, `cowsay` and OpenBSD netcat. The container runs as user 10001, who owns the working directory because [wisecow.sh](wisecow.sh) creates a named pipe there.

## Deploy to Kubernetes

Use a fresh local cluster named `wisecow`. Creating it changes the current kubectl context. If your own `wisecow` cluster is already running, skip the creation command.

```bash
kind create cluster --name wisecow --wait 180s
kind load docker-image wisecow:local --name wisecow
kubectl --context kind-wisecow apply -f k8s/deployment.yaml
kubectl --context kind-wisecow apply -f k8s/service.yaml
kubectl --context kind-wisecow rollout status deployment/wisecow --timeout=180s
kubectl --context kind-wisecow get pods,services
```

The [Deployment](k8s/deployment.yaml) keeps two Wisecow pods running. The [Service](k8s/service.yaml) selects pods labelled `app: wisecow` and maps port 80 to port 4499. The image is loaded into kind because its nodes have their own image store.

To check HTTP, leave this command running in one terminal and open [port 8080](http://127.0.0.1:8080/) in a browser. Press Ctrl+C to stop the forward.

```bash
kubectl --context kind-wisecow port-forward service/wisecow 8080:80
```

## Verify HTTPS

The [TLS manifest](k8s/tls.yaml) runs one NGINX pod behind the `wisecow-https` Service. NGINX terminates TLS and forwards requests to Wisecow over the cluster network. Both Services use `ClusterIP`.

```mermaid
flowchart TD
    A["Local HTTPS client"] -->|"Port forward 8443 to wisecow-https:443"| B["NGINX on port 8443"]
    B -->|"HTTP"| C["wisecow Service on port 80"]
    C --> D["Wisecow pod 1 on port 4499"]
    C --> E["Wisecow pod 2 on port 4499"]
```

For a fresh setup, generate a seven-day self-signed certificate outside the repository. Skip generation if you already have a matching, unexpired certificate and key. Keep the private key out of Git.

```bash
mkdir -m 700 -p "$HOME/.wisecow-tls"
openssl req -x509 -newkey rsa:2048 -noenc -days 7 \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -keyout "$HOME/.wisecow-tls/tls.key" -out "$HOME/.wisecow-tls/tls.crt"
```

Create the Secret once per fresh cluster, then start the proxy and leave the port forward running.

```bash
kubectl --context kind-wisecow create secret tls wisecow-tls \
  --cert="$HOME/.wisecow-tls/tls.crt" --key="$HOME/.wisecow-tls/tls.key"
kubectl --context kind-wisecow apply -f k8s/tls.yaml
kubectl --context kind-wisecow rollout status deployment/wisecow-https --timeout=180s
kubectl --context kind-wisecow port-forward service/wisecow-https 8443:443
```

In a second terminal, run the following from the project root. A browser may warn about this local certificate. These commands verify it explicitly.

```bash
curl -i --max-time 10 --cacert "$HOME/.wisecow-tls/tls.crt" https://127.0.0.1:8443/
python3 scripts/app_health.py https://127.0.0.1:8443/ --ca-file "$HOME/.wisecow-tls/tls.crt"
```

Expect an HTTP 200 response with the cow, followed by `UP HTTP 200` from the checker.

## Health monitoring and tests

### Linux system monitor

[system_health.py](scripts/system_health.py) samples CPU counters one second apart, reads available memory, measures filesystem usage and counts processes in the running or runnable state. In WSL these readings describe the Linux environment.

```bash
python3 scripts/system_health.py
python3 scripts/system_health.py --cpu-limit 0
echo $?
```

The default alert thresholds are 80% CPU, 85% memory, 90% disk usage and 100 runnable processes. A single check exits with 0 when every reading is below its limit and 1 when any reading reaches its limit. The zero limit deliberately triggers an alert without increasing CPU load. Use `--interval 10` to repeat the check with a ten-second pause.

### Application health checker

[app_health.py](scripts/app_health.py) sends one GET request with a five-second socket timeout by default. It treats HTTP 2xx as healthy. Redirects, HTTP errors, timeouts, certificate failures and connection failures return `DOWN` with exit code 1.

```bash
python3 scripts/app_health.py http://127.0.0.1:4499/
python3 scripts/app_health.py http://127.0.0.1:4498/
```

During local testing, port 4499 returned `UP HTTP 200` and exit code 0. Port 4498 had no listener, so the checker returned `DOWN ConnectionRefusedError` and exit code 1. This tested the failure path while Wisecow stayed online.

### Automated tests

```bash
python3 -B -m unittest discover -s tests -v
```

The 10 tests cover HTTP responses, timeouts, exit codes, CPU and memory calculations, process counting and alerts. The suite starts its own local HTTP server and can run without Docker or Kubernetes.

## Continuous integration and deployment

The [Wisecow CI workflow](.github/workflows/wisecow.yml) runs on pushes and manual requests. It runs the Python tests, builds a Docker image tagged with the commit SHA and checks the response body for the app's `<pre>` element.

On `main`, the workflow publishes the tested image to GitHub Container Registry using the built-in GitHub token. [deploy-ci.sh](checks/deploy-ci.sh) loads the same image into a temporary `wisecow-ci` kind cluster, applies the manifests, creates a one-day certificate and verifies the HTTPS response. The cluster lasts for the job. It provides deployment verification without maintaining a public server.

The successful deployment log ends with `Wisecow passed the Kubernetes HTTPS test.` If curl starts before the port forward is ready, the script retries the request. A failed final request or a missing response marker fails the job.

## Clean up the local demo

Stop any active port forwards with Ctrl+C. Run these commands only for the container and cluster you created for this demo.

```bash
docker rm -f wisecow-demo
kind delete cluster --name wisecow
```

## Credits and license

The original [Wisecow application](https://github.com/nyrahul/wisecow) is available under the [Apache License 2.0](LICENSE).
