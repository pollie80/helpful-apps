# Sets every RGB device (except the ones you skip) to one colour, then exits.
# A run-once replacement for SignalRGB-style apps that keep re-sending colours all day.
# Runs at logon from the elevated scheduled task "RGB Colour Once" (see install.ps1).
#
# How: start the OpenRGB service just long enough to detect hardware (it owns the SMBus/PawnIO
# access RAM needs), push the colour through the OpenRGB CLI, stop the service.
# The colour lives in each device's controller afterwards, so nothing keeps running.
#
# OpenRGB.exe is a GUI-subsystem program that prints to the parent console, so its output is
# read back from this console's screen buffer.
#
# Settings come from rgb-config.json next to this script (copy rgb-config.example.json).

param(
    [string]$Color,
    [int]$HoldSeconds = 0   # debugging: keep the OpenRGB service running this long after setting
)

$ErrorActionPreference = 'Stop'
$orgb = 'C:\Program Files\OpenRGB\OpenRGB.exe'
$logFile = Join-Path $PSScriptRoot 'last-run.log'
$configFile = Join-Path $PSScriptRoot 'rgb-config.json'

function Log($m) { "$(Get-Date -f 'yyyy-MM-dd HH:mm:ss') $m" | Add-Content $logFile -Encoding UTF8 }
Set-Content $logFile "" -Encoding UTF8

if (-not (Test-Path $configFile)) { Log "no rgb-config.json - copy rgb-config.example.json and edit it"; exit 1 }
$cfg = Get-Content $configFile -Raw | ConvertFrom-Json
if (-not $Color) { $Color = "$($cfg.color)" }
$Color = $Color.Trim().TrimStart('#')
$skip = @($cfg.skip | % { [regex]::Escape($_) }) -join '|'
$expected = [ordered]@{}
if ($cfg.expected) { $cfg.expected.PSObject.Properties | % { $expected[$_.Name] = [int]$_.Value } }
$defaultMode = if ($cfg.defaultMode) { "$($cfg.defaultMode)" } else { 'Direct' }
$waitMinutes = if ($cfg.waitMinutes) { [double]$cfg.waitMinutes } else { 2 }
# Extra passes, in seconds after the first one (see the pass loop below). Older configs had a
# single "secondPassSeconds".
$passDelays = if ($null -ne $cfg.passDelays) { @($cfg.passDelays | % { [int]$_ }) }
              elseif ($null -ne $cfg.secondPassSeconds) { @([int]$cfg.secondPassSeconds) | ? { $_ -gt 0 } }
              else { @(30, 120) }

$raw = $Host.UI.RawUI
try { $raw.BufferSize = New-Object Management.Automation.Host.Size(300, 3000) } catch {}

function Invoke-Orgb([string[]]$argv) {
    Clear-Host
    Start-Process $orgb -ArgumentList $argv -NoNewWindow -Wait
    $y = $raw.CursorPosition.Y
    if ($y -lt 1) { return @() }
    $cells = $raw.GetBufferContents((New-Object Management.Automation.Host.Rectangle(0, 0, 299, $y)))
    for ($r = 0; $r -le $cells.GetUpperBound(0); $r++) {
        (-join (0..$cells.GetUpperBound(1) | % { $cells[$r, $_].Character })).TrimEnd()
    }
}

# Current device list ("0: Name" lines); keeps the previous list if the read comes back empty.
function Get-DeviceList($fallback) {
    $list = @(Invoke-Orgb @('--list-devices') | ? { $_ -match '^\d+: ' })
    if ($list.Count) { $list } else { $fallback }
}

# CLI arguments that set one device: the first "devices" rule whose match is in the name decides
# mode and zone sizes.
function Get-SetArgs($idx, $name) {
    $rule = $cfg.devices | ? { $name -match [regex]::Escape($_.match) } | select -First 1
    $mode = if ($rule -and $rule.mode) { "$($rule.mode)" } else { $defaultMode }
    $a = @()
    if ($rule -and $rule.zoneSizes) {
        $rule.zoneSizes.PSObject.Properties | % { $a += @('-d', $idx, '-z', $_.Name, '-s', "$($_.Value)") }
    }
    $a + @('-d', $idx, '-m', $mode, '-c', $Color)
}

# Devices from "expected" that have not shown up yet (name substring = how many must appear).
function Get-Missing($devs) {
    @($expected.Keys | ? { @($devs -match [regex]::Escape($_)).Count -lt $expected[$_] })
}

Log "start, colour #$Color"

# SignalRGB must not hold the SMBus. Harmless if it is not installed.
Get-Process SignalRgb, SignalRgbLauncher -ErrorAction SilentlyContinue | Stop-Process -Force
Stop-Service 'SignalRgb.Service' -Force -ErrorAction SilentlyContinue
# Same for MSI Center's Mystic Light, which would otherwise re-apply its own lighting afterwards
# (install.ps1 sets these to Manual; this catches MSI Center having started them again).
Stop-Service 'Mystic_Light_Service', 'LightKeeperService' -Force -ErrorAction SilentlyContinue
Get-Process LEDKeeper2 -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

# The task runs right at logon, so some devices may not be ready yet. OpenRGB only detects when
# its service starts, so if any expected device is missing the service is restarted to rescan,
# until waitMinutes. Then whatever was found gets coloured.
$deadline = (Get-Date).AddMinutes($waitMinutes)
$devices = @(); $missing = @()
try {
    while ($true) {
        Start-Service 'OpenRGB'
        $started = Get-Date
        # Give one detection pass time to finish. Detection is slow right after boot (USB/HID
        # devices come last), so the count can sit still for a while before the keyboard appears;
        # restarting too early just starts detection over and never reaches it.
        # With an expected list: wait up to 45 s for it. Without one: stop once the count has
        # been stable for 10 s.
        $prev = -1; $stableSince = Get-Date
        while (((Get-Date) - $started).TotalSeconds -lt 45) {
            Start-Sleep 2
            $devices = @(Invoke-Orgb @('--list-devices') | ? { $_ -match '^\d+: ' })
            if ($expected.Count) {
                if (-not (Get-Missing $devices)) { break }
            } else {
                if ($devices.Count -ne $prev) { $prev = $devices.Count; $stableSince = Get-Date }
                elseif ($devices.Count -gt 0 -and ((Get-Date) - $stableSince).TotalSeconds -ge 10) { break }
            }
        }
        $missing = Get-Missing $devices
        if (-not $missing) { break }
        # Out of time: keep this service instance running and colour what it found. (Stopping it
        # here would make every CLI call below fall back to its own slow local detection.)
        if ((Get-Date) -ge $deadline) { Log ("gave up waiting for: " + ($missing -join ', ')); break }
        Log ("missing: " + ($missing -join ', ') + " - rescanning")
        Stop-Service 'OpenRGB' -Force
        Start-Sleep 3
    }
    Log ("detected: " + ($devices -join ' | '))

    # Several passes. Right after boot - especially the first boot after a Windows update - a
    # device can accept the command and then reset itself (seen with the keyboard, and with the
    # board rejecting its zones a minute later). Later passes catch that; on a device that already
    # has the colour they change nothing. Each later pass re-reads the device list, because a
    # device that reset can come back with a new index or different zones.
    $first = Get-Date
    $schedule = @(0) + $passDelays
    for ($pass = 1; $pass -le $schedule.Count; $pass++) {
        if ($pass -gt 1) {
            $wait = $schedule[$pass - 1] - ((Get-Date) - $first).TotalSeconds
            Log "pass $pass in $([int][Math]::Max($wait, 0)) s"
            if ($wait -gt 0) { Start-Sleep -Seconds $wait }
            $devices = Get-DeviceList $devices
        }
        $seen = @{}
        foreach ($line in $devices) {
            $idx, $name = $line -split ': ', 2
            $nth = $seen[$name] = 1 + [int]$seen[$name]   # which "ENE DRAM" this is
            if ($skip -and $name -match $skip) { if ($pass -eq 1) { Log "skip $name" }; continue }

            for ($try = 1; $try -le 6; $try++) {
                $argv = Get-SetArgs $idx $name
                $res = @(Invoke-Orgb $argv | ? { $_ })
                Log "set $name (pass $pass, try $try) :: $($argv -join ' ') :: $($res -join ' / ')"
                # Only a CLI error line counts; "[Error  ]" log lines (e.g. PawnIO modules for other
                # chipsets failing to load) are normal noise.
                if (-not ($res -match '^Error:')) { break }
                Start-Sleep 3
                # "Empty device ID": a fresh CLI client sometimes validates -d before the server has
                # sent every controller - just retry. Anything else (e.g. "Invalid zone ID") means
                # the device changed under us: re-read the list and find it again.
                if (-not ($res -match 'Empty device ID')) {
                    $devices = Get-DeviceList $devices
                    $again = @($devices | ? { ($_ -split ': ', 2)[1] -eq $name })
                    if ($again.Count -ge $nth) { $idx = ($again[$nth - 1] -split ': ', 2)[0] }
                }
            }
        }
    }
}
finally {
    if ($HoldSeconds -gt 0) {
        Log "holding OpenRGB service for $HoldSeconds s"
        Log ("state: " + ((Invoke-Orgb @('--list-detailed') | ? { $_ -match '^\d+:|Modes:|Current|Colou?r' }) -join ' / '))
        Start-Sleep $HoldSeconds
    }
    Start-Sleep 2
    Stop-Service 'OpenRGB' -Force -ErrorAction SilentlyContinue
    Log "done, OpenRGB service stopped"
}
