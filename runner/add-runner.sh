#!/usr/bin/env bash
# Registers a GitHub Actions runner for one private repository (docs/self-hosted-runner-setup.md, part 6).
# Usage, as the owner:  sudo dthorga-add-runner phobos-rimworld
# The token is typed by the owner, is never shown or stored, and is used once.
set -euo pipefail
repo="${1:?Name the repository, for example: sudo dthorga-add-runner phobos-rimworld}"
owner_org=phobos-dthorga
[ "$(id -u)" = 0 ] || { echo "Run it with sudo."; exit 1; }

dir="/home/runner/actions/$repo"
[ -e "$dir/.runner" ] && { echo "$repo already has a runner, in $dir."; exit 1; }

echo "Finding GitHub's newest runner..."
release=$(curl -fsSL https://api.github.com/repos/actions/runner/releases/latest)
version=$(jq -r .tag_name <<<"$release" | sed 's/^v//')
sha=$(jq -r .body <<<"$release" | sed -n 's/.*<!-- BEGIN SHA linux-x64 -->\([0-9a-f]\{64\}\)<!-- END SHA linux-x64 -->.*/\1/p')
[ -n "$sha" ] || { echo "GitHub's release notes gave no checksum: stopping."; exit 1; }
file="actions-runner-linux-x64-$version.tar.gz"

sudo -u runner mkdir -p "$dir"
cd "$dir"
sudo -u runner curl -fsSLo "$file" "https://github.com/actions/runner/releases/download/v$version/$file"
echo "$sha  $file" | sha256sum -c
sudo -u runner tar xzf "$file"
rm "$file"
./bin/installdependencies.sh >/dev/null

read -rsp "Paste the token from GitHub's page (it is not shown): " token; echo
sudo -u runner ./config.sh --unattended --url "https://github.com/$owner_org/$repo" --token "$token" \
    --name "dthorga-pc-$repo" --labels dthorga-pc --work _work --replace
unset token

./svc.sh install runner
./svc.sh start
echo "Runner dthorga-pc-$repo is registered and running (runner $version)."
