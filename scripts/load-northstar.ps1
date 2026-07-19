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

Push-Location $repositoryRoot
try {
    Invoke-Native { docker compose -f demo/compose.yaml up -d postgres } 'Northstar PostgreSQL startup'
    $postgresId = (Invoke-Native { docker compose -f demo/compose.yaml ps -q postgres } 'Northstar PostgreSQL container lookup' | Select-Object -First 1).Trim()
    if (-not $postgresId) {
        throw 'Northstar PostgreSQL container was not created.'
    }

    $deadline = (Get-Date).AddMinutes(2)
    do {
        $health = (Invoke-Native { docker inspect --format '{{.State.Health.Status}}' $postgresId } 'Northstar PostgreSQL health inspection').Trim()
        if ($health -eq 'healthy') {
            break
        }
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $deadline)
    if ($health -ne 'healthy') {
        throw 'Northstar PostgreSQL did not become healthy within two minutes.'
    }

    Push-Location (Join-Path $repositoryRoot 'demo/dbt')
    try {
        Invoke-Native { uvx --from "dbt-core==1.10.*" --with "dbt-postgres==1.9.*" dbt build --profiles-dir . } 'dbt build'
        Invoke-Native { uvx --from "dbt-core==1.10.*" --with "dbt-postgres==1.9.*" dbt docs generate --profiles-dir . } 'dbt docs generate'
    }
    finally {
        Pop-Location
    }

    $env:DATAHUB_GMS_URL = if ($env:DATAHUB_GMS_URL) { $env:DATAHUB_GMS_URL } else { 'http://localhost:8080' }
    Invoke-Native { uvx --from "acryl-datahub[postgres,dbt]==1.6.0" datahub ingest run -c demo/datahub/postgres.yml } 'PostgreSQL metadata ingestion'
    Invoke-Native { uvx --from "acryl-datahub[postgres,dbt]==1.6.0" datahub ingest run -c demo/datahub/dbt.yml } 'dbt metadata ingestion'
    Invoke-Native { uvx --from "acryl-datahub==1.6.0" datahub properties upsert -f demo/datahub/structured_properties.yml } 'Structured-property upsert'
    Invoke-Native { uvx --from "acryl-datahub==1.6.0" python demo/datahub/seed_context.py } 'Northstar context seed'
}
finally {
    Pop-Location
}

Write-Host 'Northstar metadata load completed without deleting existing catalog or database state.'
