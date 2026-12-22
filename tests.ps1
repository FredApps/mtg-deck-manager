# tests.ps1 1.1.0 - alle Python-Tests, Seitenbau und Selbsttest des Deck-Managers in einem Aufruf.
# Runs all Python tests, the page build and the Deck Manager self-test in one call.
# Warum: fester Aufruf statt Bash-Schleife, damit Waechter und Guard nicht bei jedem Testlauf fragen.
# 1.1.0: bei Fehlern die letzten 15 Zeilen zeigen; Seitenbau schreibt nach _test\_bau\, nicht in die getrackte spielweise.html.
$Version = '1.1.0'
$Ordner = $PSScriptRoot
$Log = Join-Path $Ordner 'logs\dev-skripte.log'
Push-Location $Ordner
$Fehler = @()
function Show-Ende($Ausgabe) { $Ausgabe | Select-Object -Last 15 | ForEach-Object { "    $_" } }
$Tests = Get-ChildItem -Path (Join-Path $Ordner '_test') -Filter 'test_*.py'
foreach ($t in $Tests) {
    $Aus = & python -I $t.FullName 2>&1
    if ($LASTEXITCODE -ne 0) { $Fehler += $t.Name; "  FEHL $($t.Name)"; Show-Ende $Aus }
}
"py-tests: $($Tests.Count) Dateien, Fehler/failed: $($Fehler.Count)"

$env:SEITE_ZIEL = Join-Path $Ordner '_test\_bau\spielweise.html'
$Aus = & python -I seite_bauen.py 2>&1
Remove-Item Env:\SEITE_ZIEL
if ($LASTEXITCODE -ne 0) { $Fehler += 'seite_bauen.py'; 'FEHL seite_bauen.py'; Show-Ende $Aus } else { 'seite_bauen.py ok' }

$Selbst = & python -I app.py --selbsttest 2>&1
if ($LASTEXITCODE -ne 0) { $Fehler += 'selbsttest'; Show-Ende $Selbst }
"selbsttest: $(($Selbst | Select-Object -Last 1))"
Pop-Location

Add-Content -LiteralPath $Log -Value ("{0}`ttests {1}`t{2} Tests, {3} Fehler" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Version, $Tests.Count, $Fehler.Count) -Encoding UTF8
if ($Fehler.Count) { exit 1 }
