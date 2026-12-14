# Makes the runner VM (docs/self-hosted-runner-setup.md, parts 2 to 4) and starts Ubuntu's unattended install.
# Run in PowerShell opened as administrator:
#   powershell -ExecutionPolicy Bypass -File "<this folder>\create-vm.ps1"
# Safe to run again: what already exists is kept, and it stops if the VM itself already exists.
param(
    [string]$Iso = "K:\VMs\iso\ubuntu-26.04.1-live-server-amd64.iso",
    [string]$Root = "K:\VMs",
    [string]$Name = "dthorga-runner",
    [string]$Net = "192.168.250",
    [UInt64]$DiskBytes = 100GB
)
$ErrorActionPreference = "Stop"
$switch = "$Name-net"
$nat = "$Name-nat"
$folder = Join-Path $Root $Name

function Say($text) { Write-Host "== $text" -ForegroundColor Cyan }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Open PowerShell as administrator (Start, type powershell, Ctrl+Shift+Enter) and run this again." }
if (-not (Test-Path $Iso)) { throw "No Ubuntu installer at $Iso." }
if (Get-VM -Name $Name -ErrorAction SilentlyContinue) { throw "A VM named $Name already exists: nothing changed." }
$clash = Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -like "$Net.*" -and $_.InterfaceAlias -ne "vEthernet ($switch)" }
if ($clash) { throw "This PC already uses $Net.x ($($clash.InterfaceAlias)): run again with -Net 192.168.251" }

Say "Its own network, $Net.0/24, reaching the internet through this PC"
if (-not (Get-VMSwitch -Name $switch -ErrorAction SilentlyContinue)) { New-VMSwitch -Name $switch -SwitchType Internal | Out-Null }
if (-not (Get-NetIPAddress -IPAddress "$Net.1" -ErrorAction SilentlyContinue)) {
    New-NetIPAddress -IPAddress "$Net.1" -PrefixLength 24 -InterfaceAlias "vEthernet ($switch)" | Out-Null
}
if (-not (Get-NetNat -Name $nat -ErrorAction SilentlyContinue)) {
    New-NetNat -Name $nat -InternalIPInterfaceAddressPrefix "$Net.0/24" | Out-Null
}

Say "The answers for Ubuntu's installer, on a small disk labelled CIDATA"
New-Item -ItemType Directory -Force $folder | Out-Null
$seed = Join-Path $folder "seed.vhdx"
if (Test-Path $seed) { Remove-Item $seed }
New-VHD -Path $seed -SizeBytes 128MB -Dynamic | Out-Null
$disk = Mount-VHD -Path $seed -Passthru | Get-Disk
try {
    Initialize-Disk -Number $disk.Number -PartitionStyle MBR
    $part = New-Partition -DiskNumber $disk.Number -UseMaximumSize -AssignDriveLetter
    Format-Volume -Partition $part -FileSystem FAT32 -NewFileSystemLabel CIDATA -Confirm:$false | Out-Null
    $drive = "$($part.DriveLetter):\"
    $userData = (Get-Content -Raw (Join-Path $PSScriptRoot "user-data")) -replace "192\.168\.250", $Net
    [IO.File]::WriteAllText((Join-Path $drive "user-data"), $userData.Replace("`r`n", "`n"))
    [IO.File]::WriteAllText((Join-Path $drive "meta-data"), "instance-id: $Name`n")
} finally {
    Dismount-VHD -Path $seed
}

Say "The VM: disk up to $($DiskBytes / 1GB) GB, 16 processors at half share, 8 GB of memory for the install"
New-VM -Name $Name -Generation 2 -Path $Root -MemoryStartupBytes 4GB `
       -NewVHDPath (Join-Path $folder "disk.vhdx") -NewVHDSizeBytes $DiskBytes -SwitchName $switch | Out-Null
Set-VMProcessor -VMName $Name -Count 16 -RelativeWeight 50
# A fixed 8 GB for the install: on 2 GB of dynamic memory the installer had kernel panics (owner, 14 Dec 2026).
# The guide's part 2 turns dynamic memory (4 to 24 GB) on once the tools are in.
Set-VMMemory -VMName $Name -DynamicMemoryEnabled $false -StartupBytes 8GB
Set-VMFirmware -VMName $Name -SecureBootTemplate MicrosoftUEFICertificateAuthority
Add-VMHardDiskDrive -VMName $Name -Path $seed
Add-VMDvdDrive -VMName $Name -Path $Iso
# The disk first, then the installer: the empty disk falls through to the installer once, and after
# the install the VM starts from its disk, so the DVD never needs taking out by hand.
$os = Get-VMHardDiskDrive -VMName $Name | Where-Object { $_.Path -like "*disk.vhdx" }
Set-VMFirmware -VMName $Name -BootOrder $os, (Get-VMDvdDrive -VMName $Name)
Set-VM -Name $Name -AutomaticStartAction Start -AutomaticStopAction ShutDown -AutomaticCheckpointsEnabled $false
Disable-VMIntegrationService -VMName $Name -Name "Guest Service Interface"

Say "Keeping it out of the home network: Hyper-V refuses its packets to any private address"
foreach ($range in "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16") {
    Add-VMNetworkAdapterAcl -VMName $Name -RemoteIPAddress $range -Direction Both -Action Deny
}
# Except its gateway, through which every packet to the internet goes (the narrower rule wins).
# Without it the installer waits for the internet for ever (owner's first run, 10 Dec 2026).
Add-VMNetworkAdapterAcl -VMName $Name -RemoteIPAddress "$Net.1/32" -Direction Both -Action Allow

Say "Starting it; its window opens"
Start-VM -Name $Name
Start-Process vmconnect.exe -ArgumentList "localhost", $Name
Write-Host ""
Write-Host "In the VM's window, Ubuntu asks once: 'Continue with autoinstall? (yes|no)'. Type yes and press Enter." -ForegroundColor Yellow
Write-Host "The rest runs by itself (about 20 to 40 minutes, then the tools). At the login prompt: user owner," -ForegroundColor Yellow
Write-Host "no password; it then asks you to choose one." -ForegroundColor Yellow
