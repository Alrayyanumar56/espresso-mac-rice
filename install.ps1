# Espresso Mac Rice: one-click installer.
#   irm https://raw.githubusercontent.com/Alrayyanumar56/espresso-mac-rice/main/install.ps1 | iex
# Installs Git (if missing), downloads the skill, installs Claude Code (if missing),
# then starts Claude with "apply the espresso mac rice".
$ErrorActionPreference = 'Stop'
$Repo  = 'https://github.com/Alrayyanumar56/espresso-mac-rice'
$Skill = Join-Path $HOME '.claude\skills\espresso-mac-rice'

function Say($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
function Refresh-Path { $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') + ";$HOME\.local\bin" }

Clear-Host
Say ''
Say '   ESPRESSO MAC RICE for Windows 11' 'Yellow'
Say '      by Alrayyan Umar, built with Claude Code' 'DarkGray'
Say ''

# 1. Git
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Say '[1/3] Installing Git (click Yes if Windows asks)...' 'Cyan'
  winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
  Refresh-Path
} else { Say '[1/3] Git found' 'Green' }

# 2. The skill
if (Test-Path (Join-Path $Skill '.git')) {
  Say '[2/3] Updating the Espresso skill...' 'Cyan'
  git -C $Skill pull --ff-only
} else {
  Say '[2/3] Downloading the Espresso skill...' 'Cyan'
  New-Item -ItemType Directory -Force (Split-Path $Skill) | Out-Null
  git clone $Repo $Skill
}

# 3. Claude Code (official installer, no admin needed)
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Say '[3/3] Installing Claude Code...' 'Cyan'
  Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
  Refresh-Path
} else { Say '[3/3] Claude Code found' 'Green' }

Say ''
Say 'All set. Claude will now set up your PC.' 'Yellow'
Say ' - Sign in to Claude if asked (Claude Code needs a paid Claude plan).' 'Gray'
Say ' - When Windows shows a blue "User Account Control" box, click Yes.' 'Gray'
Say '   Cannot see it? Press Alt+Tab.' 'Gray'
Say ''
Start-Sleep 2
claude "apply the espresso mac rice"
