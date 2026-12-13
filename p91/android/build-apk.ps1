#requires -Version 5.1
<#
  Pi Connect 09.1 - Local diagnostic build on Windows. Uses installed tools only.
  Run from the extracted android folder with .\build-apk.ps1
  Optional parameters: -SdkRoot <folder> -JdkHome <folder> -BuildTools 35.0.0
  The debug signing key remains in the current Windows user's profile.
#>
[CmdletBinding()]
param(
    [string]$SdkRoot = '',
    [string]$JdkHome = '',
    [ValidatePattern('^\d+\.\d+\.\d+$')][string]$BuildTools = '35.0.0'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Invoke-PiConnectLocalTool {
    param([string]$ProgramPath, [string[]]$ArgumentsList)
    & $ProgramPath @ArgumentsList
    if ($LASTEXITCODE -ne 0) {
        $toolName = [System.IO.Path]::GetFileName($ProgramPath)
        throw "$toolName failed with exit code $LASTEXITCODE. Check the local build output."
    }
}

function Find-PiConnectToolchain {
    param([string[]]$Folders, [string[]]$RequiredFiles, [string]$MissingMessage)
    foreach ($folder in $Folders) {
        if ([string]::IsNullOrWhiteSpace($folder)) { continue }
        if (-not [System.IO.Path]::IsPathRooted($folder)) { continue }
        $available = $true
        foreach ($entry in $RequiredFiles) {
            if (-not (Test-Path -LiteralPath (Join-Path $folder $entry) -PathType Leaf)) {
                $available = $false
                break
            }
        }
        if ($available) { return (Get-Item -LiteralPath $folder).FullName }
    }
    throw $MissingMessage
}

$source = Join-Path $PSScriptRoot 'app\src\main'
foreach ($file in @('AndroidManifest.xml','assets\index.html','assets\app.js','assets\style.css','res\drawable-nodpi\qt.webp')) {
    $filePath = Join-Path $source $file
    if (-not (Test-Path -LiteralPath $filePath -PathType Leaf) -or (Get-Item -LiteralPath $filePath).Length -lt 1) {
        throw "Incomplete Android source. Missing $file"
    }
}

$sdkCandidates = @($SdkRoot)
if (-not $SdkRoot) {
    $sdkCandidates = @($env:ANDROID_SDK_ROOT, $env:ANDROID_HOME, "$env:LOCALAPPDATA\Android\Sdk")
}
$sdkTools = @('platforms\android-36\android.jar')
foreach ($tool in @('aapt2.exe','zipalign.exe','lib\d8.jar','lib\apksigner.jar')) {
    $sdkTools += "build-tools\$BuildTools\$tool"
}
$sdk = Find-PiConnectToolchain -Folders $sdkCandidates -RequiredFiles $sdkTools -MissingMessage "Missing installed Android SDK 36 or build-tools $BuildTools. Set -SdkRoot or -BuildTools. Nothing was installed."
$bt = Join-Path $sdk "build-tools\$BuildTools"
$platform = Join-Path $sdk 'platforms\android-36\android.jar'

$jdkCandidates = @($JdkHome)
if (-not $JdkHome) {
    $jdkCandidates = @($env:JAVA_HOME, "$env:ProgramFiles\Android\Android Studio\jbr",
                       "$env:LOCALAPPDATA\Programs\Android Studio\jbr")
    $compiler = Get-Command javac.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -ne $compiler) {
        $jdkCandidates += [System.IO.Path]::GetDirectoryName([System.IO.Path]::GetDirectoryName($compiler.Source))
    }
}
$jdkTools = @('bin\java.exe','bin\javac.exe','bin\keytool.exe','bin\jar.exe')
$jdk = Find-PiConnectToolchain -Folders $jdkCandidates -RequiredFiles $jdkTools -MissingMessage 'Missing JDK 17+ or Android Studio JBR. Supply -JdkHome. Nothing was installed.'
$java = Join-Path $jdk 'bin\java.exe'
$javac = Join-Path $jdk 'bin\javac.exe'
$jar = Join-Path $jdk 'bin\jar.exe'
$keytool = Join-Path $jdk 'bin\keytool.exe'
$aapt = Join-Path $bt 'aapt2.exe'
$align = Join-Path $bt 'zipalign.exe'
$d8 = Join-Path $bt 'lib\d8.jar'
$signer = Join-Path $bt 'lib\apksigner.jar'
$version = (& $javac -version 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $version -notmatch 'javac\s+(\d+)' -or [int]$Matches[1] -lt 17) {
    throw 'JDK 17 or 21 required. Use -JdkHome with a compatible JDK.'
}
Write-Output "Pi Connect 09.1 - Android 36 - tools $BuildTools - $version"

$temp = Join-Path ([System.IO.Path]::GetTempPath()) ('PiConnect-' + [guid]::NewGuid().ToString('N'))
[void][System.IO.Directory]::CreateDirectory($temp)
try {
    $gen = Join-Path $temp 'gen'
    $classes = Join-Path $temp 'classes'
    $dex = Join-Path $temp 'dex'
    foreach ($folder in @($gen,$classes,$dex)) { [void][System.IO.Directory]::CreateDirectory($folder) }
    $manifest = Join-Path $temp 'AndroidManifest.xml'
    $xml = [System.IO.File]::ReadAllText((Join-Path $source 'AndroidManifest.xml'))
    if (-not $xml.Contains('<manifest xmlns:')) { throw 'Unexpected application manifest.' }
    $xml = $xml.Replace('<manifest xmlns:', '<manifest package="vn.quoctuan.piconnect" xmlns:')
    [System.IO.File]::WriteAllText($manifest, $xml, [System.Text.UTF8Encoding]::new($false))
    $resources = Join-Path $temp 'resources.zip'
    $base = Join-Path $temp 'unsigned.apk'
    $archive = Join-Path $temp 'app.jar'
    $aligned = Join-Path $temp 'aligned.apk'
    $signed = Join-Path $temp 'PiConnect-09.1.apk'

    Invoke-PiConnectLocalTool $aapt @('compile','--dir',(Join-Path $source 'res'),'-o',$resources)
    Invoke-PiConnectLocalTool $aapt @('link','-I',$platform,'--manifest',$manifest,'--java',$gen,
        '--min-sdk-version','26','--target-sdk-version','36','--version-code','904','--version-name','0.9.4',
        '-A',(Join-Path $source 'assets'),'-o',$base,$resources)
    $sources = @(Get-ChildItem -LiteralPath @((Join-Path $source 'java'),$gen) -File -Recurse -Filter '*.java' |
        Sort-Object FullName | ForEach-Object { $_.FullName })
    if ($sources.Count -lt 8) { throw 'Incomplete Java source tree or missing generated R.java.' }
    # Keep the JDK boot symbols for LambdaMetafactory. D8 still targets Android API 26.
    $compile = @('-encoding','UTF-8','-source','8','-target','8','-classpath',$platform,'-d',$classes) + $sources
    Invoke-PiConnectLocalTool $javac $compile
    Invoke-PiConnectLocalTool $jar @('cf',$archive,'-C',$classes,'.')
    Invoke-PiConnectLocalTool $java @('-cp',$d8,'com.android.tools.r8.D8','--lib',$platform,'--min-api','26','--output',$dex,$archive)
    Invoke-PiConnectLocalTool $jar @('uf',$base,'-C',$dex,'classes.dex')
    Invoke-PiConnectLocalTool $align @('-f','4',$base,$aligned)

    # Standard local Android debug key only. No production keystore or remote signing.
    $keyFolder = Join-Path $HOME '.android'
    $key = Join-Path $keyFolder 'debug.keystore'
    if (-not (Test-Path -LiteralPath $key -PathType Leaf)) {
        [void][System.IO.Directory]::CreateDirectory($keyFolder)
        Invoke-PiConnectLocalTool $keytool @('-genkeypair','-keystore',$key,'-storepass','android','-keypass','android',
            '-alias','androiddebugkey','-dname','CN=Android Debug,O=Android,C=US','-validity','10000','-keyalg','RSA','-keysize','3072')
    }
    Invoke-PiConnectLocalTool $java @('-jar',$signer,'sign','--ks',$key,'--ks-key-alias','androiddebugkey',
        '--ks-pass','pass:android','--key-pass','pass:android','--out',$signed,$aligned)
    Invoke-PiConnectLocalTool $java @('-jar',$signer,'verify','--verbose','--print-certs',$signed)
    $out = Join-Path $PSScriptRoot 'out'
    [void][System.IO.Directory]::CreateDirectory($out)
    $apk = Join-Path $out 'PiConnect-09.1.apk'
    if (Test-Path -LiteralPath $apk) {
        $apk = Join-Path $out ('PiConnect-09.1-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.apk')
    }
    [System.IO.File]::Copy($signed, $apk, $false)
    $hash = (Get-FileHash -LiteralPath $apk -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -ne (Get-FileHash -LiteralPath $signed -Algorithm SHA256).Hash.ToLowerInvariant()) {
        throw 'APK copy failed SHA-256 verification.'
    }
    Write-Output "APK=$apk"
    Write-Output "SHA256=$hash"
} finally {
    if (Test-Path -LiteralPath $temp -PathType Container) {
        Remove-Item -LiteralPath $temp -Recurse -Force
    }
}
