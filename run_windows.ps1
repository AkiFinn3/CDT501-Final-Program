$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$candidates = @("C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-1169-0_26.1130.1169.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe")
foreach ($name in @("python", "python3")) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
}
$candidates += @(Get-ChildItem -Path "C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.*/dependencies/python/python.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName)
foreach ($candidate in $candidates) {
    $ErrorActionPreference = "Continue"
    & $candidate -c "import pdfplumber; assert pdfplumber.__version__ == '0.11.9'" 2>$null
    $probeExit = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($probeExit -eq 0) {
        & $candidate run.py
        exit $LASTEXITCODE
    }
}
Write-Host "Python 3.11+ and pdfplumber 0.11.9 are required."
Write-Host "Install dependencies: python -m pip install -r requirements.txt"
Write-Host "Then run: python run.py"
exit 1

