set shell := ["bash", "-cu"]
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
set dotenv-load
set dotenv-path := ".env"

# Colors (just built-in constants; they work on every shell, including PowerShell)
NC := NORMAL

# uv installs to ~/.local/bin; keep it reachable even when the shell profile does not list it.
export PATH := if os_family() == "windows" { env('PATH') } else { env('PATH') + ":" + home_directory() + "/.local/bin" }

# Recipes live in justfiles/<group>.just, one file per [group]
import 'justfiles/help.just'
import 'justfiles/setup.just'
import 'justfiles/quality.just'
import 'justfiles/run.just'
import 'justfiles/test.just'
import 'justfiles/clean.just'
import 'justfiles/ci.just'
import 'justfiles/build.just'
import 'justfiles/docs.just'
import 'justfiles/release.just'
import 'justfiles/vm.just'
import 'justfiles/skills.just'
