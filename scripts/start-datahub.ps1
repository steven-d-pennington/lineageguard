$ErrorActionPreference = 'Stop'
$repositoryRoot = Split-Path -Parent $PSScriptRoot

function Invoke-Native {
    param(
        [scriptblock]$Command,
        [string]$Description
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with native exit code $LASTEXITCODE."
    }
}

function Test-HttpOk {
    param([string]$Uri)

    try {
        $response = Invoke-WebRequest -Uri $Uri -UseBasicParsing -TimeoutSec 5
        return $response.StatusCode -ge 200 -and $response.StatusCode -lt 400
    }
    catch {
        return $false
    }
}

& (Join-Path $PSScriptRoot 'check-datahub-prereqs.ps1')

$containers = @(Invoke-Native { docker ps --format '{{.Image}}|{{.Names}}|{{.Status}}' } 'DataHub container inspection')
$gmsIsExpected = $containers | Where-Object { $_ -match '(?i)datahub-gms:v1\.6\.0' -and $_ -match '(?i)healthy' }
$frontendIsExpected = $containers | Where-Object { $_ -match '(?i)datahub-frontend.*:v1\.6\.0' }
if ($gmsIsExpected -and $frontendIsExpected -and (Test-HttpOk 'http://localhost:8080/health') -and (Test-HttpOk 'http://localhost:9002')) {
    Write-Host 'DataHub Core 1.6.0 is already healthy; leaving it running.'
    Write-Host 'DataHub UI: http://localhost:9002'
    exit 0
}

Push-Location $repositoryRoot
try {
    Invoke-Native { uvx --from "acryl-datahub==1.6.0" datahub docker quickstart --version v1.6.0 } 'DataHub Core 1.6.0 quickstart'
}
finally {
    Pop-Location
}

$deadline = (Get-Date).AddMinutes(5)
while ((Get-Date) -lt $deadline) {
    if ((Test-HttpOk 'http://localhost:8080/health') -and (Test-HttpOk 'http://localhost:9002')) {
        Write-Host 'DataHub Core is healthy.'
        Write-Host 'DataHub UI: http://localhost:9002'
        exit 0
    }
    Start-Sleep -Seconds 5
}

throw 'DataHub Core did not become healthy within five minutes.'
