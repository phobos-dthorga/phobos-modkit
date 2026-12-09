# Running GitHub's checks on the owner's PC: the plan

**Status: a plan, nothing set up yet** (written 10 Dec 2026, at the owner's request). It is meant for **when the repositories go
private**, which the owner is considering. Until then the repositories are public, and **no runner is set up on the owner's PC**:
see [the safety rule](#the-safety-rule).

Decided on 10 Dec 2026: a Hyper-V VM, the full mod builds, and running while the owner plays (below).

**The steps, command by command: [self-hosted-runner-setup.md](self-hosted-runner-setup.md).**

Labels: **owner's choice** is something the owner has decided; **agent choice** is a default the owner can change.

## Read this first

- **What it does:** GitHub's checks after each push (the "Checks" and "Reference site" workflows, and this kit's "Verify") run on
  the owner's PC, inside a Hyper-V virtual machine, instead of on GitHub's machines.
- **Why:** once a repository is private, GitHub's own machines bill by the minute beyond the plan's monthly allowance, and agent
  sessions push many times a day. The owner's PC costs nothing, keeps its caches between runs, and can run the mod builds GitHub's
  machines skip.
- **It does not speed up the commit gate** (`check-all.py`, `gate`): that already runs on the PC. It speeds up and pays for the
  checks *after* a push. The commit gate was sped up separately on 10 Dec 2026 (kit 1.226.0).
- **🔴 Never while a repository is public.** See [the safety rule](#the-safety-rule).
- **The owner does every step that touches GitHub's settings or a token.** Agents write the workflow changes and the scripts, and
  never see or handle a token.

## What it would gain (measured 10 Dec 2026, on GitHub's machines)

| Workflow | Now, on GitHub's machines | Why the PC is faster |
| --- | --- | --- |
| phobos-rimworld "Checks" | 5½–8 min a push | .NET and Python set up once, not every run; 32 processors, not 4 |
| phobos-rimworld "Reference site" | 2½–4 min a push | same, and DocFX installed once |
| phobos-modkit "Verify" (Linux + Windows) | about 9 min a push | Rust and .NET caches kept |

How much faster is not measured yet: it will be once the first runs are made.

## What it would cost

Prices change; these are from December 2026 reports, not GitHub's own price page ([sources](#sources)).

| Way | Public repository | Private repository |
| --- | --- | --- |
| GitHub's standard machines | free | the plan's allowance, then about **$0.006 a minute** (Linux), about $0.010 (Windows) |
| GitHub's larger machines | paid | about $0.012–0.252 a minute, Team and Enterprise plans only |
| **The owner's PC (self-hosted)** | free, **but unsafe** | **free**; a $0.002-a-minute fee was announced for 1 Mar 2026 and **postponed**, with no new date |

## The safety rule

**A self-hosted runner on a public repository lets a stranger run code on the owner's PC**: anyone can fork the repository and
open a pull request whose workflow runs on the runner. GitHub warns against it. So:

1. **Set the runner up only for private repositories.**
2. **Even then, only pushes to `main` run on it** (agent choice): pull requests stay on GitHub's machines.
3. If a repository must stay public with a runner anyway (owner's call, not recommended): Settings > Actions > General > "Require
   approval for all outside collaborators", and the runner takes no `pull_request` jobs.

## The setup

### Where it runs: a Hyper-V virtual machine, with its disk on K:

**Owner's choice (10 Dec 2026): a Hyper-V VM, "because of the security risks"**, not WSL. WSL2 is a virtual machine too, but one
built to share: it sees every Windows drive (`/mnt/c`, `/mnt/d`), can start Windows programs and shares the home network. A job that
misbehaved there would be one step from the owner's saves, keys and files. A Hyper-V VM shares nothing it is not given.

- **Ubuntu Server in Hyper-V** (Windows 11 Pro includes it), named `dthorga-runner`, **its disk on K:** (`K:\VMs\dthorga-runner`).
  The workflows are written for Ubuntu, so almost nothing in them changes.
- **Its own network** (agent choice): a virtual switch that reaches the internet, for GitHub and package downloads, but **not the
  home network**: the PC's other machines and shares are out of its reach.
- **No shared folders, no clipboard, no enhanced session.** It keeps its own copies of the repositories on its own disk.
- **Limits** (agent choice, owner to adjust): 16 virtual processors and 24 GB of memory at most, with dynamic memory so it holds
  less while idle.

### What goes inside it

Python 3.14, the .NET 10 SDK, Rust through `rustup` (each repository pins its toolchain), `uv`, DocFX (`dotnet tool`), and git with
`core.fsmonitor false`. The game's reference assemblies come from NuGet, as on GitHub's machines today.

**The full mod builds too** (owner's choice, 10 Dec 2026: "Yes!"): the PC has the game and the other mods, so the runner builds what
GitHub's machines skip (`--skip "build *"`). **The VM never sees the live install**: a script on Windows copies only the build
references (the game's and the tied mods' DLLs, as the build reads them) into a folder the VM fetches read-only, after each game or
mod update. Nothing in the VM runs another author's code: the builds read those DLLs' metadata, as every tool here does.

### One runner for each repository

The repositories belong to a personal account, not an organisation, so GitHub registers a runner **per repository**. The plan: one
runner service for each of phobos-rimworld, phobos-modkit and D'thorga Companion, all in the same VM, each labelled
`dthorga-pc`. Several runners may run at once, within the VM's limits.

### Switching between the PC and GitHub's machines

GitHub does not fall back to its own machines when a runner is off. So each workflow takes its machine from a **repository
variable** (agent choice):

```yaml
runs-on: ${{ github.event_name == 'push' && vars.CI_RUNNER || 'ubuntu-latest' }}
```

- `CI_RUNNER` = `["self-hosted", "dthorga-pc"]` sends pushes to the PC.
- Deleting the variable, or setting it to `ubuntu-latest`, sends them back to GitHub's machines: for when the PC is away or broken.
- Pull requests always use GitHub's machines.

### While the owner plays

- **The runner keeps running** (owner, 10 Dec 2026: "If it's only CPU-bound then there's plenty of resources to go around, but
  GPU is another matter"). The builds and tests use the processor only, never the graphics card, so they run beside the game.
- **The VM runs at Hyper-V's low CPU weight**, within its processor cap, so a run that starts mid-game gives way to it.
- **Nothing that uses the graphics card ever runs on it.** Should a job ever need one, it waits for the owner's go, as art
  generation does.
- **Pausing by hand stays possible** (`runner pause` / `runner resume`, and Hyper-V's own Save): jobs wait in GitHub's queue
  meanwhile, for up to 24 hours.

### Starting with Windows, and after a power cut

- **Hyper-V starts the VM with Windows** (its "automatic start action"), and the runner services start with the VM.
- **After a power cut**, a job that was running fails, and GitHub says so; re-run it from the Actions page, or push again. The runner's
  own files are checked by the kit's `power-cut` like any other (`docs/power-cut.md`).

## Who does what

| Step | Who |
| --- | --- |
| Decide whether and when each repository goes private | **owner** (agents never change visibility) |
| Create the Hyper-V VM on K:, its own network switch and its limits | owner, from steps an agent writes |
| The script that copies the build references for the VM | an agent, run by the owner after each update (or by the Companion) |
| Install the tools inside it | an agent's script, run by the owner |
| Register each runner (GitHub gives a one-off token on the repository's Settings > Actions > Runners page) | **owner** only: agents never see a token |
| Set the `CI_RUNNER` variable on each repository | **owner** |
| Change the workflows to read `CI_RUNNER`, and write the pause, resume and start-up scripts | an agent, through the usual commit and gate |
| The first runs, and judging whether it is worth keeping | the owner, with timings an agent gathers |

## Which repositories go private

**The owner decides; agents suggest** (owner, 10 Dec 2026). Agents never change a repository's visibility. The suggestion so far:

| Repository | Suggestion | Why |
| --- | --- | --- |
| phobos-rimworld | private | the code the owner may take from the public |
| D'thorga Companion | private, if the owner wants it closed too | same |
| phobos-modkit | the owner's call | MIT, no game code; public costs nothing **as long as no runner serves it** |

**Before switching**, settle: the modders' reference site (GitHub Pages for a private repository needs a paid plan, or the site
moves), and the Steam Workshop pages' links to GitHub (licence, source, issues), which would lead to "not found".

## Sources

- [Update to GitHub Actions pricing, GitHub Changelog](https://blog.github.com/changelog/2025-12-16-coming-soon-simpler-pricing-and-a-better-experience-for-github-actions/)
- [GitHub Actions pricing 2026, DEV Community](https://dev.to/sengi_runners/github-actions-pricing-changes-2026-price-per-minute-the-self-hosted-runner-fee-and-cheaper-1jo5)
- [GitHub Actions pricing in 2026: what changed, DEV Community](https://dev.to/devopswithumar/github-actions-pricing-in-2026-what-changed-and-how-to-pay-less-25i3)
- [GitHub self-hosted runners cost increase and alternatives, Northflank](https://northflank.com/blog/github-pricing-change-self-hosted-alternatives-github-actions)
- [GitHub Actions pricing in 2026: runner rates, lizard.build](https://lizard.build/blog/github-actions-pricing)
