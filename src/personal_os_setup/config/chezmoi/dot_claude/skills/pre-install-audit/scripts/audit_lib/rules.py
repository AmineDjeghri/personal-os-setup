"""Static rules: (severity, id, regex, message). AVOID = almost never legitimate; REVIEW = needs a human look.

Grouped by where the code runs. Every rule runs on every scanned file: a PowerShell rule never matches
bash, and one list keeps a polyglot install script (bash calling powershell) covered.
"""

import re

POSIX = [
    ("AVOID", "pipe-to-shell", r"(curl|wget|fetch)\b[^\n|;]*\|\s*(sudo\s+)?(ba|z|da|k)?sh\b", "download piped into a shell"),
    ("AVOID", "decode-exec", r"base64\s+(-d|--decode)[^\n]*\|\s*(ba|z)?sh|eval\s*\$?\(?\s*[\"']?\$\(?[^\n]*base64", "decoded payload executed"),
    ("AVOID", "reverse-shell", r"/dev/tcp/|\bnc\b[^\n]*\s-e\s|bash\s+-i\s*>&", "reverse-shell pattern"),
    ("REVIEW", "base64", r"\bbase64\b", "base64 use"),
    ("REVIEW", "eval", r"(^|[\s;&|(])eval\s", "eval"),
    ("REVIEW", "network-call", r"\b(curl|wget|nc|ncat|socat)\s", "network call (check which phase runs it)"),
    ("REVIEW", "setuid", r"chmod\s+[^\n]*(\+s\b|[ugoa]*\+s|\b[24567][0-7]{3}\b)", "setuid/setgid bit"),
    ("REVIEW", "persistence", r"(systemctl\s+(--user\s+)?enable|/systemd/(system|user)/|crontab|/etc/cron|\.config/autostart|/etc/profile\.d|\.bashrc|\.zshrc|\.profile\b|/etc/ld\.so\.preload|LD_PRELOAD)", "persistence/autostart/shell-rc hook"),
    ("REVIEW", "sudo", r"\bsudo\b|\bpkexec\b|\bdoas\b", "privilege escalation inside install logic"),
]

MACOS = [
    ("AVOID", "gatekeeper-off", r"spctl\s+--(master|global)-disable|csrutil\s+disable", "disables Gatekeeper/SIP"),
    ("REVIEW", "quarantine-strip", r"xattr\b[^\n]*(com\.apple\.quarantine|\s-c\b|\s-cr\b|\s-rc\b)", "strips the Gatekeeper quarantine flag"),
    ("REVIEW", "mac-persistence", r"Library/Launch(Agents|Daemons)|launchctl\s+(load|bootstrap|submit)|login item", "launchd/login-item persistence"),
    ("REVIEW", "keychain", r"\bsecurity\s+(find-(generic|internet)-password|dump-keychain|export)\b", "reads the keychain"),
    ("REVIEW", "osascript-admin", r"osascript[^\n]*administrator privileges", "AppleScript admin-password prompt (fake-prompt pattern)"),
]

# PowerShell is case-insensitive: every pattern carries (?i).
WINDOWS = [
    ("AVOID", "ps-download-exec", r"(?i)(\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b|DownloadString)[^\n]*\|\s*(iex|Invoke-Expression)\b|\b(iex|Invoke-Expression)\s*[\s(]+(New-Object\s+(System\.)?Net\.WebClient|\(?\s*(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b)", "download piped into Invoke-Expression"),
    ("AVOID", "ps-encoded-command", r"(?i)\bpowershell(\.exe)?\b[^\n]*\s-(e|ec|enc|encodedcommand)\s+[A-Za-z0-9+/=]{20,}", "encoded PowerShell command"),
    ("AVOID", "defender-tamper", r"(?i)\b(Add-MpPreference\s+[^\n]*-Exclusion|Set-MpPreference\s+[^\n]*-Disable)", "excludes or disables Microsoft Defender"),
    ("REVIEW", "ps-exec", r"(?i)\b(iex|Invoke-Expression)\b", "Invoke-Expression"),
    ("REVIEW", "ps-decode", r"(?i)FromBase64String", "decodes base64 in PowerShell"),
    ("REVIEW", "execution-policy", r"(?i)(Set-ExecutionPolicy\s+|-ExecutionPolicy\s+)(Bypass|Unrestricted)", "bypasses the PowerShell execution policy"),
    ("REVIEW", "win-network", r"(?i)\b(Invoke-WebRequest|Invoke-RestMethod|iwr|irm|Start-BitsTransfer|bitsadmin)\b|DownloadFile|certutil[^\n]*-urlcache", "network call (check which phase runs it)"),
    ("REVIEW", "win-persistence", r"(?i)CurrentVersion\\+Run|schtasks(\.exe)?\s+/create|Register-ScheduledTask|New-Service\b|\bsc(\.exe)?\s+create\b|Start Menu\\+Programs\\+Startup", "Run key/scheduled task/service persistence"),
    ("REVIEW", "win-elevation", r"(?i)-Verb\s+RunAs\b", "requests elevation"),
]

LANGUAGE = [
    ("REVIEW", "lifecycle-script", r"\"(preinstall|install|postinstall|prepare)\"\s*:", "npm lifecycle script (runs on install)"),
    ("REVIEW", "python-exec", r"\b(exec|eval)\s*\(\s*(base64|zlib|codecs|requests|urllib)|__import__\(['\"](os|subprocess)['\"]\)", "dynamic code execution in Python"),
    ("REVIEW", "dynamic-eval", r"\b(instance_eval|class_eval)\b|\bnew\s+Function\s*\(|(^|[^.\w])eval\s*\(", "eval of a string"),
    ("REVIEW", "shell-out", r"\bos\.system\s*\(|\bsubprocess\.(run|call|Popen|check_output|check_call)\b|child_process", "runs commands (check what and when)"),
]

COMMON = [
    ("AVOID", "raw-ip-url", r"https?://\d{1,3}(\.\d{1,3}){3}", "URL points at a raw IP"),
    ("REVIEW", "url-shortener", r"https?://(bit\.ly|tinyurl\.com|t\.co|goo\.gl|is\.gd|cutt\.ly|rb\.gy)/", "URL shortener"),
    ("REVIEW", "paste-host", r"https?://(pastebin\.com|paste\.ee|hastebin\.com|transfer\.sh|ix\.io|0x0\.st|termbin\.com)/", "paste/file-drop host"),
    ("REVIEW", "sensitive-paths", r"(\.ssh/|id_rsa|id_ed25519|\.gnupg|\.aws/credentials|\.config/(google-chrome|chromium|BraveSoftware)|\.mozilla/|Login Data|cookies\.sqlite|wallet\.dat|\.kube/config|\.npmrc|\.pypirc|\.netrc|\.git-credentials|AppData\\+(Local|Roaming)\\+(Google|Microsoft\\+Edge|Mozilla|BraveSoftware))", "touches credentials/browser/wallet paths"),
    ("REVIEW", "obfuscation", r"(\\x[0-9a-fA-F]{2}){8,}|[A-Za-z0-9+/]{200,}={0,2}", "long encoded/obfuscated blob"),
]

RULES = POSIX + MACOS + WINDOWS + LANGUAGE + COMMON
COMPILED = [(s, i, re.compile(p, re.M), m) for s, i, p, m in RULES]

# Rules that still fire on a commented-out line (a commented `curl | sh` is still an instruction to the reader).
FIRE_IN_COMMENTS = {"pipe-to-shell", "ps-download-exec"}
