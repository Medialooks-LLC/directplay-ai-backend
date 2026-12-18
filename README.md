# Direct Play AI Search Server

Search your video archive by describing a scene in English or Russian. The server indexes recordings on your own network. In Direct Play, compare matches across cameras and select **Mark** to jump to a moment and add a timeline marker.

[Download the Linux installer](https://github.com/Medialooks-LLC/directplay-ai-backend/releases/latest) · [Installation guide](deployment/linux/README.md) · [Using AI Search](https://docs.medialooks.com/directplay/archive/ai-search)

![Direct Play Archive showing timestamped matches from three cameras for “American football players on the field”](docs/screenshots/desktop-ai-results.jpg)

## What you need

- **Windows workstation:** Direct Play with an AI Search licence.
- **Linux x86-64 server:** NVIDIA GPU with at least 6 GB VRAM, NVIDIA driver and Container Toolkit, Docker Engine, Compose v2 and Python 3.10+. Allow at least 30 GiB free to get started. [Hardware and storage guidance](https://docs.medialooks.com/directplay/ai-server/search-and-sizing)
- **Shared recordings:** Both machines must be able to read the same files. Direct Play sends file paths, not videos. The server opens the archive read-only. [Set up recording access](https://docs.medialooks.com/directplay/ai-server/recording-access)

## Install and connect

On the Linux server, [verify and extract the release archive](deployment/linux/README.md#install-from-a-release-archive) and run `./install.sh` in the extracted folder. Alternatively, use Git:

```sh
git clone https://github.com/Medialooks-LLC/directplay-ai-backend.git
cd directplay-ai-backend/deployment/linux
./install.sh
```

On Ubuntu 22.04, 24.04 or 26.04 LTS, the [guided installer](deployment/linux/README.md#automatic-dependency-setup)
can install missing Docker, Compose and NVIDIA Container Toolkit packages with your approval.
Install the NVIDIA driver first and run the wizard as your normal account, not with `sudo`.

Already cloned? Run `git pull --ff-only` on `main` before starting the wizard. This refreshes the installer and documentation without [updating the running server](deployment/linux/README.md#update-and-back-up).

The Git checkout verifies the latest stable release. The extracted installer uses the version you downloaded. Both use a Docker image pinned by digest.

1. Enter the recordings folder, choose **lan** for a separate workstation and select **warmup** to start the server and download the search model. Restrict access to trusted clients.
2. In Direct Play, open **Settings > AI Search**. Enter the server URL shown by the installer and the contents of `~/directplay-ai/secrets/api-token` (default location). Select **Check server**, then **Save settings**.
3. Open **Archive**, enable **AI**, and try “American football players on the field” or a description from your own footage. The first search takes longer while the server indexes new recordings.

<details>
<summary>View the Linux installation wizard</summary>

![Linux wizard showing server checks, read-only recordings, LAN access and the warmup option before confirmation](docs/screenshots/installation-wizard.jpg)

Use your Linux server's LAN address and recordings folder in place of the examples shown.

</details>

## Server dashboard

Open the dashboard URL shown by the installer to check indexing progress, search times and GPU usage. Sign in as `admin` with the initial password from `~/directplay-ai/secrets/dashboard-password` and change it after signing in.

<details>
<summary>View the server dashboard</summary>

![Direct Play AI dashboard showing server health, search activity and GPU usage over 24 hours](docs/screenshots/server-overview.jpg)

</details>

[Dashboard guide](https://docs.medialooks.com/directplay/ai-server/dashboard) · [Backup and updates](https://docs.medialooks.com/directplay/ai-server/backup-and-updates) · [Third-party notices](THIRD-PARTY-NOTICES.md)
