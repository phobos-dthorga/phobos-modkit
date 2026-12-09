# Setting up the runner VM: step by step

The steps for [the runner plan](self-hosted-runner.md): a Hyper-V virtual machine on K: that runs GitHub's checks for the
D'thorga repositories. Written 10 Dec 2026, at the owner's request. **Nothing here is done yet**, and parts 1 to 5 can be done before
any repository goes private: **the runner is registered (part 6) only for a private repository.**

## Read this first

- **🔴 Part 6 only for a private repository.** A runner on a public one lets a stranger's pull request run code on this PC.
- **The owner runs every step.** Agents never see the runner tokens of part 6.
- **Steps on Windows** are pasted into **PowerShell opened as administrator** (Start, type `powershell`, Ctrl+Shift+Enter).
- **Steps inside the VM** are typed into its console window, which has no clipboard: they are kept to a few short lines. The
  longer work is done by scripts the VM fetches from this kit's public repository (**those scripts are still to be written**: an
  agent writes them next; until then part 5 lists what they will do).
- **A restart** is needed once, in part 1.
- **What it takes from the PC:** up to 16 of the 32 processors and up to 24 GB of memory, only while it is busy; about 200 GB on K:
  at most, grown as used.

## 1. Turn on Hyper-V (Windows, once)

```powershell
Enable-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V -All
```

Restart when it asks. WSL keeps working afterwards; VirtualBox and VMware run alongside Hyper-V in their current versions.

## 2. Its folders and its own network (Windows)

```powershell
New-Item -ItemType Directory -Force K:\VMs\dthorga-runner, K:\VMs\iso
New-VMSwitch -Name dthorga-runner-net -SwitchType Internal
New-NetIPAddress -IPAddress 192.168.250.1 -PrefixLength 24 -InterfaceAlias "vEthernet (dthorga-runner-net)"
New-NetNat -Name dthorga-runner-nat -InternalIPInterfaceAddressPrefix 192.168.250.0/24
```

The VM gets a network of its own, `192.168.250.0/24`, that reaches the internet through the PC. **Check first** that the home
network is not already `192.168.250.x` (`ipconfig` shows it); if it is, choose another, such as `192.168.251`, here and below.

## 3. Make the VM (Windows)

**Get Ubuntu Server** (the newest LTS, `ubuntu-<version>-live-server-amd64.iso`) from [ubuntu.com/download/server](https://ubuntu.com/download/server)
into `K:\VMs\iso`, and check its SHA-256 against the `SHA256SUMS` file beside it on the download page:

```powershell
Get-FileHash K:\VMs\iso\ubuntu-*-live-server-amd64.iso
```

Then make the VM (change the ISO's name to the one downloaded):

```powershell
$iso = "K:\VMs\iso\ubuntu-26.04-live-server-amd64.iso"
New-VM -Name dthorga-runner -Generation 2 -Path K:\VMs -MemoryStartupBytes 4GB `
       -NewVHDPath K:\VMs\dthorga-runner\disk.vhdx -NewVHDSizeBytes 200GB -SwitchName dthorga-runner-net
Set-VMProcessor -VMName dthorga-runner -Count 16 -RelativeWeight 50
Set-VMMemory -VMName dthorga-runner -DynamicMemoryEnabled $true -MinimumBytes 2GB -StartupBytes 4GB -MaximumBytes 24GB
Set-VMFirmware -VMName dthorga-runner -SecureBootTemplate MicrosoftUEFICertificateAuthority
Add-VMDvdDrive -VMName dthorga-runner -Path $iso
Set-VMFirmware -VMName dthorga-runner -FirstBootDevice (Get-VMDvdDrive -VMName dthorga-runner)
Set-VM -Name dthorga-runner -AutomaticStartAction Start -AutomaticStopAction ShutDown -AutomaticCheckpointsEnabled $false
Disable-VMIntegrationService -VMName dthorga-runner -Name "Guest Service Interface"
```

What each line does, in order: a VM whose disk grows as used, up to 200 GB, on its own network; 16 processors at **half the usual
share**, so the PC's own programs (RimWorld) come first; memory from 2 GB up to 24 GB, as it needs; Secure Boot set for Linux; the
installer as its DVD; it starts and stops with Windows, with no automatic snapshots; and **no file copying between it and
Windows**.

**Keep the VM out of the home network** (agent choice): Hyper-V itself refuses its packets to any private address, so even a VM
whose own settings were changed cannot reach this PC's shares, the router's pages or other machines at home.

```powershell
foreach ($range in "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16") {
    Add-VMNetworkAdapterAcl -VMName dthorga-runner -RemoteIPAddress $range -Direction Both -Action Deny
}
```

The internet is still reached: its packets go to public addresses.

## 4. Install Ubuntu (in the VM's window)

```powershell
vmconnect localhost dthorga-runner
Start-VM dthorga-runner
```

In the installer, which works by keyboard (Tab, arrows, Enter):

| Screen | Choose |
| --- | --- |
| Network | edit the connection: **Manual**: subnet `192.168.250.0/24`, address `192.168.250.10`, gateway `192.168.250.1`, name servers `1.1.1.1,9.9.9.9` |
| Storage | use the entire disk (the defaults) |
| Profile | your name; server name `dthorga-runner`; user `owner` and a password of your own, kept somewhere safe |
| SSH | **do not** install OpenSSH: nothing outside reaches the VM, and the console is enough |
| Featured snaps | none |

When it finishes, choose "Reboot now", then take the DVD out:

```powershell
Remove-VMDvdDrive -VMName dthorga-runner -ControllerNumber 0 -ControllerLocation 1
```

(Should that name a drive that isn't there, `Get-VMDvdDrive -VMName dthorga-runner` shows its numbers.)

## 5. Its tools (in the VM's window)

**One short line** fetches the setup script from this kit's public repository and shows it before anything runs:

```bash
curl -fsSLo setup.sh https://raw.githubusercontent.com/phobos-dthorga/phobos-modkit/main/runner/setup.sh && less setup.sh
sudo bash setup.sh
```

**To be written next by an agent.** The script will:

- bring Ubuntu up to date, and turn on its automatic security updates;
- install git (with `core.fsmonitor false`), the .NET 10 SDK, `uv` (and through it Python 3.14), Rust through `rustup` and
  DocFX;
- make a user `runner` **with no administrator rights**, which every job runs as;
- set the clock to Australia/Melbourne and say what it installed, with versions.

Then, on Windows, keep a clean copy to go back to:

```powershell
Checkpoint-VM -Name dthorga-runner -SnapshotName "clean, tools installed"
```

## 6. Register a runner for a repository (only once it is private)

On GitHub: the repository's **Settings > Actions > Runners > New self-hosted runner**, Linux, x64. GitHub shows a one-off
token in its `./config.sh` line. In the VM's window:

```bash
sudo -u runner bash add-runner.sh phobos-rimworld
```

**To be written next too.** The script will download GitHub's runner, check it against the checksum GitHub gives, ask for the
token (typed by the owner, never stored), register it as `dthorga-pc-<repository>` with the label `dthorga-pc`, and install it as a
service that starts with the VM. Repeat for each private repository.

Then, on GitHub, the repository's **Settings > Secrets and variables > Actions > Variables**: add `CI_RUNNER` =
`["self-hosted", "dthorga-pc"]`. The workflows that read it are an agent's change, through the usual commit and gate.

## 7. The build references for full mod builds (later)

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
- **The commands are written from Microsoft's and Ubuntu's documentation, not yet run on this PC.** A step that fails is fixed
  here, for the next reader.
