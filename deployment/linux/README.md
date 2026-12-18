# Direct Play AI Server for Linux

This package configures an on-premises NVIDIA AI search server. Direct Play and
the recordings remain on your own network. No Python packages need to be
installed on the host: inference runs in a prebuilt NVIDIA Docker image from GHCR.

## Requirements

- Linux x86-64, Python 3.10+, Docker Engine and Docker Compose v2.
- NVIDIA GPU with at least 6 GB VRAM; 12-16 GB recommended. 32 GB RAM recommended.
- A working NVIDIA driver and NVIDIA Container Toolkit configured for Docker.
- At least 30 GiB free for initial preparation. Allow additional space for the
  image, model cache, growing index and a second image during updates. Check
  Docker's storage disk as well if it differs from the installation disk.
- Read access to a local recordings folder or a NAS already mounted on Linux.
- Access to GitHub Releases for the installer, GHCR for the image and model repositories
  for the initial model downloads. See [Disconnected sites](#disconnected-sites).

For manual installation, follow the vendors' instructions:

- https://docs.docker.com/engine/install/
- https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html

The installer does not install drivers, modify the firewall, mount a NAS, change
users or add users to the Docker group. Use a dedicated Linux account with
access to Docker and the recordings. Docker access is an administrative
privilege. The container runs with that account's UID/GID, not automatically as
root. NAS permissions must allow the same numeric UID/GID to read its files.
Only one installation per host is supported by this package.

### Automatic dependency setup

Use the **current Git checkout** for this feature. The original v0.4.0
installer archive requires manual prerequisite setup. On Ubuntu 22.04, 24.04
and 26.04 LTS with systemd, install Git, Python and the host NVIDIA driver
first. Run `nvidia-smi` to check the GPU. Start `./install.sh` as the account
that will manage the service, not with `sudo`.

1. The wizard reports each check separately. If packages are missing, review
   the APT commands and type **yes** to install them. Pressing Enter declines.
   The wizard uses `sudo` for administrator commands only. These changes remain
   even if you later cancel Direct Play setup.
2. Clean systems use Ubuntu's `docker.io` and `docker-compose-v2` packages
   (enable Universe and updates). Docker CE installations use the matching
   `docker-compose-plugin`. When needed the wizard adds NVIDIA's stable APT
   repository with a dedicated signing key to install `nvidia-container-toolkit`.
   Use a maintenance window: installing packages can start or restart services.
3. If Docker is inaccessible, run `systemctl status docker` and `docker info`.
   Ask the administrator to grant access if appropriate. Docker group membership
   grants root-level privileges. After a membership change, reconnect to SSH or
   sign out and back in, then rerun the wizard.
4. If the NVIDIA runtime needs configuring, the wizard asks separately before
   modifying `/etc/docker/daemon.json` and restarting Docker. It refuses to do so
   while containers are running. Retry during an idle maintenance window.
   Startup checks GPU access inside the actual server image.

For custom Docker installations, other distributions, and scripted `setup`
or `doctor`, prepare the dependencies manually. The wizard does not remove
conflicting packages or reboot the host.

## Install

Choose one method. Both use a prebuilt Docker image, not a local build.

### Install from GitHub with Git

On the Linux server:

```sh
git clone https://github.com/Medialooks-LLC/directplay-ai-backend.git
cd directplay-ai-backend/deployment/linux
./install.sh
```

If you already cloned the repository and saw **release.json missing**, run
`git pull --ff-only` from the checkout on `main`, then retry `./install.sh` in
`deployment/linux`. Do not create a manifest by hand.

The wizard and scripted setup contact `api.github.com` and GitHub Releases to
find and verify the latest stable installer. They read its manifest in memory
and save the exact image digest in the installation's `compose.json`. Starting
the server again uses that same image. If GitHub access is restricted, use
the release archive below. For scripted setup, run the commands under
[Scripted installation](#scripted-installation) instead of `./install.sh`.

### Install from a release archive

Download the installer and checksum from [GitHub Releases](https://github.com/Medialooks-LLC/directplay-ai-backend/releases).
Choose the Linux x64 installer archive and its matching `.sha256` file, not the
automatic source ZIP.
Use an empty download folder and set VERSION to the release number without the leading v:

```sh
VERSION=0.4.0
sha256sum -c "directplay-ai-$VERSION-linux-x64.tar.gz.sha256" || exit 1
tar -xzf "directplay-ai-$VERSION-linux-x64.tar.gz"
```

Stop if verification fails. Keep the extracted `release.json` with the installer.
It contains the immutable reference to `ghcr.io/medialooks-llc/directplay-ai-backend@sha256:...`.
The version tag is for identification. The installer uses the digest, never `latest`.
No Docker archive, SMB mount for software delivery or GitHub token is required.

## Guided installation

If you started the wizard from Git, continue with step 1. Otherwise, open an
interactive terminal in the extracted folder and run:

```sh
sh install.sh
```

1. **Server checks.** The wizard checks Linux, Docker, Compose and the NVIDIA driver.
2. **Storage.** Accept `~/directplay-ai` or enter a new directory. Its parent must
   exist and have at least 30 GiB free. Enter the Linux recordings path, for
   example `/mnt/recordings`. If it looks empty, check the NAS mount first.
3. **Connection.** Choose **lan** for a separate Windows workstation. Enter a
   private IPv4 address assigned to the Linux server and an available port
   (default `9541`). **local** only listens on `127.0.0.1`. Limit LAN access to
   trusted clients with Docker-aware firewall rules before you continue.
4. **Review.** Choose **start** to download the image and launch the server,
   **warmup** to start and prepare the search model, or **configure** to save
   settings only. Type **yes** to apply, **edit** to change your answers, or
   press Enter to cancel the Direct Play configuration. Previously approved
   system changes are not undone.
5. **Installation.** The wizard prints the API and dashboard URLs and paths to
   credentials, never the secret values. For **configure**, run the displayed
   start command before connecting. If startup fails, correct the problem and
   retry that command. Running the wizard again does not reset an installation.

Set `NO_COLOR=1` for plain output. Use `sh install.sh --help` for all commands.

## Scripted installation

Use these commands **instead of** the wizard. For Direct Play on another
workstation, bind to the Linux server's LAN IPv4:

```sh
sh install.sh setup --archive /mnt/recordings --bind 192.168.10.50
sh install.sh start
sh install.sh warmup
```

Replace the example address with your server's actual LAN IP. Restrict the
published port to trusted workstations using the network/host firewall. Docker
published ports require Docker-aware firewall rules; do not assume UFW alone
blocks them. Do not forward this port to the Internet. Use a VPN or an HTTPS
reverse proxy for access across untrusted networks.

Setup writes `~/directplay-ai` with owner-only permissions and never overwrites
an existing installation. Select a different location with the global option:

```sh
sh install.sh --directory /srv/directplay-ai setup --archive /mnt/recordings
```

Use the same `--directory` for all later commands. The account must own that
directory. Do not alternate between normal-user and `sudo` invocations.

Start checks GPU access inside the actual release image. API readiness does not
mean every model is loaded. Warmup downloads/loads the search model; the first
meaning check can also download and load its own model. Keep the data directory
to avoid downloading models again. No media is uploaded to a cloud AI service.

## Disconnected sites

The standard installer requires GHCR access on start and update. For a restricted
site, use an approved internal registry mirror reachable by the server.
Mirror the exact Linux/amd64 image specified in the release and verify the
mirror digest with your administrator. Pass the approved mirror reference
as `--image registry.example.org/directplay-ai@sha256:<digest>` on setup and
update, replacing the example with the real address and full digest. A local
model cache alone does not replace the image registry.

The Docker image does not include search and vision model weights.
On an internet-connected Linux staging computer, use the same release, run
warmup, try a representative search and run **Check the meaning** if required.
Stage any other required modes before disconnecting. Stop the staging server.
Transfer only the model cache from `~/directplay-ai/data/huggingface/hub`,
preserving file permissions and relative symlinks. Do not copy tokens, accounts,
indexes or the staging installation's secrets.

On the offline server add `--offline-models` to **setup**, then restore the
cache under `~/directplay-ai/data/huggingface/hub` before **start**. Give the
installation account read access. Start, warm up and test each required search
mode. A missing model must be prepared on the connected machine.
Keep the previous image digest available on the mirror for recovery.

## Connect Direct Play

In Direct Play AI settings set:

- Server: `http://<server LAN IP>:9541/`.
- Token: the contents of `~/directplay-ai/secrets/api-token`.

Open `http://<server LAN IP>:9541/dashboard` for server administration. User:
`admin`; the generated initial password is in
`~/directplay-ai/secrets/dashboard-password`. Change it after sign-in. This
file is a bootstrap credential; changing it does not reset an existing user.

Both secret files are mode 0600 and are mounted as Compose secrets, not put in
the Compose environment. Do not include them in support requests. A valid
Direct Play AI Search edition licence is still required by Direct Play.

The archive is mounted **read-only** at `/archive`. Paths outside that root,
including symbolic links pointing outside it, are refused. Direct Play's
Windows paths are mapped automatically when their relative layout matches.
For an explicit mapping, stop the server, add `AI_SEARCH_ARCHIVE_MAPPINGS` under
the service's `environment` in `compose.json` (for example
`"D:\\Recordings=/archive"`), and start again. Requests cannot change the
allowed archive roots. Face indexing is off in this installation by default.

## Operate

```sh
sh install.sh status
sh install.sh logs
sh install.sh doctor
sh install.sh stop
```

The container restarts after a host reboot if Docker starts automatically.
Logs rotate. Stop preserves the index, models, accounts, credentials and
recordings. Doctor reports hardware and container status; it does not print
credentials. Logs may contain recording paths and queries: review before sharing.
The supervisor may run without VLM on insufficient hardware: check the profile
and warnings in the dashboard, not only the API readiness message.

If the NAS is disconnected, remount it before starting or indexing. Do not
index an empty replacement mount, which can be mistaken for deleted files.

## Update and Back Up

Finish/cancel indexing and searches in the dashboard during a maintenance
window. Then stop the server and make a backup of the **entire installation
directory**, including `data`, `secrets` and `compose.json`, using your backup
tool. Store it securely: it contains credentials and archive metadata. Keep the
old image available. Check the release notes for index migrations first.

For the latest stable release, run `git pull --ff-only` on `main` and use the
checkout's `deployment/linux` folder. Pulling the repository does not update
the running service. To target a specific release instead, verify and extract
its installer into a fresh folder and run the update there. Both methods pin
the image by digest:

```sh
sh install.sh update --confirm-idle-and-backed-up
```

The confirmation is your acknowledgement: the installer does not determine
whether operators have active searches. Update pulls the pinned image and saves the old
Compose configuration before switching images. It does not erase the data or
automatically roll back. On failure inspect `status` and `logs`. An older image
may not read a newer index; restore the matching stopped backup for a downgrade.

No uninstall or cleanup command deletes the recordings, index or backups.
The Docker image, model cache and host prerequisites are separate from
the GitHub installer.
