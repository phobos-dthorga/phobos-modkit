# Setting up the runner VM: step by step

The steps for [the runner plan](self-hosted-runner.md): a Hyper-V virtual machine on K: that runs GitHub's checks for the
D'thorga repositories. Written 10 Dec 2026, at the owner's request. Parts 1 and 2 can be done before any repository goes private: **a runner is registered (part 3) only for a private
repository.**

## Read this first

- **🔴 Part 3 only for a private repository.** A runner on a public one lets a stranger's pull request run code on this PC.
- **The owner runs every step; an agent wrote the scripts.** Agents never see the VM's password or the runner tokens.
- **Done already:** Hyper-V is on, and Ubuntu Server 26.04.1 LTS is downloaded to `K:\VMs\iso`, its SHA-256 checked against
  Ubuntu's `SHA256SUMS` (10 Dec 2026).
- **What it takes from the PC:** up to 16 of the 32 processors and up to 24 GB of memory, only while it is busy; up to 100 GB on K:
  (owner's choice, 10 Dec 2026: K: had 78 GB free), grown as used.

## 1. Make the VM (Windows: one line, as administrator)

Open **PowerShell as administrator** (Start, type `powershell`, Ctrl+Shift+Enter) and paste:

```powershell
powershell -ExecutionPolicy Bypass -File "<the phobos-modkit folder>\runner\create-vm.ps1"
```

[`runner/create-vm.ps1`](../runner/create-vm.ps1) does, and says as it goes:

- **its own network**, `192.168.250.0/24`, reaching the internet through the PC (it stops if the PC already uses `192.168.250.x`;
  then add `-Net 192.168.251`);
- **the installer's answers** ([`runner/user-data`](../runner/user-data)) on a small disk labelled `CIDATA`;
- **the VM**: a disk up to 100 GB; 16 processors at **half the usual share**, so the PC's own programs (RimWorld) come first;
  a fixed 8 GB of memory for the install (on 2 GB of dynamic memory the installer had kernel panics: owner, 14 Dec 2026); Secure Boot set for Linux; starting from its disk first, so the installer runs only once;
  starts and stops with Windows, with no automatic snapshots; **no file copying between it and Windows**;
- **kept out of the home network** (agent choice): Hyper-V itself refuses its packets to any private address, so even a VM whose
  own settings were changed cannot reach this PC's shares, the router's pages or other machines at home. Its one exception is
  its gateway, `192.168.250.1`, through which it reaches the internet (without it the installer waits for ever: found on the
  owner's first run, 10 Dec 2026);
- starts it, and opens its window.

## 2. The install (in the VM's window)

1. Ubuntu asks once: **"Continue with autoinstall? (yes|no)"**. **Type `yes`, then Enter.**
2. The rest runs by itself: Ubuntu installs (address `192.168.250.10`, server name `dthorga-runner`, user `owner`, no SSH),
   restarts, and then fetches and runs [`runner/setup.sh`](../runner/setup.sh) from this kit's public repository. That script
   brings Ubuntu up to date with automatic security updates; installs git (with `core.fsmonitor false`), the .NET 10 SDK, `uv`
   with Python 3.14, Rust and DocFX; makes the user `runner` **with no administrator rights**, which every job runs as; and
   installs the script for part 3.
3. **Log in** as `owner`, **with no password**: it asks you to choose one at once. **Keep it somewhere safe.** (The account
   starts with none because nothing outside reaches the VM: its window opens only for an administrator of this PC.)
4. See that the tools finished: `tail /var/log/dthorga-runner-setup.log` ends in `== Done` and their versions. If it stopped
   partway, `sudo bash /root/setup.sh` runs it again.

Then, on Windows, let its memory grow and shrink as it needs, from 4 to 24 GB, and keep a clean copy to go back to:

```powershell
Stop-VM dthorga-runner
Set-VMMemory -VMName dthorga-runner -DynamicMemoryEnabled $true -MinimumBytes 4GB -StartupBytes 8GB -MaximumBytes 24GB
Start-VM dthorga-runner
Checkpoint-VM -Name dthorga-runner -SnapshotName "clean, tools installed"
```

## 3. Register a runner for a repository (only once it is private)

On GitHub: the repository's **Settings > Actions > Runners > New self-hosted runner**, Linux, x64. GitHub shows a one-off
token in its `./config.sh` line. In the VM's window:

```bash
sudo dthorga-add-runner phobos-rimworld
```

[`runner/add-runner.sh`](../runner/add-runner.sh) downloads GitHub's newest runner, checks it against the checksum in GitHub's
release notes, **asks for the token** (pasted by the owner, not shown, never stored), registers it as `dthorga-pc-<repository>`
with the label `dthorga-pc`, running as `runner`, and installs it as a service that starts with the VM. Repeat for each
private repository.

Then, on GitHub, the repository's **Settings > Secrets and variables > Actions > Variables**: add `CI_RUNNER` =
`["self-hosted", "dthorga-pc"]`. The workflows that read it are an agent's change, through the usual commit and gate.

## 4. The build references for full mod builds (later)

The full mod builds need the game's and the tied mods' DLLs. **The VM never sees the live install**: a script on Windows copies only
those DLLs into an ISO image, `K:\VMs\dthorga-runner\refs.iso`, attached as the VM's DVD, so the VM can read them and cannot change
them. It is run again after a game or mod update (by hand, or by D'thorga Companion). **To be written**; making an ISO from Python
needs `pycdlib` (LGPL), which the owner would be asked to install first.

## Every day

| To | Do |
| --- | --- |
| See whether it is running | `Get-VM dthorga-runner` (Windows) |
| Pause it, keeping everything | `Save-VM dthorga-runner`; `Start-VM dthorga-runner` to carry on |
| Send the checks back to GitHub's machines | delete the repository's `CI_RUNNER` variable on GitHub |
| Go back to the clean copy | `Restore-VMCheckpoint -VMName dthorga-runner -Name "clean, tools installed"` (then register the runners again) |
| Remove it all | `Remove-VM dthorga-runner`, then delete `K:\VMs\dthorga-runner`; `Remove-NetNat dthorga-runner-nat`; `Remove-VMSwitch dthorga-runner-net` |

## Limits

- **Hyper-V's address rules cover IPv4.** The VM's own network has no IPv6, so nothing is reached that way, unless the PC's own
  network sharing is changed.
- **A job may still reach the internet**, as GitHub's machines can: that is how it fetches packages and talks to GitHub. Only
  pushes to `main` of the owner's own private repositories run on it.
- **The scripts are written from Microsoft's, Ubuntu's and GitHub's documentation; their first run on this PC is the owner's.** A step that fails is fixed
  here, for the next reader.
