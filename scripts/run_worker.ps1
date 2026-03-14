[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

param(
    [string]$EnvFile = "",
    [switch]$Once
)

if ($EnvFile) {
    $env:ENV_FILE = $EnvFile
}

$argsList = @()
if ($Once) {
    $argsList += "--once"
}

python -B .\scripts\run_worker.py @argsList
