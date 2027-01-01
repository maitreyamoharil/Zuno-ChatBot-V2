# Deploy ZUNO on a VM using Docker Compose

This deployment runs the FastAPI backend, production React build and Nginx
reverse proxy in containers. An optional Caddy container provides public HTTPS
and shared staging access protection. No Python, Node.js or Nginx installation
is necessary on the VM itself.

## 1. VM requirements

Recommended: Ubuntu 24.04 LTS, 2 vCPUs, 4 GB RAM, 30 GB disk, a static public IP
and SSH key authentication. The LLM and Career Engine are external services;
this VM does not need a GPU. Allow outbound access to the configured services,
Docker image registries, Python package index and npm registry.

For direct VM testing, allow inbound TCP 22, 8000 (backend) and 8080 (frontend)
from your trusted public IP only. If enabling public HTTPS, allow TCP 80 and
443 and close direct access to 8000 and 8080. Do not expose the Vite development
port 3000. Docker-published ports can bypass UFW rules, so enforce these
boundaries in your cloud firewall as well as on the host. Direct HTTP access
is unencrypted and the application lacks individual user authentication; do not
use it for unrestricted access or real user data.

## 2. Install Docker Engine and Compose (fresh Ubuntu VM)

SSH into the machine:

```powershell
ssh VM_USER@VM_PUBLIC_IP
```

Install Docker from the official apt repository. If this is not a fresh VM,
check the [Docker Ubuntu installation documentation](https://docs.docker.com/engine/install/ubuntu/)
for pre-existing package conflicts before changing its Docker installation.

```bash
sudo apt update
sudo apt install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo docker compose version
```

The commands below use `sudo docker` to avoid granting blanket Docker-group
privileges. Docker access is effectively administrative access to the VM.

## 3. Upload the application

If your current project has uncommitted changes, create a deployment archive
from your Windows working directory rather than cloning an older Git commit.
In PowerShell at the ZUNO project root:

```powershell
$archive = "$env:TEMP\zuno-docker.tar.gz"
tar -czf $archive --exclude="__pycache__" --exclude="*.pyc" Dockerfile .dockerignore compose.yaml compose.https.yaml .env.example DOCKER_DEPLOYMENT.md app.py config.py graph.py state.py SystemPrompt.py requirements.txt Nodes Orchestration Services deploy frontend/Dockerfile frontend/.dockerignore frontend/nginx.conf frontend/package.json frontend/package-lock.json frontend/index.html frontend/vite.config.js frontend/jsconfig.json frontend/components.json frontend/src frontend/public
scp $archive VM_USER@VM_PUBLIC_IP:~/
```

Only application source and deployment configuration are uploaded, not `.env`,
`.env.local`, local SQLite files, `.venv`, `node_modules` or compiled assets.

On the VM:

```bash
sudo install -d -m 0755 -o "$USER" -g "$(id -gn)" /opt/zuno
tar -xzf ~/zuno-docker.tar.gz -C /opt/zuno
cd /opt/zuno
```

Alternatively, once the latest version and Docker files have been committed and
pushed, clone the repository into the empty `/opt/zuno` directory:

```bash
git clone YOUR_REPOSITORY_URL /opt/zuno
cd /opt/zuno
```

## 4. Backend configuration

Create the server-side `.env` only if it is not already present:

```bash
test -f .env || cp .env.example .env
chmod 600 .env
nano .env
```

Fill in your actual LLM credentials and verify `USER_LOOKUP_URL`,
`CAREER_GATEWAY_URL` and `CAREER_GATEWAY_API_KEY` where required. The example uses
the project's current gateway addresses. For real profile data, use private
networking or HTTPS for these external services rather than public HTTP.

To use Gemini, set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY`. To use RunPod,
set `LLM_PROVIDER=runpod` and provide `LLM_BASE_URL` (OpenAI-compatible base URL,
usually ending `/v1`), exact `LLM_MODEL` and `LLM_API_KEY` if required.

Compose always sets `DATABASE_FILE=/data/zuno.db` inside the backend, so a
Windows/local database path cannot break the container. The `zuno_data` named
volume survives container replacement. A new volume starts with an empty
database; an existing local database is not automatically migrated.

## 5. Build and start both containers

```bash
cd /opt/zuno
sudo docker compose config --quiet
sudo docker compose up -d --build --wait
sudo docker compose ps
sudo docker compose logs --tail=100 backend frontend
curl --fail http://127.0.0.1:8080/health
```

The backend uses Python 3.14, runs as an unprivileged container user with one
Uvicorn worker, and initializes SQLite automatically. One worker is intentional
because the current session locks are process-local. The frontend is built with
Node 24 and served by Nginx. Both containers use a Compose network, healthchecks,
log rotation and automatic restart policies. The base Compose configuration
publishes the backend on TCP 8000 and the frontend on TCP 8080 (or the port set
by `ZUNO_HTTP_PORT`) on the VM's network interfaces.

The frontend uses same-origin `/api/` and `/health` requests. No frontend API
hostname or Vite development server is necessary. The health endpoint verifies
local startup/provider configuration, not live LLM or gateway connectivity.

With the cloud firewall restricted to your trusted client IP, access
`http://VM_PUBLIC_IP:8080` for the frontend and `http://VM_PUBLIC_IP:8000/docs`
for direct backend API documentation. Test the backend with
`curl http://VM_PUBLIC_IP:8000/health` from outside the VM.

Alternatively, keep the HTTP ports blocked by the cloud firewall and open a
second local PowerShell terminal to create an encrypted SSH tunnel:

```powershell
ssh -N -L 8080:127.0.0.1:8080 VM_USER@VM_PUBLIC_IP
```

Visit `http://localhost:8080` in your browser. If you change `ZUNO_HTTP_PORT` in
`.env`, also change the VM-side port in the tunnel and health-check command.

Test a conversation with an authorized test user ID, including category
confirmation, summarization and the required Career Engine guidance action.

## 6. Optional public HTTPS deployment

The current app does not have full user authentication. Do not expose the
unauthenticated HTTP ports to unrestricted Internet traffic. The HTTPS overlay
removes the direct frontend and backend host port bindings and adds shared
password protection for private/staging access. Use an up-to-date Docker Compose
plugin that supports `!reset` in overlay files. Real multi-user production still
requires user authentication and authorization enforced by the backend.

1. Create a DNS A record for a domain you control, e.g. `zuno.example.com`, pointing
   to the VM public IPv4 address. Configure an AAAA record only when the VM has
   working public IPv6. Allow TCP 80/443 in the cloud firewall, and make sure no
   other host process is occupying those ports.
2. Generate a bcrypt password hash interactively (no plaintext password in shell
   history):

   ```bash
   sudo docker run --rm -it caddy:2-alpine caddy hash-password
   ```

3. Edit `/opt/zuno/.env` and add the following values. Use your actual hostname
   without `https://` or a trailing slash. Keep the bcrypt hash single-quoted so
   Docker Compose does not interpret its dollar signs as environment variables.

   ```dotenv
   ZUNO_DOMAIN=zuno.example.com
   ZUNO_AUTH_USER=zuno-admin
   ZUNO_AUTH_HASH='PASTE_THE_GENERATED_BCRYPT_HASH'
   ALLOWED_ORIGINS=http://localhost:8080,http://127.0.0.1:8080,https://zuno.example.com
   ```

4. Start the entire HTTPS stack:

   ```bash
   cd /opt/zuno
   sudo docker compose -f compose.yaml -f compose.https.yaml config --quiet
   sudo docker compose -f compose.yaml -f compose.https.yaml run --rm --no-deps caddy \
     caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
   sudo docker compose -f compose.yaml -f compose.https.yaml up -d --build --wait
   sudo docker compose -f compose.yaml -f compose.https.yaml logs -f caddy
   ```

Caddy obtains and renews certificates automatically when DNS, ports and public
connectivity are configured correctly. TLS material is preserved in the Caddy
volumes. Visit `https://zuno.example.com` and enter the staging credentials.
Verify with `curl -u zuno-admin https://zuno.example.com/health` (curl prompts
for the password). See the [Caddy HTTPS documentation](https://caddyserver.com/docs/automatic-https).

If port 80 or 443 is already owned by an existing host Nginx or other reverse
proxy, do not stop it blindly. Either arrange an appropriate virtual host on
the existing ingress to forward to `127.0.0.1:8080` with TLS and authentication,
or migrate that ingress before starting the Caddy overlay.

## 7. Operations and updates

For automatic testing and deployment on Git pushes, see [GitHub Actions setup](GITHUB_ACTIONS_SETUP.md).

For the base stack:

```bash
sudo docker compose ps
sudo docker compose logs -f backend
sudo docker compose logs -f frontend
sudo docker compose restart backend
sudo docker compose up -d --build --wait
sudo docker compose down
```

If using HTTPS, consistently include `-f compose.yaml -f compose.https.yaml`
after `docker compose` in commands that manage the complete stack.

After uploading an updated working copy (or `git pull` for a Git deployment),
rebuild and recreate the stack with `docker compose up -d --build --wait`.
Environment changes require container recreation: run `docker compose up -d`
with the relevant Compose files, rather than only restarting the backend.
Use `--pull` when deliberately updating base images.

`docker compose down` stops/removes containers while retaining named volumes.
Do not use `down -v` or delete the volumes unless you intend to erase persisted
conversations and, for the HTTPS stack, certificates.

## 8. SQLite backups

Use SQLite's online backup API for a consistent snapshot while the backend is
running. This avoids copying an incomplete live WAL database. On the VM:

```bash
cd /opt/zuno
umask 077
mkdir -p backups
backup="backups/zuno-$(date +%F-%H%M%S).db"
sudo docker compose exec -T backend python - <<'PY' > "$backup.partial" && mv "$backup.partial" "$backup"
import pathlib
import sqlite3
import sys
import tempfile

with tempfile.TemporaryDirectory() as directory:
    path = pathlib.Path(directory) / "backup.db"
    with sqlite3.connect("/data/zuno.db") as source, sqlite3.connect(path) as target:
        source.backup(target)
        if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Backup integrity check failed")
    sys.stdout.buffer.write(path.read_bytes())
PY
```

Store encrypted copies outside the VM and test restoration before relying on
backups. If using the HTTPS stack, the base file is sufficient for this targeted
`backend` exec because both configurations use the same project name.

## 9. Production limitations

- Shared staging password protection is not individual user authentication.
- SQLite and process-local locks are appropriate for a single backend worker;
  distributed scaling requires changes to persistence and locking.
- The dependency ranges in `requirements.txt` and image tags are not immutable;
  pin tested versions/digests for repeatable production releases.
- Container health does not establish that the external gateways or LLM service
  are functional; check them with an authorized end-to-end test.
