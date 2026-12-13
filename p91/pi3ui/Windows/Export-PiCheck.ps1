#Requires -Version 5.1
# Local, read-only checks. One new report, no uploads, no system changes.
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-PiCheckOutputDirectory {
    $homePath = [Environment]::GetFolderPath([Environment+SpecialFolder]::UserProfile)
    $dirs = @(
        (Join-Path -Path $homePath -ChildPath 'Downloads')
        [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
    )
    foreach ($folder in $dirs) {
        if ($folder -notmatch '^[A-Za-z]:\\') { continue }
        $drive = [System.IO.DriveInfo]::new([System.IO.Path]::GetPathRoot($folder))
        if ($drive.DriveType -ne [System.IO.DriveType]::Fixed) { continue }
        if (-not [System.IO.Directory]::Exists($folder)) { continue }
        $current = [System.IO.DirectoryInfo]::new($folder)
        $valid = $true
        while ($null -ne $current) {
            if (($current.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                $valid = $false
                break
            }
            $current = $current.Parent
        }
        if ($valid) { return $folder }
    }
    throw 'Local Downloads or Desktop folder unavailable.'
}

try {
    $dest = Get-PiCheckOutputDirectory
    $os = Get-CimInstance -ClassName Win32_OperatingSystem -Property Caption,BuildNumber,ProductType,TotalVisibleMemorySize,FreePhysicalMemory,SystemDrive
    $osName = if ($os.ProductType -eq 1) { 'Windows' } else { 'Windows Server' }
    if ([string]$os.Caption -cmatch 'Windows(?: Server)? [0-9]{1,4}(?:\.[0-9])?(?: R2)?\b') {
        $osName = $Matches[0]
    }
    $arch = if ([Environment]::Is64BitOperatingSystem) { 64 } else { 32 }
    $memoryTotal = [long][Math]::Floor(([double]$os.TotalVisibleMemorySize / 1024))
    $memoryFree = [long][Math]::Floor(([double]$os.FreePhysicalMemory / 1024))
    if ($memoryTotal -le 0 -or $memoryFree -gt $memoryTotal) { throw 'Missing memory counters' }

    $cpuPercent = $null
    try {
        $loads = @(Get-CimInstance -ClassName Win32_Processor -Property LoadPercentage |
            Where-Object { $null -ne $_.LoadPercentage -and $_.LoadPercentage -le 100 })
        if ($loads.Count -gt 0) {
            $average = ($loads | Measure-Object -Property LoadPercentage -Average).Average
            $cpuPercent = [int][Math]::Round([double]$average)
        }
    } catch { $cpuPercent = $null }

    $totalDisk = $null
    $freeDisk = $null
    try {
        $driveLetter = [string]$os.SystemDrive
        if ($driveLetter -match '^[A-Za-z]:$') {
            $disk = Get-CimInstance -ClassName Win32_LogicalDisk -Filter "DeviceID='$driveLetter'" -Property Size,FreeSpace
            if ($null -ne $disk.FreeSpace -and $disk.Size -gt 0) {
                $totalDisk = [long][Math]::Floor(([double]$disk.Size / 1MB))
                $freeDisk = [long][Math]::Floor(([double]$disk.FreeSpace / 1MB))
            }
        }
    } catch {
        $totalDisk = $null
        $freeDisk = $null
    }

    $connected = $null
    try {
        $adapters = @(Get-CimInstance -ClassName Win32_NetworkAdapter -Filter 'PhysicalAdapter=TRUE AND NetConnectionStatus=2' -Property NetConnectionStatus)
        $connected = $adapters.Count
    } catch { $connected = $null }

    $time = [DateTimeOffset]::Now
    $culture = [System.Globalization.CultureInfo]::InvariantCulture
    $ref = [Guid]::NewGuid().ToString('N').Substring(0,4).ToUpperInvariant()
    $name = 'PI-CHECK-' + $time.ToString('yyyyMMdd-HHmmss', $culture) + '-' + $ref + '.json'
    $report = [ordered]@{
        kind = 'PI-CHECK'
        schema = 1
        captured_at = $time.ToString("yyyy-MM-dd'T'HH:mm:sszzz", $culture)
        ref = $ref
        os = $osName
        build = [int]$os.BuildNumber
        bits = $arch
        cpu_percent = $cpuPercent
        logical_cpus = [Environment]::ProcessorCount
        memory_total_mib = $memoryTotal
        memory_free_mib = $memoryFree
        disk_total_mib = $totalDisk
        disk_free_mib = $freeDisk
        links_up = $connected
    }
    $json = $report | ConvertTo-Json -Compress
    $content = [Text.UTF8Encoding]::new($false).GetBytes($json)
    $target = Join-Path -Path $dest -ChildPath $name
    $stream = [System.IO.File]::Open($target, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    try {
        $stream.Write($content, 0, $content.Length)
    } finally {
        $stream.Dispose()
    }
    Write-Host "Da tao bao cao $ref tai $target"
    Write-Host 'Mo File Manager tren Pi, chon Tai tep len va gui tep nay vao Chung.'
    exit 0
} catch {
    Write-Host 'Khong tao duoc bao cao. Kiem tra WMI, quyen ghi va thu muc Downloads cua ban.'
    exit 1
}
