# Personal OS Setup

![Windows 11](https://img.shields.io/badge/Windows%2011-%230079d5.svg?style=for-the-badge&logo=Windows%2011&logoColor=white)
![macOS](https://img.shields.io/badge/mac%20os-000000?style=for-the-badge&logo=macos&logoColor=F0F0F0)
[![Linux](https://img.shields.io/badge/-Linux-grey?style=for-the-badge&logo=linux)](https://www.kernel.org/)
![Ubuntu](https://img.shields.io/badge/Ubuntu-E95420?style=for-the-badge&logo=ubuntu&logoColor=white)
![Arch](https://img.shields.io/badge/Arch%20Linux-1793D1?logo=arch-linux&logoColor=fff&style=for-the-badge)

[![CI](https://github.com/AmineDjeghri/personal-os-setup/actions/workflows/ci.yml/badge.svg)](https://github.com/AmineDjeghri/personal-os-setup/actions/workflows/ci.yml)
[![python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2FAmineDjeghri%2Fpersonal-os-setup%2Fmain%2Fpyproject.toml&logo=python)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/github/license/AmineDjeghri/personal-os-setup)](LICENSE)
[![Docs](https://img.shields.io/badge/docs-website-blue)](http://personal-os-setup.aminedjeghri.com/)
[![Stars](https://img.shields.io/github/stars/AmineDjeghri/personal-os-setup?style=social)](https://github.com/AmineDjeghri/personal-os-setup)

![Logo](docs/images/logo.png)

| App Showcase                                            |
|---------------------------------------------------------|
| ![Desktop with terminals](docs/images/app_showcase.gif) |

A terminal app for installing packages and configuring Windows, Linux, macOS and WSL2,
with guides for desktops, home servers and Android TV.

## Get started

### Linux and WSL2 and macOS

```bash
sh -c "$(wget https://raw.githubusercontent.com/AmineDjeghri/personal-os-setup/main/install_unix.sh -O -)"
```

### Windows 11

Run PowerShell as administrator:

```powershell
$u='https://raw.githubusercontent.com/AmineDjeghri/personal-os-setup/main/install_windows.ps1'; $p="$env:TEMP\install_windows.ps1"; iwr $u -UseBasicParsing -OutFile $p; powershell -ExecutionPolicy Bypass -File $p
```

Then launch the app from any terminal:

```bash
personal-os-setup
```

Installation uses `~/.personal-os-setup` on Unix or `%USERPROFILE%\.personal-os-setup` on Windows.
Running the installer inside an existing clone updates that checkout instead.

The installers install uv with its official installer when missing, then just with
`uv tool install rust-just==1.59.0`, and run `just install-prod` and `just run`. If installing just fails, they
stop and point to the [manual install options](https://just.systems/man/en/packages.html).

For a checkout installed in a virtual environment, the launcher pulls updates, synchronizes runtime
dependencies and restarts after a code update. A failed dependency sync stops startup; rerun the installer.
System changes require confirmation in the TUI.

## Develop

With [just](https://just.systems), Bash, Git and uv available (the installers above set up uv and just
for you; to install just yourself: `uv tool install rust-just`, `brew install just` or
`winget install --id Casey.Just --exact`):

```bash
git clone https://github.com/AmineDjeghri/personal-os-setup.git
cd personal-os-setup
just install-dev
just check
just run
```

`just check` runs static/docs checks, safe tests and isolated package installation.
CI also runs OS integration on disposable hosts. To link the launcher to your clone,
run `./install_unix.sh` or `./install_windows.ps1` from that clone.

| Task                         | Guide                                                                              |
|------------------------------|------------------------------------------------------------------------------------|
| Set up your editor and tools | [Setup](docs/developer/1.setup.md)                                                 |
| Find the relevant code       | [Project structure](docs/developer/2.project-structure.md)                         |
| Prepare a contribution       | [Contributing](CONTRIBUTING.md) and [conventions](docs/developer/3.conventions.md) |
| Run tests                    | [Testing](docs/developer/4.testing.md)                                             |
| Publish a release            | [Release](docs/developer/5.release.md)                                             |
| Try system changes in a VM   | [VM lab](docs/vm/README.md)                                                        |

Run `just help` for all recipes. Agent instructions are in `AGENTS.md`; project skills are in
`.claude/skills/`.

Each `just` invocation exports values from the optional `.env` in the repository root,. Exported shell or CI values take precedence. File edits apply to the
next invocation; restart long-running commands to refresh exported values.
See [Setup](docs/developer/1.setup.md#repository-environment).

## Platform guides

[Documentation site](http://personal-os-setup.aminedjeghri.com/) ·
[Linux](docs/linux/README.md) · [CachyOS](docs/linux/CachyOS.md) ·
[macOS](docs/macos_darwin/README.md) · [Windows and WSL](docs/windows_workflow/README.md) ·
[Android TV](docs/android-tv/readme.md).

[![Star History Chart](https://star-history.dera.page/svg?repos=AmineDjeghri/personal-os-setup)](https://star-history.dera.page/#AmineDjeghri/personal-os-setup)
