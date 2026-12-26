# Free VM deployment

This deployment runs the combined repository on one **existing Ubuntu 24.04 Linux VM**. Caddy serves HTTPS, FastAPI serves the V3 site and API on one origin, the worker processes background work, PostgreSQL persists product data, and Ollama runs `qwen2.5:3b` locally. It does not require an embedding service: `KNOWLEDGE_EMBEDDINGS=none` uses the existing lexical retrieval path. Live merchant actions stay in mock mode.

This is a continuously running **small pilot**, not a high-availability service. Docker restarts services after crashes and host reboot; a timer restarts unhealthy application services. No free provider guarantees uninterrupted availability. A single VM, its disk, network and account are failure points.


The private PostgreSQL service uses a host-local TLS certificate for the Compose hostname `db`. Before a manual Compose start, run `bash deployments/free/provision-db-tls.sh "$D2C_CONFIG_DIR"` against the initialized host configuration. The deploy script does this automatically. Preserve the directory and mode-600 private key on reruns. An expired or inconsistent certificate fails verification and needs deliberate rotation. The PostgreSQL migration job runs the standard migrations and then applies the restricted `d2c_app` auth policies for this stack. Runtime containers mount only the public trust anchor.

## 1. Obtain an eligible free host

The scripts do **not** create a cloud account, VM, paid resource, DNS account, or GitHub secret. Use an existing free Linux VM with at least 2 CPU cores, 12 GB RAM, and 40 GB disk. Keep at least 8 GB disk free for builds and rollback images; 60 GB or more is preferable for model downloads, images and backups.

Oracle's current [Always Free documentation](https://docs.oracle.com/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) lists an eligible Ampere A1 allowance equivalent to **2 OCPUs and 12 GB RAM**, with shared boot/block storage limits. Read your account's console eligibility before creating anything: availability, home-region restrictions, capacity and idle reclamation apply. Do not select an ineligible shape, exceed the free allocation, or upgrade to a paid plan for this procedure. Free capacity might be unavailable. The repository cannot solve an unavailable cloud allocation.

Use Ubuntu 24.04, a public IP, and a public DNS hostname pointing at that IP. An existing domain or a free DNS hostname can be used; purchasing a domain is not required. Allow inbound TCP 80/443, optional UDP 443, and SSH from trusted administrative sources in both the cloud security rules and host firewall. GitHub-hosted runner addresses change; allow only the deployment access policy you are comfortable maintaining. Keep PostgreSQL 5432, Ollama 11434, gateway 8000 private.

Verify the VM SSH host fingerprint through the provider console before trusting it. Never paste a private key or environment file into chat or a GitHub issue.

## 2. Bootstrap once

Commit the deployment files manually, review them, and push your chosen commit. From PowerShell in the repository, substituting the real SSH target:

```powershell
$releaseSha = git rev-parse HEAD
git archive --format=tar.gz -o "$env:TEMP\d2c-$releaseSha.tar.gz" $releaseSha
scp "$env:TEMP\d2c-$releaseSha.tar.gz" ubuntu@YOUR_VM:/tmp/d2c-bootstrap.tar.gz
ssh ubuntu@YOUR_VM
```

On the VM:

```bash
mkdir -p ~/d2c-bootstrap
tar -xzf /tmp/d2c-bootstrap.tar.gz -C ~/d2c-bootstrap
sudo bash ~/d2c-bootstrap/deployments/free/bootstrap.sh support.your-hostname.org you@example.org ubuntu
```

Use the existing SSH user's name as the last argument. Bootstrap installs Docker, Compose, age encryption and systemd timers. It creates `/opt/d2c/shared/` environment files with mode 600, independent database migration/application passwords, a session signing secret, an encryption key and metrics token. The backup recovery key lives in `/opt/d2c/recovery/age.key`. Existing complete configuration is preserved; partial configuration fails rather than silently changing database credentials.

**Securely copy `/opt/d2c/shared/` and `/opt/d2c/recovery/age.key` off the VM now.** Store the private recovery key separately from encrypted backups. Losing the encryption/session configuration can make restored credentials unusable. These files must never enter Git, Docker build context, artifacts or logs. The bootstrap does not open cloud firewall rules or modify your account's billing settings.

The deployment SSH user needs noninteractive `sudo` for the versioned deployment script. The default Ubuntu cloud account commonly has this; confirm with `sudo -n true`. Treat that SSH key as privileged host access. Use a dedicated key and restrict who can change the workflow or protected production environment. A sudo rule allowing arbitrary release scripts is effectively root access; do not describe it as a restricted deployment account.

## 3. Configure GitHub deployment

The workflow is `.github/workflows/free-deploy.yml`. It runs automatically on pushes to `main` and can also be dispatched manually. For this free path it runs only for a **public repository**, avoiding private runner quota charges. Standard public-repository runners are used; no larger paid runners, registry, managed database or model API is provisioned.

In GitHub, create the environment **`free-production`**. Set these environment secrets:

| Secret | Value |
| --- | --- |
| `FREE_VM_HOST` | VM hostname or public IP, without a scheme |
| `FREE_VM_USER` | Existing SSH deployment username |
| `FREE_VM_SSH_KEY` | Dedicated deployment private SSH key |
| `FREE_VM_KNOWN_HOSTS` | Verified OpenSSH `known_hosts` line for that exact target |

Do not blindly trust `ssh-keyscan` output. Verify its fingerprint against the console first. Put the corresponding **public** deployment key in the VM user's `~/.ssh/authorized_keys`.

Set repository variable **`FREE_DEPLOY_ENABLED=true`** only after bootstrap, DNS, ingress and secrets are ready. If unset, CI can run but deployment stays skipped. Keep this variable false to disable new deployments. Protect `main` with required checks. Optional GitHub environment reviewers add a manual approval gate; omit that gate if you want automatic deployment after checks pass.

The older scheduled real-provider evaluations are also gated behind `PAID_EVALS_ENABLED=true`. Leave that variable unset for this free setup; local mock CI does not need OpenAI or Pinecone secrets.

The pipeline requires all three checks before SSH deployment:

1. Backend tests, dependency vulnerability audit and Linux shell syntax checks.
2. Existing PostgreSQL isolation checks and browser journeys with deterministic model doubles. These test behavior, not model quality.
3. Build the actual gateway image; start an isolated production-mode PostgreSQL/gateway/worker stack; test signup, tenant settings, role boundaries and worker readiness. This job does not download or invoke a model.

Deployment uploads a Git archive of the **exact tested commit SHA**, builds on the VM and starts the inference profile, including its model download. No development `.env`, local SQLite database or untracked file is uploaded. Builds and model downloads require network and can fail. The first release can take several minutes. ARM VM execution has to be checked on that actual host; an amd64 CI run does not establish ARM compatibility.

## 4. Startup, updates and rollback

`deploy.sh` serializes deployments, checks disk space, builds images, starts PostgreSQL, runs migrations with the privileged role, pulls the local model, starts the worker/gateway, then checks readiness and public HTTPS before switching `/opt/d2c/current` to the release.

For an initial manual deployment, upload the committed archive under `/tmp/d2c-<full-SHA>.tar.gz`, then run on the VM:

```bash
sha=YOUR_FULL_40_CHARACTER_COMMIT_SHA
mkdir -p "/opt/d2c/releases/$sha"
tar -xzf "/tmp/d2c-$sha.tar.gz" -C "/opt/d2c/releases/$sha"
sudo bash "/opt/d2c/releases/$sha/deployments/free/deploy.sh" "$sha"
```

`restart: unless-stopped` and enabled Docker service recover containers after host reboot. The readiness check includes the worker heartbeat. Every minute the watchdog checks application health and restarts unhealthy gateway/Ollama containers; an unhealthy API also triggers a worker restart. Failures are recorded in journald. This is local recovery, **not external monitoring or a notification integration**. A stopped/deleted VM needs provider/operator recovery.

If an update fails, the script requests the previous gateway, worker and edge images (and the preceding frontend if that release used one). It preserves PostgreSQL and never automatically reverses migrations. Application rollback only works if the migration remains compatible with the preceding release. Use additive migrations, verify readiness, and take a backup before a schema change. This is not blue/green deployment: users may see a short interruption. Failed initial deployments have no preceding version to restore.

Containers have memory limits, inference is serialized, output/context sizes are bounded, requests have timeouts, and logs rotate. Image/release storage still grows: monitor disk and remove only confirmed obsolete releases/images after retaining the current and previous working version. **Never run `docker compose down --volumes`, `docker volume prune`, or a blanket prune against production.** CI's volume deletion is confined to its isolated disposable stack.

## 5. Verify the live product

After deployment, on your computer:

```powershell
Invoke-RestMethod https://YOUR_HOST/health
Invoke-RestMethod https://YOUR_HOST/ready
Start-Process https://YOUR_HOST/
```

Readiness should return `ready=true`, `db=ok`, `worker=ok`. Sign up as a new owner, upload your own policy PDF, confirm indexing completes, ask a policy question in the customer widget and inspect its citation. Try a question absent from the policy and confirm abstention or human handoff. Test the operator desk, reply and approval paths. Confirm refund tools are clearly mock and no real transaction is represented as paid.

On the VM, inspect status without printing environment files:

```bash
cd /opt/d2c/current
export D2C_RELEASE=$(basename "$(readlink -f /opt/d2c/current)")
export D2C_CONFIG_DIR=/opt/d2c/shared D2C_PROJECT=d2c_free
sudo --preserve-env=D2C_RELEASE,D2C_CONFIG_DIR,D2C_PROJECT docker compose --profile inference -f deployments/free/compose.yml ps
sudo journalctl -u d2c-watchdog.service -n 40 --no-pager
sudo systemctl list-timers d2c-backup.timer d2c-watchdog.timer
```

Local CPU generation is the biggest uncertainty. The default model timeout is 25 seconds per call, context 4096 tokens and output 256 tokens. These bounds limit waiting; they do **not** prove the model can finish on a 2-core VM. Record real completion rate, citation correctness, abstention accuracy, p50/p95 latency, memory and CPU usage with representative questions before opening a public pilot. If the model is too slow, reduce the model size and re-evaluate, or use a host you already have with adequate capacity. Do not silently switch to a paid API.

## 6. Backups and recovery

A daily systemd timer creates a PostgreSQL custom-format dump and encrypts it with age under `/opt/d2c/backups/`; seven days are retained. It uses `pipefail` and a temporary file so a failed dump does not become a successful backup. Manually test with:

```bash
sudo bash /opt/d2c/current/deployments/free/backup.sh
sudo journalctl -u d2c-backup.service -n 40 --no-pager
```

**These backups are on the same VM. They do not protect against VM/disk loss until you copy the encrypted dumps off-host.** Off-host transfer needs a destination you control and is not configured automatically. Use existing private storage or download the ciphertext to your computer; a public GitHub repository/artifact is not an appropriate backup destination. Protect encryption keys separately. With only daily backups the intended recovery-point target is up to 24 hours of data loss, and host loss can lose everything unless off-host copying is in place. No recovery-time guarantee has been measured.

Before accepting real users, perform a recovery drill on a separate disposable PostgreSQL 16 instance: decrypt a copied dump with `age --decrypt -i age.key`, restore using `pg_restore --no-owner --no-acl --exit-on-error`, inspect schema/tenant row counts, and run application isolation checks against the restored database. Recreate the restricted application role and its privileges; preserve the original session/credential keys. Restoring as a superuser alone does not verify application RLS permissions. Do not pipe a restore into the running production database. A full recovery procedure must also restore the host configuration, current application release and DNS.

## 7. Boundaries before launch

This implementation supplies deployable infrastructure and automated gates. A successful local test does not mean it is deployed. The following still require the actual host/account: verified free allocation, DNS/TLS, SSH setup, first successful Actions deployment, a reboot/restart drill, model performance/quality checks, external uptime alerts and an off-host backup/restore drill. Do not advertise 24/7 guaranteed availability, high availability, live payments or verified model quality from this configuration alone.

See [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https), [Ollama Docker deployment](https://docs.ollama.com/docker) for the service behavior used here. Keep dependencies, model versions and database security patches maintained; a green pipeline today is not a permanent production guarantee.
