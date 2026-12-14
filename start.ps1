# Start GridHorizon with PowerShell, from the sources or from a downloaded package.
# The first start sets everything up.
#
#   .\start.ps1                 also: --port 8100, --map map.svg, --no-browser
#
# If Windows refuses to run the script, start it like this:
#   powershell -ExecutionPolicy Bypass -File .\start.ps1
#
# Keep this file plain ASCII: Windows PowerShell 5.1 reads it as ANSI.

$onWindows = $env:OS -eq 'Windows_NT'
$venvPython = Join-Path $PSScriptRoot $(if ($onWindows) { '.venv\Scripts\python.exe' } else { '.venv/bin/python' })

# Runs a program and stops the start if it fails.
function Invoke-Step([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "Failed with exit code ${LASTEXITCODE}: $program $arguments" }
}

# Finds Python on this computer, also when it is not in the PATH: 3.12 first, 3.13 or 3.14
# only if there is no 3.12.
function Find-Python {
    $candidates = @()
    foreach ($version in '3.12', '3.13', '3.14') {
        $short = $version.Replace('.', '')
        if ($onWindows) {
            $candidates += , @('py', "-$version")
            foreach ($hive in 'HKCU:', 'HKLM:') {
                $key = "$hive\Software\Python\PythonCore\$version\InstallPath"
                $folder = if (Test-Path $key) { (Get-Item $key).GetValue('') }
                if ($folder) { $candidates += , @(Join-Path $folder 'python.exe') }
            }
            foreach ($base in "$env:LOCALAPPDATA\Programs\Python", $env:ProgramFiles, "$env:SystemDrive\") {
                $candidates += , @("$base\Python$short\python.exe")
            }
        }
        else {
            foreach ($base in '', '/opt/homebrew/bin/', '/usr/local/bin/') { $candidates += , @("${base}python$version") }
        }
    }
    $candidates += @('python'), @('python3')

    $others = @{}
    foreach ($candidate in $candidates) {
        $name = $candidate[0]
        $options = @($candidate | Select-Object -Skip 1)
        if (-not (Get-Command $name -CommandType Application -ErrorAction SilentlyContinue)) { continue }
        $version = & $name @options -c 'import sys; print(*sys.version_info[:2], sep=chr(46))' 2>$null
        if ($LASTEXITCODE -ne 0) { continue }
        if ($version -eq '3.12') { return , $candidate }
        if (-not $others["$version"]) { $others["$version"] = $candidate }
    }
    foreach ($version in '3.13', '3.14') {
        if ($others[$version]) { return , $others[$version] }
    }
    throw 'Python 3.12 is required (python.org). 3.13 and 3.14 work as well.'
}

# false without .venv and for one that was copied from another computer
function Test-Venv {
    if (-not (Test-Path $venvPython)) { return $false }
    & $venvPython -c 'import sys' 2>$null
    return $LASTEXITCODE -eq 0
}

function New-Venv {
    $python = Find-Python
    Write-Host "Setting up .venv with: $python (can take a minute) ..."
    $folder = Join-Path $PSScriptRoot '.venv'
    if (Test-Path $folder) { Remove-Item $folder -Recurse -Force -ErrorAction Stop }
    $arguments = @($python | Select-Object -Skip 1) + @('-m', 'venv', $folder)
    Invoke-Step $python[0] $arguments
}

$oldPythonPath = $env:PYTHONPATH
$code = 1
Push-Location -LiteralPath $PSScriptRoot
try {
    if (Test-Path 'python\python.exe') {
        # package "windows-browser": brings its own Python, nothing to set up
        & (Join-Path $PSScriptRoot 'python\python.exe') -m outage_visualisation --browser @args
    }
    elseif (Test-Path 'requirements.txt') {
        # package "python": .venv/ready marks a finished setup
        if (-not ((Test-Path '.venv/ready') -and (Test-Venv))) {
            Write-Host 'First setup: installing the virtual environment and Python dependencies ...'
            New-Venv
            Write-Host 'Installing the Python packages (can take a few minutes) ...'
            Invoke-Step $venvPython @('-m', 'pip', 'install', '-r', 'requirements.txt', '--disable-pip-version-check')
            New-Item '.venv/ready' -ItemType File -Force -ErrorAction Stop | Out-Null
        }
        $env:PYTHONPATH = Join-Path $PSScriptRoot 'backend'
        Write-Host 'Starting GridHorizon ...'
        & $venvPython -m outage_visualisation --browser @args
    }
    else {
        # sources: needs Node.js to build the interface
        if (-not (Test-Venv)) { New-Venv }
        & $venvPython -c 'import outage_visualisation' 2>$null
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'Installing the Python packages (can take a few minutes) ...'
            Invoke-Step $venvPython @('-m', 'pip', 'install', '--disable-pip-version-check', '-c', 'release/constraints.txt', '-e', 'backend')
        }
        # npm.cmd: npm.ps1 is refused where scripts are not allowed
        $npm = if ($onWindows) { 'npm.cmd' } else { 'npm' }
        if (-not (Get-Command $npm -CommandType Application -ErrorAction SilentlyContinue)) {
            throw 'Node.js is required to build the interface (nodejs.org).'
        }
        Push-Location 'frontend'
        try {
            if (-not (Test-Path 'node_modules')) {
                Write-Host 'Installing the interface packages (can take a few minutes) ...'
                Invoke-Step $npm @('ci', '--no-fund')
            }
            Write-Host 'Building the interface ...'
            Invoke-Step $npm @('run', 'build') | Out-Null
        }
        finally { Pop-Location }
        # always the backend code of this checkout, even if .venv holds an older installation
        $env:PYTHONPATH = (@((Join-Path $PSScriptRoot 'backend'), $oldPythonPath) | Where-Object { $_ }) -join [IO.Path]::PathSeparator
        Write-Host 'Starting GridHorizon ...'
        & $venvPython -m outage_visualisation @args
    }
    $code = $LASTEXITCODE
}
catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
}
finally {
    $env:PYTHONPATH = $oldPythonPath
    Pop-Location
}
# keep the window open so that the message can be read (not on GitHub)
if ($code -ne 0 -and -not $env:CI) { Read-Host 'Press Enter to close' | Out-Null }
exit $code
