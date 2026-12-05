# Arma el zip de entrega de Evaluacion3 desde git, nunca copiando la carpeta.
#
# Uso (PowerShell, desde la carpeta Evaluacion3):
#   .\scripts\armar_entrega.ps1                          # usa HEAD
#   .\scripts\armar_entrega.ps1 -Version v3.0-entrega    # usa un tag o commit
#   .\scripts\armar_entrega.ps1 -Salida C:\entregas\Al_Sahara_U3.zip
#
# Por qué desde git: copiar la carpeta a mano incluye lo que .gitignore excluye (secrets/, mail-outbox/, .env,
# .venv/, cachés). git archive solo empaqueta archivos versionados de la versión indicada.
# Después de armarlo, el script abre el zip y falla si encuentra rutas o contenidos que no deben salir.

param(
    [string]$Version = "HEAD",
    [string]$Salida = ""
)

$ErrorActionPreference = "Stop"
$raiz = (git rev-parse --show-toplevel).Trim()
$carpeta = "Evaluacion3"
if (-not (Test-Path (Join-Path $raiz $carpeta))) { throw "No encuentro $carpeta en el repositorio $raiz" }

$commit = (git rev-parse --short "$Version^{commit}").Trim()
if (-not $Salida) { $Salida = Join-Path (Split-Path $raiz) "Al_Sahara_U3_$commit.zip" }

# Cambios sin commit no entran al zip: avisar para que nadie crea que entregó algo que no está.
if ($Version -eq "HEAD") {
    $pendientes = git -C $raiz status --porcelain -- $carpeta
    if ($pendientes) {
        Write-Host "ATENCION: hay cambios sin commit en $carpeta y NO van en el zip:" -ForegroundColor Yellow
        $pendientes | ForEach-Object { Write-Host "  $_" }
    }
}

git -C $raiz archive --format=zip --prefix="$carpeta/" -o $Salida "${Version}:$carpeta"
Write-Host "Zip creado: $Salida (commit $commit)"

# ------------------------------------------------------------------ revisión del contenido
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::OpenRead($Salida)
$problemas = @()
try {
    $prohibidas = '(^|/)(secrets|mail-outbox|\.venv|\.pytest_cache|__pycache__|node_modules)/|(^|/)\.env$|\.(pem|key|db)$|outbox\.jsonl$|seed\.env$|store\.json$'
    # Patrones de contenido que no deben aparecer en archivos de texto entregados.
    $sospechosos = @(
        @{ n = "enlace de verificación con token"; p = 'verificar\.php\?token=[A-Za-z0-9_-]{16,}' },
        # un valor literal, no el código que lo genera (gen_secrets.py escribe "=<expresión entre llaves>")
        @{ n = "contraseña de personal";            p = '(?m)SEED_(ADMIN|CAJERO)_PASSWORD=[A-Za-z0-9_-]{8,}\s*$' },
        @{ n = "clave privada";                     p = '-----BEGIN [A-Z ]*PRIVATE KEY-----' }
    )
    foreach ($e in $zip.Entries) {
        if ($e.FullName -match $prohibidas) { $problemas += "ruta no permitida: $($e.FullName)"; continue }
        if ($e.Length -eq 0 -or $e.Length -gt 2MB -or $e.FullName -match '\.(png|jpe?g|gif|webp|ico|zip|mp4|pdf)$') { continue }
        $r = New-Object IO.StreamReader($e.Open())
        try { $texto = $r.ReadToEnd() } finally { $r.Dispose() }
        foreach ($s in $sospechosos) {
            if ($texto -match $s.p) { $problemas += "$($s.n): $($e.FullName)" }
        }
    }
    Write-Host "Archivos en el zip: $($zip.Entries.Count)"
} finally {
    $zip.Dispose()
}

if ($problemas) {
    Write-Host "El zip NO esta listo para entregar:" -ForegroundColor Red
    $problemas | ForEach-Object { Write-Host "  $_" -ForegroundColor Red }
    exit 1
}
Write-Host "Revision OK: sin secrets/, mail-outbox/, .env, caches ni tokens." -ForegroundColor Green
