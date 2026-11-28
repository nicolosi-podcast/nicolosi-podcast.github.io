param(
    [Parameter(Mandatory=$true)][string]$Audio,
    [Parameter(Mandatory=$true)][string]$Draft,
    [switch]$Publish
)
$ErrorActionPreference = 'Stop'
$localConfig = Join-Path $env:LOCALAPPDATA 'NicolosiPodcast\local.json'
if (!(Test-Path -LiteralPath $localConfig)) { throw 'Local tools not configured' }
$config = Get-Content -LiteralPath $localConfig -Raw -Encoding UTF8 | ConvertFrom-Json
$audioPath = (Resolve-Path -LiteralPath $Audio).Path
$draftPath = (Resolve-Path -LiteralPath $Draft).Path
$savedProbe = $env:FFPROBE
$savedAccess = $env:AWS_ACCESS_KEY_ID
$savedSecret = $env:AWS_SECRET_ACCESS_KEY
$savedToken = $env:AWS_SESSION_TOKEN
try {
    $env:FFPROBE = $config.ffprobe
    if ($Publish) {
        $credentialFile = $config.credentials
        if (!(Test-Path -LiteralPath $credentialFile)) { throw 'Run setup-credentials.ps1 first' }
        $credential = Import-Clixml -LiteralPath $credentialFile
        $env:AWS_ACCESS_KEY_ID = $credential.UserName
        $env:AWS_SECRET_ACCESS_KEY = $credential.GetNetworkCredential().Password
        $env:AWS_SESSION_TOKEN = $null
    }
    Push-Location $PSScriptRoot
    try {
        $publishArguments = @('publish.py', $audioPath, '--draft', $draftPath)
        if ($Publish) { $publishArguments += '--publish' }
        & $config.python @publishArguments
        if ($LASTEXITCODE -ne 0) { throw "publish.py failed with exit code $LASTEXITCODE" }
    } finally { Pop-Location }
} finally {
    $env:FFPROBE = $savedProbe
    $env:AWS_ACCESS_KEY_ID = $savedAccess
    $env:AWS_SECRET_ACCESS_KEY = $savedSecret
    $env:AWS_SESSION_TOKEN = $savedToken
}
