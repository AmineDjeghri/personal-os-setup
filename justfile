set shell := ["bash", "-cu"]
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
set dotenv-load

# Keep task diagnostics colorful in terminals, with explicit CI and plain-text overrides.
task_terminal := if os_family() == "windows" { `if ([Console]::IsErrorRedirected) { 'no' } else { 'yes' }` } else { `if [ -t 2 ]; then printf yes; else printf no; fi` }
task_color := if env('NO_COLOR', '') != '' { 'no' } else if env('FORCE_COLOR', '') != '' { if env('FORCE_COLOR') == '0' { 'no' } else { 'yes' } } else if env('TERM', '') == 'dumb' { 'no' } else { task_terminal }
CYAN := if task_color == "yes" { "\u{1b}[36m" } else { "" }
GREEN := if task_color == "yes" { "\u{1b}[32m" } else { "" }
YELLOW := if task_color == "yes" { "\u{1b}[33m" } else { "" }
RED := if task_color == "yes" { "\u{1b}[31m" } else { "" }
NORMAL := if task_color == "yes" { "\u{1b}[0m" } else { "" }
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
