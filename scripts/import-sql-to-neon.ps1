# Load DATABASE_URL_UNPOOLED from .env.local and run a SQL file against Neon.
param(
    [string]$SqlFile = "C:\Users\Guym\Downloads\bread_factory.sql",
    [string]$EnvLocal = "C:\Cursor Projects\Bread Factory\.env.local"
)

$ErrorActionPreference = "Stop"
$psql = "C:\Program Files\PostgreSQL\16\bin\psql.exe"
if (-not (Test-Path $psql)) {
    Write-Error "psql not found at $psql"
}
if (-not (Test-Path $SqlFile)) {
    Write-Error "SQL file not found: $SqlFile"
}
if (-not (Test-Path $EnvLocal)) {
    Write-Error "Missing $EnvLocal — run 'neon deploy' first."
}

$uri = $null
Get-Content $EnvLocal | ForEach-Object {
    if ($_ -match '^DATABASE_URL_UNPOOLED=(.+)$') { $uri = $matches[1].Trim() }
}
if (-not $uri) {
    Get-Content $EnvLocal | ForEach-Object {
        if ($_ -match '^DATABASE_URL=(.+)$') { $uri = $matches[1].Trim() }
    }
}
if (-not $uri) {
    Write-Error "No DATABASE_URL_UNPOOLED or DATABASE_URL in .env.local"
}
if ($uri -match '-pooler\.') {
    Write-Warning "Using pooled URL; for large imports prefer DATABASE_URL_UNPOOLED (direct host)."
}

Write-Host "Testing Neon connection..."
& $psql $uri -v ON_ERROR_STOP=1 -c "SELECT current_database() AS db, 1 AS ok;"
Write-Host "Importing $SqlFile ..."
& $psql $uri -v ON_ERROR_STOP=1 -f $SqlFile
Write-Host "Import finished."