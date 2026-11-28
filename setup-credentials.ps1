$ErrorActionPreference = 'Stop'
$configFile = Join-Path $env:LOCALAPPDATA 'NicolosiPodcast\local.json'
$config = Get-Content -LiteralPath $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
$credentialFile = $config.credentials
$secretDirectory = Split-Path -Parent $credentialFile
New-Item -ItemType Directory -Path $secretDirectory -Force | Out-Null
if (Test-Path -LiteralPath $credentialFile) { throw 'Credentials already exist. Inspect before replacing.' }
$accessId = Read-Host 'S3 access key ID'
$secret = Read-Host 'S3 secret access key (hidden)' -AsSecureString
if ([string]::IsNullOrWhiteSpace($accessId) -or $secret.Length -eq 0) { throw 'Both values are required' }
$credential = [System.Management.Automation.PSCredential]::new($accessId.Trim(), $secret)
$credential | Export-Clixml -LiteralPath $credentialFile
# Windows DPAPI binds the encrypted secret to this Windows user and computer.
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls.exe $credentialFile /inheritance:r /grant:r "${identity}:(F)" | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not restrict credential file permissions' }
Write-Host 'S3 credentials saved locally with Windows encryption. No secrets were printed.'
