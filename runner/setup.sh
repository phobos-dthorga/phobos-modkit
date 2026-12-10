#!/usr/bin/env bash
# The runner VM's tools (docs/self-hosted-runner-setup.md, part 5). Run as root; safe to run again.
# At the first start after the install it runs by itself and writes /var/log/dthorga-runner-setup.log.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
KIT=https://raw.githubusercontent.com/phobos-dthorga/phobos-modkit/main/runner

echo "== Ubuntu up to date, with automatic security updates"
apt-get update
apt-get -y full-upgrade
apt-get -y install unattended-upgrades curl ca-certificates git build-essential pkg-config libssl-dev unzip jq
dpkg-reconfigure -f noninteractive unattended-upgrades
git config --system core.fsmonitor false

echo "== .NET 10 SDK"
if ! apt-get -y install dotnet-sdk-10.0; then
    # Not in this Ubuntu's own archive: Microsoft's install script, for every user.
    curl -fsSL https://dot.net/v1/dotnet-install.sh -o /tmp/dotnet-install.sh
    bash /tmp/dotnet-install.sh --channel 10.0 --install-dir /usr/share/dotnet
    ln -sf /usr/share/dotnet/dotnet /usr/local/bin/dotnet
fi

echo "== The user every job runs as: runner, with no administrator rights"
id runner >/dev/null 2>&1 || useradd --create-home --shell /bin/bash runner
gpasswd -d runner sudo >/dev/null 2>&1 || true

echo "== uv and Python 3.14, Rust, DocFX (for runner)"
sudo -iu runner bash -s <<'EOS'
set -euo pipefail
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv python install 3.14 --default
curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal
dotnet tool update -g docfx || dotnet tool install -g docfx
grep -q dotnet/tools ~/.profile || echo 'export PATH="$HOME/.dotnet/tools:$HOME/.local/bin:$HOME/.cargo/bin:$PATH"' >> ~/.profile
EOS

echo "== The script that registers a runner (part 6)"
curl -fsSL "$KIT/add-runner.sh" -o /usr/local/sbin/dthorga-add-runner
chmod 755 /usr/local/sbin/dthorga-add-runner

timedatectl set-timezone Australia/Melbourne

echo "== Installed"
git --version
dotnet --version
sudo -iu runner bash -lc 'uv --version; python3.14 --version 2>/dev/null || uv run --python 3.14 python --version; rustc --version; docfx --version | head -1'
echo "== Done $(date)"
