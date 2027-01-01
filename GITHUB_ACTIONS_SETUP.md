# ZUNO GitHub Actions CI/CD

The workflow in `.github/workflows/zuno-ci-cd.yaml` runs backend tests, builds
the React frontend (including the browser-tab favicon), and builds and exercises
the two Docker containers on a temporary GitHub-hosted runner. Deployment runs
only after those checks succeed, and only on the `malay` branch.

The CD job uses a dedicated self-hosted runner on your existing VM so GitHub
does not need a public SSH port, a stored private SSH key, a personal access
token, or access to your Gemini/RunPod credentials. The deployment script uses
the short-lived read-only GitHub Actions token to fetch the exact tested commit.

## 1. Before enabling CD

CI runs on pushes to `malay` and pull requests targeting `malay`. Manual runs
are also limited to `malay`. The deployment job is intentionally
disabled until you set `ZUNO_DEPLOY_ENABLED=true`. It deploys only pushes or
manual runs of `malay`, and requires a **private, trusted
repository**. Do not register a persistent VM runner on a public repository or
where untrusted people can modify workflows. GitHub recommends private repos
for self-hosted runners: [runner security and setup](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners).

You need repository administrator access for runner registration and Actions
variables. Protect the deployment branch and limit write access to trusted
maintainers. If your GitHub plan supports protected deployment environments,
you can additionally configure `zuno-staging` and add `environment: zuno-staging`
to the deploy job. An untrusted contributor can modify a workflow
to request a self-hosted runner, so branch conditions alone are not a security
boundary. For a public repository use a separate, secured deployment mechanism
instead of this VM runner.

## 2. Confirm the existing VM checkout

SSH into the VM as your existing deployment user. From the checkout used to
start the Docker Compose stack:

```bash
cd ~/zuno-chatbot/Zuno-ChatBot-V2
pwd
git branch --show-current
git remote -v
git status --short
sudo -n docker compose ps
```

The VM checkout must be on the `malay` branch. Switch the VM checkout
deliberately to `malay` before enabling CD if it is currently on another branch.
The checkout must have
no uncommitted or untracked files (ignored `.env` and database files are fine),
and its `origin` must point to the same GitHub repository. Confirm the existing
`.env` is present without printing its contents.

`sudo -n docker compose ps` must succeed without asking for a password because
runner jobs run unattended. Docker access is effectively administrative access;
use a dedicated trusted deployment account and VM. If it fails, have the VM
administrator configure appropriate noninteractive Docker deployment access
before continuing. Do not grant this access to untrusted workflow authors.

## 3. Register the VM runner

In GitHub, open the repository and navigate to:

**Settings → Actions → Runners → New self-hosted runner**

Select Linux and your VM's architecture (`uname -m` on the VM). Execute the
download and verification commands shown by GitHub as the deployment user.
They create a runner directory such as `~/actions-runner`; keep it separate
from the application checkout. For the GitHub-generated `./config.sh` command,
add the dedicated name and label:

```bash
./config.sh --url https://github.com/maitreyamoharil/Zuno-ChatBot-V2 \
  --token YOUR_SHORT_LIVED_RUNNER_REGISTRATION_TOKEN \
  --name zuno-vm --labels zuno-vm
```

Use the real registration token supplied by GitHub. Do not save it in `.env`,
the repository, or GitHub Actions variables. Accept the default work folder.

Install and start the runner as a system service from the runner directory:

```bash
sudo ./svc.sh install "$(whoami)"
sudo ./svc.sh start
sudo ./svc.sh status
```

In GitHub's Runners page, verify the runner is online and has the `zuno-vm`
label along with its default `self-hosted` and `linux` labels. The runner needs
outbound HTTPS to GitHub and the Docker/package registries; no new inbound
firewall rule is needed. See [running the runner as a service](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/configure-the-application).

## 4. Configure repository Actions variables

Go to **Settings → Secrets and variables → Actions → Variables** and create
these repository variables (not secrets):

| Name | Value |
| --- | --- |
| `ZUNO_DEPLOY_PATH` | Absolute path printed by `pwd`, e.g. `/home/malayjain1234/zuno-chatbot/Zuno-ChatBot-V2` |
| `ZUNO_DEPLOY_MODE` | `http` (current base Compose stack) or `https` (Caddy overlay) |
| `ZUNO_DEPLOY_ENABLED` | `true` (enable last, once the runner and branch protection are ready) |

Use `https` if the existing deployment uses `compose.https.yaml`, so the
workflow does not accidentally restore direct HTTP host port mappings. Keep
all real API keys and existing Caddy settings in the VM's ignored `.env`.
CI uses a synthetic session and only the example environment, not live LLM
or user lookup credentials. No additional repository secrets are required.

## 5. Trigger the workflow

Commit and push these project changes to `malay`:

```bash
git add .github/workflows/zuno-ci-cd.yaml deploy/deploy-vm.sh GITHUB_ACTIONS_SETUP.md frontend/index.html frontend/public/favicon.svg frontend/Dockerfile frontend/.dockerignore frontend/nginx.conf README.md DOCKER_DEPLOYMENT.md
git commit -m "Add ZUNO favicon and GitHub Actions CI/CD"
git push origin malay
```

Open GitHub → **Actions → ZUNO CI/CD** and follow the jobs:

1. Backend tests (Python 3.14).
2. Frontend production build (Node.js 24) and favicon verification.
3. Docker integration test: frontend, favicon, direct backend and proxied health,
   and a synthetic SQLite session. It uses an isolated CI-only `zuno-ci` project.
4. Deploy to ZUNO VM after successful CI, if enabled and the branch matches.

You can also use the Run workflow button after the workflow is present on the
repository's default branch. Until it is there, pushes to `malay` still trigger
the checks. For initial setup, if CD was disabled during the first push, enable
the variable and push a subsequent commit (or rerun the workflow if applicable).

## 6. What an automated deployment does

The runner uses the existing checkout, verifies that it is clean and on the
right branch, fetches the exact tested revision, and fast-forwards the checkout.
If a newer revision has already been pushed, the older deployment is skipped.
The deployment job serializes updates, builds both images before changing live
containers, then recreates affected containers with Compose and waits for
health checks. It also checks the frontend, favicon and proxied backend health.
There is no force reset, `docker compose down -v`, database deletion, or `.env`
replacement. The `zuno_zuno_data` volume remains intact.

Check the deployed application on the VM:

```bash
cd ~/zuno-chatbot/Zuno-ChatBot-V2
sudo docker compose ps
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8000/health
```

For HTTPS mode, use the HTTPS Compose file in management commands and verify
through your configured domain. Direct HTTP ports are removed in HTTPS mode.

If a deployment fails, the Actions job reports failure. Inspect the logs
locally on the VM (`sudo docker compose logs --tail=100 backend frontend`)
rather than uploading production user request logs to GitHub. The workflow
does not automatically roll back a partially applied deployment: investigate,
then push a reviewed fix or a revert commit to the deployment branch. Keep
database backups as described in [DOCKER_DEPLOYMENT.md](DOCKER_DEPLOYMENT.md).
