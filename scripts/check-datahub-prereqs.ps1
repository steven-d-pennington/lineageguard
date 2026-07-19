$ErrorActionPreference = 'Stop'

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

function Test-ExpectedDockerPort {
    param(
        [int]$Port,
        [string]$ExpectedContainerPattern,
        [string[]]$DockerPortMappings
    )

    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    if ($listeners.Count -eq 0) {
        Write-Host "Port $Port is free."
        return
    }

    $portPattern = "(?<!\d)$Port->"
    $owner = $DockerPortMappings |
        Where-Object { $_ -match $portPattern -and $_ -match $ExpectedContainerPattern } |
        Select-Object -First 1
    if (-not $owner) {
        throw "Port $Port is occupied but is not published by the expected DataHub/demo container."
    }
    Write-Host "Port $Port is owned by expected Docker container: $owner"
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker CLI is not available on PATH.'
}
Invoke-Native { docker info | Out-Null } 'Docker daemon check'
Invoke-Native { docker compose version | Out-Null } 'Docker Compose availability check'

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is not available on PATH.'
}
if (-not (Get-Command uvx -ErrorAction SilentlyContinue)) {
    throw 'uvx is not available on PATH.'
}

$memoryBytes = [Int64]((Invoke-Native { docker info --format '{{.MemTotal}}' } 'Docker memory check'))
if ($memoryBytes -lt 8GB) {
    throw "Docker reports $([math]::Round($memoryBytes / 1GB, 2)) GB memory; at least 8GB is required."
}
Write-Host "Docker memory check passed: $([math]::Round($memoryBytes / 1GB, 2)) GB available."

$dockerPortMappings = @(Invoke-Native { docker ps --format '{{.Names}}|{{.Ports}}' } 'Docker published-port inspection')
Test-ExpectedDockerPort -Port 5434 -ExpectedContainerPattern '(?i)(^|[-_])postgres([-_]|$)' -DockerPortMappings $dockerPortMappings
Test-ExpectedDockerPort -Port 8080 -ExpectedContainerPattern '(?i)(datahub[-_]?gms|(^|[-_])gms([-_]|$))' -DockerPortMappings $dockerPortMappings
Test-ExpectedDockerPort -Port 9002 -ExpectedContainerPattern '(?i)(datahub[-_]?frontend|frontend-react)' -DockerPortMappings $dockerPortMappings

Write-Host 'DataHub prerequisites passed.'
