#!/usr/bin/env python3
"""Customer Linux installation manager. Requires Python 3.10+ and Docker Compose v2."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import http.client
import io
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zlib


GHCR = "ghcr.io/medialooks-llc/directplay-ai-backend"
REPOSITORY = "Medialooks-LLC/directplay-ai-backend"
RELEASES = f"https://github.com/{REPOSITORY}/releases"


def image_reference(value: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9./:_-]*@sha256:[a-f0-9]{64}", value):
        raise ValueError("Use the immutable image@sha256:digest supplied with the release, not latest")
    return value


def download(url: str, limit: int) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        if not response.geturl().startswith("https://"):
            raise ValueError("Expected an HTTPS download")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Release download exceeds the size limit")
    return data


def latest_manifest() -> dict:
    print("  Checking the latest stable Direct Play AI release on GitHub ...", flush=True)
    try:
        release = json.loads(download(f"https://api.github.com/repos/{REPOSITORY}/releases/latest", 1024**2))
        tag = release["tag_name"]
        if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
            raise ValueError("Expected a stable version")
        name = f"directplay-ai-{tag[1:]}-linux-x64.tar.gz"
        asset, = (item for item in release["assets"] if item["name"] == name)
        url = f"{RELEASES}/download/{tag}/{name}"
        checksum = download(url + ".sha256", 1024).decode("ascii").split()
        package = download(url, 512 * 1024)
        digest = hashlib.sha256(package).hexdigest()
        if checksum != [digest, name] or asset["digest"] != "sha256:" + digest:
            raise ValueError("Installer SHA-256 mismatch")

        # Read only metadata. Never unpack or execute downloaded code in the checkout.
        with gzip.GzipFile(fileobj=io.BytesIO(package)) as stream:
            content = stream.read(2 * 1024**2 + 1)
        if len(content) > 2 * 1024**2:
            raise ValueError("Unpacked installer exceeds the size limit")
        with tarfile.open(fileobj=io.BytesIO(content), mode="r:") as archive:
            entry, = (item for item in archive if item.name == "release.json")
            if not entry.isfile() or entry.size > 4096:
                raise ValueError("Invalid release.json")
            metadata = json.load(archive.extractfile(entry))
        if not isinstance(metadata, dict) or metadata.get("version") != tag[1:]:
            raise ValueError("Release version mismatch")
        return metadata
    except (OSError, EOFError, http.client.HTTPException, tarfile.TarError, zlib.error,
            ValueError, KeyError, TypeError) as error:
        raise ValueError(f"Could not verify the latest release ({error}). "
                         f"Download and verify the Linux installer manually: {RELEASES}/latest") from error


def release_image(manifest: Path) -> str:
    try:
        metadata = json.loads(manifest.read_text(encoding="utf-8"))
    except FileNotFoundError:
        # Only the repository layout may opt into the latest release. A damaged
        # extracted installer must never silently switch to another version.
        if (manifest.is_symlink() or manifest.parent.parts[-2:] != ("deployment", "linux")
                or not (manifest.parent.parent.parent / ".git").exists()):
            raise ValueError(f"Missing release.json. Extract the complete Linux installer from {RELEASES}") from None
        metadata = latest_manifest()
    if not isinstance(metadata, dict) or not isinstance(metadata.get("image"), str):
        raise ValueError("Invalid image in release.json")
    ref = image_reference(metadata["image"])
    if not ref.startswith(GHCR + "@"):
        raise ValueError("Unexpected release registry. Use --image explicitly for an approved mirror.")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?", str(metadata.get("version"))):
        raise ValueError("Invalid version in release.json")
    print(f"  Release: {metadata['version']}  |  GHCR")
    return ref


def image_id(value: str) -> str:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise ValueError("Invalid Docker image ID")
    return value


def local_tag(identifier: str) -> str:
    return "directplay-ai-backend:offline-" + image_id(identifier).split(":")[1]


def verify_local(tag: str) -> None:
    actual = run(["docker", "image", "inspect", "--format", "{{.Id}}", tag],
                 text=True, stdout=subprocess.PIPE).stdout.strip()
    if local_tag(actual) != tag:
        raise ValueError("Loaded image differs from the release. Import the matching archive again.")


def import_image(manifest: Path) -> str:
    """Import the separately supplied Docker archive only after verifying its checksum."""
    release = json.loads(manifest.read_text(encoding="utf-8"))
    tag = local_tag(release["image_id"])
    version = release["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?", version):
        raise ValueError("Invalid release version")
    path = manifest.parent / f"directplay-ai-{version}-linux-x64.docker.tar.gz"
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        if digest.hexdigest() != release["image_sha256"]:
            raise ValueError(f"Checksum mismatch: {path.name}. Use the matching Docker archive.")
        stream.seek(0)
        run(["docker", "image", "load"], stdin=stream)
    verify_local(tag)
    return tag


def run(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=True, **kwargs)


def compose(directory: Path, *args: str, **kwargs) -> subprocess.CompletedProcess:
    return run(["docker", "compose", "--project-name", "directplay-ai", "--project-directory", str(directory),
                "--file", str(directory / "compose.json"), *args], **kwargs)


NVIDIA_REPO = "https://nvidia.github.io/libnvidia-container"
NVIDIA_KEY_SHA256 = "c880576d6cf75a48e5027a871bac70fd0421ab07d2b55f30877b21f1c87959c9"
NVIDIA_KEY = "/usr/share/keyrings/directplay-nvidia.asc"
NVIDIA_LIST = "/etc/apt/sources.list.d/directplay-nvidia.list"


def probe(*args: str) -> str:
    try:
        return run(list(args), capture_output=True, text=True, timeout=15).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def ubuntu_host() -> bool:
    try:
        info = platform.freedesktop_os_release()
    except OSError:
        return False
    return (info.get("ID") == "ubuntu" and info.get("VERSION_ID") in {"22.04", "24.04", "26.04"}
            and Path("/run/systemd/system").is_dir() and Path("/usr/bin/apt-get").is_file())


def installed(package: str) -> bool:
    return probe("dpkg-query", "-W", "-f=${Status}", package).endswith(" ok installed")


def missing_packages(engine: bool, plugin: bool, toolkit: bool) -> list[str]:
    packages = []
    ce = installed("docker-ce") or installed("docker-ce-cli")
    if not engine:
        packages.append("docker-ce" if ce else "docker.io")
    if not plugin:
        packages.append("docker-compose-plugin" if ce else "docker-compose-v2")
    if not toolkit:
        packages.append("nvidia-container-toolkit")
    return packages


def admin_prefix() -> list[str]:
    if os.geteuid() == 0:
        return []
    if not Path("/usr/bin/sudo").is_file():
        raise ValueError("Administrator access is required. Ask the server administrator to install the missing components.")
    return ["/usr/bin/sudo"]


def toolkit_source_needed() -> bool:
    # Prefer the administrator's existing repository or mirror.
    if probe("apt-cache", "madison", "nvidia-container-toolkit"):
        return False
    sources = Path("/etc/apt/sources.list.d")
    for path in [Path("/etc/apt/sources.list"), *sources.glob("*.list"), *sources.glob("*.sources")]:
        if path.is_file() and NVIDIA_REPO in path.read_text(errors="replace"):
            return False
    return True


def add_toolkit_source(prefix: list[str]) -> None:
    key = download(NVIDIA_REPO + "/gpgkey", 16384)
    if hashlib.sha256(key).hexdigest() != NVIDIA_KEY_SHA256:
        raise ValueError("NVIDIA signing key changed. Verify the vendor instructions and configure the repository manually.")
    source = f"deb [arch=amd64 signed-by={NVIDIA_KEY}] {NVIDIA_REPO}/stable/deb/amd64 /\n".encode()
    for path, data in ((NVIDIA_KEY, key), (NVIDIA_LIST, source)):
        target = Path(path)
        if target.is_symlink() or target.exists():
            if not target.is_symlink() and target.is_file() and target.read_bytes() == data:
                continue
            raise ValueError(f"Will not overwrite {path}. Check the NVIDIA repository configuration.")
        run([*prefix, "/usr/bin/tee", path], input=data, stdout=subprocess.DEVNULL)
        run([*prefix, "/usr/bin/chmod", "0644", path])


def install_dependencies(packages: list[str]) -> None:
    prefix = admin_prefix()
    add_repo = "nvidia-container-toolkit" in packages and toolkit_source_needed()
    if add_repo:
        print(f"  Add NVIDIA's stable APT repository: {NVIDIA_REPO}/stable/deb/amd64")
        print(f"  Repository files: {NVIDIA_KEY}, {NVIDIA_LIST}")
    update = [*prefix, "/usr/bin/apt-get", "update"]
    install = [*prefix, "/usr/bin/apt-get", "install", "--no-remove", "--no-upgrade", "-y", *packages]
    print(f"  {shlex.join(update)}\n  {shlex.join(install)}")
    print("  These system changes take effect now. Installing Docker can start its service.")
    print("  Use a maintenance window on shared servers. APT may restart affected services.")
    if choice("Install missing dependencies now? (no / yes)", ("no", "yes", "n", "y")) not in ("yes", "y"):
        raise ValueError("No packages installed. Install the missing prerequisites and rerun ./install.sh.")
    if prefix:
        run([*prefix, "-v"])
    if add_repo:
        add_toolkit_source(prefix)
    try:
        run(update)
        run(install)
    except subprocess.CalledProcessError as error:
        raise ValueError("APT failed. Check the errors above and your configured repositories "
                         "(Ubuntu universe or Docker CE), then rerun ./install.sh.") from error


def system_docker() -> bool:
    if os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT"):
        return False
    if not shutil.which("docker"):
        return not shutil.which("dockerd")
    host = probe("docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    return (host in ("unix:///var/run/docker.sock", "unix:///run/docker.sock")
            and shutil.which("docker") == "/usr/bin/docker"
            and any(installed(p) for p in ("docker.io", "docker-ce", "docker-ce-cli", "docker-cli")))


def configure_runtime() -> None:
    if not system_docker() or not Path("/usr/bin/nvidia-ctk").is_file():
        raise ValueError("Configure the NVIDIA runtime for this Docker installation manually, then rerun ./install.sh.")
    prefix = admin_prefix()
    configure = [*prefix, "/usr/bin/nvidia-ctk", "runtime", "configure", "--runtime=docker"]
    restart = [*prefix, "/usr/bin/systemctl", "restart", "docker"]
    print("  NVIDIA setup modifies /etc/docker/daemon.json and restarts Docker.")
    print(f"  {shlex.join(configure)}\n  {shlex.join(restart)}")
    if choice("Configure and restart Docker now? (no / yes)", ("no", "yes", "n", "y")) not in ("yes", "y"):
        raise ValueError("Configure the NVIDIA runtime during a maintenance window, then rerun ./install.sh.")
    active = run(["/usr/bin/docker", "ps", "-q"], capture_output=True, text=True, timeout=15)
    if active.stdout.strip():
        raise ValueError("Containers are running. No Docker configuration or restart attempted. Retry when idle.")
    run(configure)
    run(restart)


def prerequisites(*, interactive: bool = False, recheck: bool = False) -> None:
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "amd64"):
        raise ValueError("This package supports Linux x86-64")
    gpu = probe("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader")
    docker = shutil.which("docker")
    runtimes = probe("docker", "info", "--format", "{{json .Runtimes}}") if docker else ""
    compose_version = probe("docker", "compose", "version", "--short") if docker else ""
    plugin = bool(re.match(r"^v?(?:[2-9]|[1-9][0-9]+)\.", compose_version))
    runtime = bool(runtimes and "nvidia" in json.loads(runtimes))
    toolkit = runtime or bool(shutil.which("nvidia-ctk") and shutil.which("nvidia-container-runtime"))
    engine = bool(runtimes or shutil.which("dockerd") or installed("docker.io") or installed("docker-ce"))
    checks = [("NVIDIA GPU and driver", bool(gpu), gpu), ("Docker Engine", engine, ""),
              ("Docker Compose plugin", plugin, compose_version), ("NVIDIA Container Toolkit", toolkit, "")]
    for label, ok, detail in checks:
        print(f"  [{'OK' if ok else 'MISSING':7}] {label}" + (f": {detail}" if detail else ""))
    if not gpu:
        raise ValueError("No working NVIDIA GPU detected. Install or repair the host driver and check nvidia-smi.")
    if engine and not runtimes:
        raise ValueError("Docker is installed but inaccessible. Check 'systemctl status docker' and 'docker info'. "
                         "If permission is denied, ask your administrator about Docker group access (root-level), "
                         "then sign out, sign back in and retry.")
    if not (engine and plugin and toolkit):
        if recheck:
            raise ValueError("Some checks still fail after APT installation. Check the packages above and retry.")
        if not interactive or not ubuntu_host():
            raise ValueError("Install the missing components manually. Automatic setup requires the Ubuntu LTS wizard.")
        if not system_docker():
            raise ValueError("Custom Docker installation or context detected. Install missing components manually.")
        install_dependencies(missing_packages(engine, plugin, toolkit))
        print("  Rechecking installed components ...")
        return prerequisites(interactive=True, recheck=True)
    if not runtime:
        print("  [SETUP  ] NVIDIA runtime not registered with Docker")
        if not interactive or not ubuntu_host():
            raise ValueError("Configure the NVIDIA Container Toolkit for Docker and restart Docker when idle.")
        configure_runtime()
        return prerequisites()
    print("  [OK     ] Docker access and NVIDIA runtime")


def write_new(path: Path, text: str, mode: int = 0o600) -> None:
    with path.open("x", encoding="utf-8") as stream:
        os.chmod(path, mode)
        stream.write(text)


def save(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".new")
    write_new(temporary, json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def compose_config(image: str, archive: Path, data: Path, bind: str, port: int, uid: int, gid: int,
                   *, offline: bool = False) -> dict:
    # Compose interpolates dollar signs even in JSON configuration files.
    archive_source = str(archive).replace("$", "$$")
    data_source = str(data).replace("$", "$$")
    service = {
        "image": image if offline else image_reference(image), "platform": "linux/amd64", "restart": "unless-stopped", "init": True,
        "user": f"{uid}:{gid}", "command": ["python", "-m", "app.deployment"],
        "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "read_only": True,
        "tmpfs": ["/tmp:size=1g,mode=1777"], "stop_grace_period": "90s",
        "ports": [{"target": 9540, "published": str(port), "host_ip": bind, "protocol": "tcp"}],
        "environment": {
            "AI_SEARCH_API_TOKEN_FILE": "/run/secrets/api_token",
            "AI_SEARCH_DASHBOARD_PASSWORD_FILE": "/run/secrets/dashboard_password",
            "AI_SEARCH_DB_PATH": "/data/lancedb", "AI_SEARCH_ARCHIVE_ROOTS": "/archive",
            "AI_SEARCH_ALLOWED_ROOTS": "/archive", "AI_SEARCH_FACES": "false",
            "AI_SEARCH_PRELOAD": "false", "HF_HOME": "/data/huggingface", "HOME": "/data",
            "NVIDIA_DRIVER_CAPABILITIES": "compute,utility,video",
        },
        "secrets": ["api_token", "dashboard_password"],
        "volumes": [
            {"type": "bind", "source": archive_source, "target": "/archive", "read_only": True,
             "bind": {"create_host_path": False}},
            {"type": "bind", "source": data_source, "target": "/data", "bind": {"create_host_path": False}},
        ],
        "deploy": {"resources": {"reservations": {"devices": [
            {"driver": "nvidia", "count": 1, "capabilities": ["gpu"]}]} }},
        "logging": {"driver": "json-file", "options": {"max-size": "10m", "max-file": "5"}},
        "healthcheck": {"test": ["CMD", "python", "-c",
            "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9540/health',timeout=4)"],
            "interval": "30s", "timeout": "5s", "start_period": "120s", "retries": 3},
    }
    if offline:
        service["pull_policy"] = "never"
    return {"services": {"ai-search": service}, "secrets": {
        "api_token": {"file": "./secrets/api-token"},
        "dashboard_password": {"file": "./secrets/dashboard-password"}}}


def check_directory(directory: Path) -> int:
    if directory.exists():
        raise ValueError("Installation directory already exists; settings were not overwritten")
    if not directory.parent.is_dir() or not os.access(directory.parent, os.W_OK | os.X_OK):
        raise ValueError("Choose a new directory inside an existing writable folder")
    free = shutil.disk_usage(directory.parent).free
    if free < 30 * 1024**3:
        raise ValueError("At least 30 GiB free required for models, data and image preparation")
    return free // 1024**3


def recordings(value: str, directory: Path) -> Path:
    if not value.strip():
        raise ValueError("Enter the path to the recordings on this server")
    archive = Path(value).expanduser().resolve()
    if not archive.is_dir() or not os.access(archive, os.R_OK | os.X_OK):
        raise ValueError("Archive must be an existing readable directory (mount the NAS first)")
    if archive == directory or archive in directory.parents or directory in archive.parents:
        raise ValueError("Archive and installation directories must be separate, not nested")
    return archive


def setup(args) -> None:
    prerequisites()
    directory = args.directory
    check_directory(directory)
    archive = recordings(args.archive or input("Recordings folder on this Linux host: ").strip(), directory)
    manifest = Path(__file__).with_name("release.json")
    release = json.loads(manifest.read_text()) if manifest.is_file() else {}
    offline = not args.image and "image_id" in release
    bind = str(ipaddress.IPv4Address(args.bind))
    if not 1 <= args.port <= 65535:
        raise ValueError("Port must be from 1 to 65535")
    if args.bind != "127.0.0.1":
        print("LAN access selected: restrict this port with the HOST/NETWORK firewall. Use HTTPS for untrusted networks.")
    image = import_image(manifest) if offline else (
        image_reference(args.image) if args.image else release_image(manifest))
    configure(directory, archive, image, bind, args.port, offline, getattr(args, "offline_models", False))
    print(f"Configured {directory}. No container started. Run: {command(directory, 'start')}")
    print(f"Secrets: {directory / 'secrets'} (API token for Direct Play; dashboard user: admin).")


def configure(directory: Path, archive: Path, image: str, bind: str, port: int,
              offline: bool = False, offline_models: bool = False) -> None:
    directory.mkdir(mode=0o700)
    (directory / "data").mkdir(mode=0o700)
    (directory / "secrets").mkdir(mode=0o700)
    write_new(directory / "secrets/api-token", secrets.token_urlsafe(36) + "\n")
    write_new(directory / "secrets/dashboard-password", secrets.token_urlsafe(36) + "\n")
    config = compose_config(image, archive, directory / "data", bind, port, os.getuid(), os.getgid(), offline=offline)
    if offline_models:
        config["services"]["ai-search"]["environment"].update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    write_new(directory / "compose.json", json.dumps(config, indent=2) + "\n")
    compose(directory, "config", "--quiet")


def wait_ready(directory: Path, timeout: int) -> None:
    config = json.loads((directory / "compose.json").read_text())
    port = config["services"]["ai-search"]["ports"][0]
    address = "127.0.0.1" if port["host_ip"] == "0.0.0.0" else port["host_ip"]
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urllib.request.urlopen(f"http://{address}:{port['published']}/health", timeout=4) as response:
                info = json.load(response)
            if not info.get("auth_required"):
                raise ValueError("Server is reachable but API authentication is not enabled")
            print("API ready. Model weights may still download on the first search; check status and logs.")
            return
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if time.monotonic() >= deadline:
                raise ValueError("Readiness timed out. Container was left intact; use status and logs to diagnose")
            time.sleep(2)


def check_image(directory: Path, *, pull: bool) -> None:
    service = json.loads((directory / "compose.json").read_text()).get("services", {}).get("ai-search", {})
    if service.get("pull_policy") == "never":
        verify_local(service["image"])
    elif pull:
        compose(directory, "pull")


def start(directory: Path) -> None:
    check_image(directory, pull=True)
    compose(directory, "run", "--rm", "--no-deps", "ai-search", "nvidia-smi")
    compose(directory, "up", "-d")
    wait_ready(directory, 180)


def warmup(directory: Path) -> None:
    code = (
        "import os,urllib.request; "
        "r=urllib.request.Request('http://127.0.0.1:9540/model/warmup',data=b'{}',"
        "headers={'Authorization':'Bearer '+open(os.environ['AI_SEARCH_API_TOKEN_FILE']).read().strip(),"
        "'Content-Type':'application/json'},method='POST'); "
        "print(urllib.request.urlopen(r,timeout=1800).read().decode())"
    )
    compose(directory, "exec", "-T", "ai-search", "python", "-c", code)


def command(directory: Path, action: str) -> str:
    return shlex.join(["sh", "install.sh", "--directory", str(directory), action])


def accent(text: str) -> str:
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
        return text
    return f"\033[1;36m{text}\033[0m"


def question(label: str, default: str, parse):
    hint = f" [{default}]" if default else ""
    while True:
        answer = input(accent("  > ") + label + hint + ": ").strip() or default
        try:
            return parse(answer)
        except (ValueError, OSError, RuntimeError) as error:
            print(f"    ! {error}")


def choice(label: str, options: tuple[str, ...], default: str = "") -> str:
    def parse(value):
        if value.lower() not in options:
            raise ValueError("Choose " + " / ".join(options))
        return value.lower()
    return question(label, default or options[0], parse)


def private_ipv4(value: str) -> str:
    address = ipaddress.IPv4Address(value)
    if not any(address in ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Enter this server's private LAN IPv4 address, not a public or wildcard address")
    return str(address)


def lan_hints() -> list[str]:
    # Minimal Linux installations may not include iproute2. Manual input still works.
    try:
        result = run(["ip", "-j", "-4", "addr", "show", "up", "scope", "global"],
                     capture_output=True, text=True, timeout=3)
        addresses = []
        for interface in json.loads(result.stdout):
            name = interface["ifname"]
            if name.startswith(("docker", "veth", "br-")):
                continue
            for entry in interface["addr_info"]:
                try:
                    addresses.append(f"{name}: {private_ipv4(entry['local'])}")
                except ValueError:
                    continue
        return addresses
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return []


def lan_address(value: str) -> str:
    address = private_ipv4(value)
    with socket.socket() as probe:
        probe.bind((address, 0))
    return address


def available_port(bind: str, value: str) -> int:
    if not value.isdecimal() or not 1 <= int(value) <= 65535:
        raise ValueError("Enter a port from 1 to 65535")
    with socket.socket() as probe:
        probe.bind((bind, int(value)))
    return int(value)


def wizard(directory: Path) -> int:
    def step(number, title):
        print(accent(f"\n  [{'#' * number}{'.' * (5 - number)}]  {number}/5  {title}"))
        print("  " + "-" * min(56, max(10, shutil.get_terminal_size().columns - 3)))

    print(accent("\n  DIRECT PLAY  /  AI SEARCH SERVER"))
    print("  Linux x64  |  NVIDIA  |  Guided installation")
    if (directory / "compose.json").is_file():
        print(f"\n  Already configured: {directory}\n  Settings and credentials are unchanged.")
        for action in ("status", "start", "doctor"):
            print("  " + command(directory, action))
        return 0
    step(1, "Server checks")
    manifest = Path(__file__).with_name("release.json")
    image = release_image(manifest)
    prerequisites(interactive=True)

    def destination(value):
        path = Path(value).expanduser().resolve()
        free = check_directory(path)
        print(f"  [OK] {free} GiB free on the installation disk")
        return path

    previous_archive, access, lan_ip, port, mode = "", "local", "", 9541, "start"
    while True:
        step(2, "Storage")
        directory = question("New installation folder", str(directory), destination)
        print("  Use an existing Linux folder or mounted NAS. Recordings stay read-only.")
        while True:
            archive = question("Recordings folder", previous_archive, lambda value: recordings(value, directory))
            previous_archive = str(archive)
            with os.scandir(archive) as entries:
                if next(entries, None) is not None:
                    break
            print("  ! Empty folder. Check that the recordings share is mounted.")
            if choice("Use this empty folder? (no / yes)", ("no", "yes")) == "yes":
                break
        step(3, "Connection")
        print("  Local: this server only. LAN: Direct Play on another workstation.")
        access = choice("Access (local / lan)", ("local", "lan"), access)
        bind = "127.0.0.1"
        if access == "lan":
            print("  Restrict the port to trusted clients. Use a VPN or HTTPS on untrusted networks.")
            for hint in lan_hints():
                print("    " + hint)
            lan_ip = question("Linux server LAN IPv4", lan_ip, lan_address)
            bind = lan_ip
        port = question("API and dashboard port", str(port), lambda value: available_port(bind, value))
        url = f"http://{bind}:{port}"
        step(4, "Review")
        print("  start      Download the image and start the server")
        print("  warmup     Start and also download and load the search model")
        print("  configure  Save settings only, without downloading or starting")
        mode = choice("After setup (start / warmup / configure)", ("start", "warmup", "configure"), mode)
        print(f"\n  Install     {directory}\n  Recordings  {archive}  (read-only)")
        print(f"  Access      {access.upper()}  {url}\n  Action      {mode}")
        confirm = choice("Apply settings? (no / yes / edit)", ("no", "yes", "edit"))
        if confirm == "no":
            print("  Cancelled. No Direct Play configuration written. Any approved system changes remain.")
            return 0
        if confirm == "yes":
            break
    step(5, "Installation")
    configure(directory, archive, image, bind, port)
    print(f"  [OK] Configuration saved. Start command:\n  {command(directory, 'start')}")
    if mode != "configure":
        print("  Pulling the image, testing GPU access and starting the API ...", flush=True)
        start(directory)
    print(accent("\n  Server ready" if mode != "configure" else "\n  Configured. Start the server before connecting."))
    print(f"  Direct Play   {url}/\n  Dashboard     {url}/dashboard  (user: admin)")
    print(f"  API token     {directory / 'secrets/api-token'}")
    print(f"  Password      {directory / 'secrets/dashboard-password'}")
    print(f"  Diagnostics   {command(directory, 'doctor')}")
    if mode == "warmup":
        print(f"  Loading search model. To retry: {command(directory, 'warmup')}", flush=True)
        warmup(directory)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=lambda p: Path(p).expanduser().resolve(),
                        default=Path.home() / "directplay-ai")
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("wizard", help="Guided installation (default in an interactive terminal)")
    install = commands.add_parser("setup")
    install.add_argument("--archive")
    install.add_argument("--image")
    install.add_argument("--offline-models", action="store_true", help="Only use the prepared local model cache")
    install.add_argument("--bind", default="127.0.0.1", help="Use the server LAN IPv4 for remote Direct Play")
    install.add_argument("--port", type=int, default=9541)
    commands.add_parser("start")
    commands.add_parser("status")
    commands.add_parser("logs")
    commands.add_parser("stop")
    commands.add_parser("doctor")
    commands.add_parser("warmup", help="Download/load the search model; requires internet on first use")
    update = commands.add_parser("update", help="Explicit image update; does not delete data or roll back schemas")
    source = update.add_mutually_exclusive_group()
    source.add_argument("--image", type=image_reference)
    source.add_argument("--offline", action="store_true", help="Import the Docker archive next to release.json")
    update.add_argument("--confirm-idle-and-backed-up", action="store_true", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action in (None, "wizard"):
            if not sys.stdin.isatty():
                parser.print_help()
                print("Use an interactive terminal or setup --archive PATH for automation.", file=sys.stderr)
                return 2
            return wizard(args.directory)
        if args.action == "setup":
            setup(args)
            return 0
        if args.action == "doctor":
            prerequisites()
        if not (args.directory / "compose.json").is_file():
            raise ValueError("Installation not configured; run setup first")
        if args.action == "start":
            start(args.directory)
        elif args.action in ("status", "doctor"):
            if args.action == "doctor":
                check_image(args.directory, pull=False)
            compose(args.directory, "ps", "--all")
            if args.action == "doctor":
                compose(args.directory, "run", "--rm", "--no-deps", "ai-search", "python", "-m", "app.supervisor", "--explain")
        elif args.action == "logs":
            compose(args.directory, "logs", "--tail", "100")
        elif args.action == "warmup":
            warmup(args.directory)
        elif args.action == "stop":
            compose(args.directory, "stop")
            print("Stopped. Recordings, models, index and credentials were preserved.")
        elif args.action == "update":
            path = args.directory / "compose.json"
            config = json.loads(path.read_text())
            previous = json.loads(json.dumps(config))
            service = config["services"]["ai-search"]
            if args.offline:
                service["image"] = import_image(Path(__file__).with_name("release.json"))
                service["pull_policy"] = "never"
            else:
                service["image"] = args.image or release_image(Path(__file__).with_name("release.json"))
                service.pop("pull_policy", None)
                run(["docker", "pull", "--platform", "linux/amd64", service["image"]])
            backup = args.directory / ("compose.before-update-" + str(time.time_ns()) + ".json")
            write_new(backup, json.dumps(previous, indent=2) + "\n")
            save(path, config)
            compose(args.directory, "up", "-d", "--no-build")
            wait_ready(args.directory, 180)
            print(f"Previous config saved in {backup.name}. Do not downgrade an index without checking compatibility.")
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\nInterrupted. Existing settings have not been removed.", file=sys.stderr)
        return 130
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
