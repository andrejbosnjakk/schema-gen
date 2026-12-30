# Smoke test of the built (or installed) desktop app: .\packaging\smoke.ps1 [-Exe <schemagen.exe>]
# Starts it with a fresh SCHEMAGEN_HOME, waits for /api/health, checks the "schemagen" window, closes it, checks the server stopped.
param([string]$Exe = "$PSScriptRoot\build\app\schemagen\schemagen.exe", [string]$Home_ = "$env:RUNNER_TEMP\schemagen-home")
$ErrorActionPreference = "Stop"
if (-not $env:RUNNER_TEMP) { $Home_ = Join-Path $env:TEMP "schemagen-smoke" }
Remove-Item -Recurse -Force $Home_ -ErrorAction SilentlyContinue
$env:SCHEMAGEN_HOME = $Home_; $log = "$Home_\logs\schemagen.log"

# the second process of an export (D138): the exe draws an overview without opening a window; 3 = "these are not the files the app has read"
$ex = Get-ChildItem "$(Split-Path $Exe)" -Recurse -Filter schemagen.yml | Select-Object -First 1
$a = Start-Process $Exe -ArgumentList "--overview-aside", "`"$($ex.DirectoryName)`"", "`"$env:TEMP`"", "{}" -PassThru
if (-not $a.WaitForExit(60000)) { $a.Kill(); throw "--overview-aside did not end" }
if ($a.ExitCode -ne 3) { throw "--overview-aside ended with $($a.ExitCode), expected 3" }

$sw = [Diagnostics.Stopwatch]::StartNew(); $p = Start-Process $Exe -PassThru; $url = $null
while (-not $url -and $sw.Elapsed.TotalSeconds -lt 90) {
    if ($p.HasExited) { throw "the app exited during startup (code $($p.ExitCode)); see $log" }
    if (Test-Path $log) { $m = Select-String -Path $log -Pattern "serving (http://\S+)"; if ($m) { $url = $m.Matches[0].Groups[1].Value } }
    Start-Sleep -Milliseconds 100
}
if (-not $url) { throw "no server within 90 s; see $log" }
$health = Invoke-RestMethod "${url}api/health"
"health after {0:N2} s at {1}: {2}" -f $sw.Elapsed.TotalSeconds, $url, ($health | ConvertTo-Json -Compress)
while (-not (Get-Process -Id $p.Id).MainWindowTitle -and $sw.Elapsed.TotalSeconds -lt 90) { Start-Sleep -Milliseconds 200 }
$title = (Get-Process -Id $p.Id).MainWindowTitle
if ($title -ne "schemagen") { throw "window title '$title', expected 'schemagen'" }
"window '$title' after {0:N2} s" -f $sw.Elapsed.TotalSeconds
# a sheet of 500 wires from the choice of the file to the answer (D146), as soon as the window is up; the map itself then takes about half a second
$py = "$PSScriptRoot\.venv\Scripts\python.exe"
if (Test-Path $py) {
    $sheet = "$env:TEMP\schemagen-500"; & $py -m schemagen synth --readable --wires 500 --seed 1 -o $sheet | Out-Null
    $times = 1..5 | ForEach-Object {
        $t = [Diagnostics.Stopwatch]::StartNew()
        $code = & curl.exe -s -o NUL -w "%{http_code}" -F "file=@$sheet\wires.xlsx" "${url}api/import"
        if ($code -ne "200") { throw "importing 500 wires answered $code" }
        $t.Elapsed.TotalSeconds
    }
    "import of 500 wires: " + (($times | ForEach-Object { "{0:N2} s" -f $_ }) -join ", ")
    if (($times | Measure-Object -Maximum).Maximum -gt 3) { throw "importing 500 wires took more than 3 s" }
}
Start-Sleep 2
(Get-Process -Id $p.Id).CloseMainWindow() | Out-Null
if (-not $p.WaitForExit(15000)) { $p.Kill(); throw "the app did not exit after its window closed" }
$answers = $true  # any failure (refused, or a timeout, whose exception type differs between PowerShell 5.1 and 7) means it stopped
try { Invoke-WebRequest "${url}api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null } catch { $answers = $false }
if ($answers) { throw "the server still answers after exit" }
"closed; server stopped"
Get-Content $log
