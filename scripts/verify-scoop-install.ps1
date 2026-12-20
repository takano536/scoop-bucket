[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BucketRoot,
    [Parameter(Mandatory = $true)]
    [string]$UpstreamDirectory,
    [Parameter(Mandatory = $true)]
    [string]$OutputDirectory,
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$BucketCommit,
    [Parameter(Mandatory = $true)]
    [string]$ExpectedVersion,
    [Parameter(Mandatory = $true)]
    [string]$ExpectedCommit,
    [Parameter(Mandatory = $true)]
    [string]$ExpectedHash,
    [Parameter(Mandatory = $true)]
    [string]$ExpectedUrl,
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[a-z0-9]+(?:-[a-z0-9]+)*$')]
    [string]$AppName
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'accept-hermes-desktop-light-helpers.ps1')
$BucketRoot = (Resolve-Path -LiteralPath $BucketRoot).Path
$UpstreamDirectory = (Resolve-Path -LiteralPath $UpstreamDirectory).Path
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null

$repo = 'takano536/scoop-bucket'
$alias = 'takano536-verify'
$appName = $AppName
# The shortcut label is part of the package contract; read it from the manifest
# being verified so the stable and canary packages can differ.
$expectedManifest = Get-Content -LiteralPath (Join-Path $BucketRoot "bucket\$appName.json") -Raw | ConvertFrom-Json
$expectedShortcutName = "$($expectedManifest.shortcuts[0][1]).lnk"
 $evidence = [ordered]@{
     schema = 1
     status = 'failed'
     runner = 'GitHub-hosted windows-latest; this is not a clean general Windows environment.'
     repository = $repo
     bucketAlias = $alias
     bucketCommit = $BucketCommit
     app = $appName
     expected = [ordered]@{
         version = $ExpectedVersion
         commit = $ExpectedCommit
         hash = $ExpectedHash
         url = $ExpectedUrl
     }
 }
 $appProcess = $null
 $gatewayProcess = $null
 $secret = $null

function Write-EvidenceJson {
    param(
        [Parameter(Mandatory = $true)] [string]$Path,
        [Parameter(Mandatory = $true)] [object]$Value
    )
    $Value | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath $Path -Encoding utf8NoBOM
}

function Invoke-CapturedScoop {
    param(
        [Parameter(Mandatory = $true)] [string]$Name,
        [Parameter(Mandatory = $true)] [string[]]$Arguments
    )
    $output = @(& scoop @Arguments 2>&1 | ForEach-Object { [string]$_ })
    $exitCode = $LASTEXITCODE
    $text = $output -join "`n"
    Set-Content -LiteralPath (Join-Path $OutputDirectory "$Name.log") -Value $text -Encoding utf8NoBOM
    if ($exitCode -ne 0) {
        throw "scoop $($Arguments -join ' ') failed with exit code $exitCode"
    }
    return $text
}

function Wait-Http {
    param(
        [Parameter(Mandatory = $true)] [string]$Uri,
        [int]$TimeoutSeconds = 120
    )
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    do {
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $Uri -TimeoutSec 5
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) {
                return
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Timed out waiting for $Uri"
}

function Stop-VerificationProcesses {
    if ($appProcess -and !$appProcess.HasExited) {
        Stop-Process -Id $appProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if ($gatewayProcess -and !$gatewayProcess.HasExited) {
        Stop-Process -Id $gatewayProcess.Id -Force -ErrorAction SilentlyContinue
    }
}

function Add-Summary {
    param([Parameter(Mandatory = $true)] [string]$Text)
    Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY -Value $Text -Encoding utf8NoBOM
}
function Resolve-LinkTarget {
    param([Parameter(Mandatory = $true)] [string]$Path)
    $item = Get-Item -LiteralPath $Path -Force
    $targets = @($item.Target)
    if ($targets.Count -eq 0 -or [string]::IsNullOrWhiteSpace([string]$targets[0])) {
        return $item.FullName
    }
    $target = [string]$targets[0]
    if (![IO.Path]::IsPathRooted($target)) {
        $target = Join-Path $item.DirectoryName $target
    }
    return (Get-Item -LiteralPath $target -Force).FullName
}

try {
    $scoopRoot = Join-Path $env:USERPROFILE 'scoop'
    $env:PATH = "$(Join-Path $scoopRoot 'shims');$env:PATH"
    if (!(Get-Command scoop -ErrorAction SilentlyContinue)) {
        throw 'Scoop is not available after the official non-admin installer step'
    }

    Invoke-CapturedScoop -Name 'scoop-bucket-add' -Arguments @('bucket', 'add', $alias, "https://github.com/$repo") | Out-Null
    # Install from the exact published commit the expectations were derived
    # from, so a writeback landing mid-run cannot mismatch them.
    $bucketClone = Join-Path $scoopRoot "buckets\$alias"
    & git -C $bucketClone fetch --no-tags origin $BucketCommit
    if ($LASTEXITCODE -ne 0) { throw "fetch failed for bucket commit $BucketCommit" }
    & git -C $bucketClone checkout --detach $BucketCommit
    if ($LASTEXITCODE -ne 0) { throw "checkout failed for bucket commit $BucketCommit" }
    # A fresh runner has no LAST_UPDATE, so Scoop would self-update and pull every
    # bucket before installing. The verify bucket is pinned to BucketCommit, and
    # that implicit pull fails on the detached HEAD.
    $installOutput = Invoke-CapturedScoop -Name 'scoop-install' -Arguments @('install', '--no-update-scoop', "$alias/$appName")
    $bucketHead = (& git -C $bucketClone rev-parse HEAD).Trim()
    if ($bucketHead -ne $BucketCommit) {
        throw "Scoop bucket moved to $bucketHead during install; expected $BucketCommit"
    }
    $listOutput = Invoke-CapturedScoop -Name 'scoop-list' -Arguments @('list')
    $infoOutput = Invoke-CapturedScoop -Name 'scoop-info' -Arguments @('info', "$alias/$appName")

    $bucketManifestPath = Join-Path $scoopRoot "buckets\$alias\bucket\$appName.json"
    if (!(Test-Path -LiteralPath $bucketManifestPath)) {
        throw "Public bucket manifest was not installed: $bucketManifestPath"
    }
    $bucketManifestText = Get-Content -LiteralPath $bucketManifestPath -Raw
    $manifest = $bucketManifestText | ConvertFrom-Json
    $manifestVersion = [string]$manifest.version
    if ($manifestVersion -ne $ExpectedVersion) {
        throw "Public bucket manifest version was $manifestVersion, expected $ExpectedVersion"
    }
    $publicShortcutEntries = @($manifest.shortcuts)
    if ($publicShortcutEntries.Count -eq 0 -or [string]::IsNullOrWhiteSpace([string]$publicShortcutEntries[0][0])) {
        throw 'Public bucket manifest has no shortcut executable entry'
    }
    $publicExecutableName = [string]$publicShortcutEntries[0][0]
    $manifestUrl = [string]$manifest.architecture.'64bit'.url
    $manifestHash = [string]$manifest.architecture.'64bit'.hash
    if ($manifestUrl -ne $ExpectedUrl -or $manifestHash -ne $ExpectedHash) {
        throw 'Public bucket manifest URL or hash does not match the published release'
    }

    $cacheRoot = Join-Path $scoopRoot 'cache'
    $cacheFiles = @(Get-ChildItem -LiteralPath $cacheRoot -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "$appName*" } |
        Sort-Object LastWriteTimeUtc -Descending)
    if ($cacheFiles.Count -eq 0) {
        throw 'Scoop cache contains no downloaded Hermes Desktop Light archive'
    }
    $cacheFile = $cacheFiles[0]
    $cacheHash = (Get-FileHash -LiteralPath $cacheFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($cacheHash -ne $ExpectedHash) {
        throw "Scoop cache archive hash $cacheHash does not match published hash $ExpectedHash"
    }

    $appRoot = Join-Path $scoopRoot "apps\$appName"
    $currentPath = Join-Path $appRoot 'current'
    if (!(Test-Path -LiteralPath $currentPath)) {
        throw "Scoop current junction is missing: $currentPath"
    }
    $currentTarget = Resolve-LinkTarget -Path $currentPath
    $currentVersion = Split-Path -Leaf $currentTarget
    $prefix = (Invoke-CapturedScoop -Name 'scoop-prefix' -Arguments @('prefix', $appName)).Trim()
    $prefixResolved = Resolve-LinkTarget -Path $prefix
    if ($prefixResolved -ne $currentTarget) {
        throw "scoop prefix target $prefixResolved does not equal current target $currentTarget"
    }
    if ($currentVersion -ne $manifestVersion) {
        throw "Scoop current target version was $currentVersion, expected public manifest version $manifestVersion"
    }
    $installedManifest = $null
    try {
        $installedManifestText = Invoke-CapturedScoop -Name 'scoop-cat' -Arguments @('cat', "$alias/$appName")
        $installedManifest = $installedManifestText | ConvertFrom-Json
    } catch {
        $installedManifestPath = Join-Path $currentTarget 'manifest.json'
        if (!(Test-Path -LiteralPath $installedManifestPath)) {
            throw 'Neither scoop cat nor the installed app manifest.json provided the installed manifest'
        }
        $installedManifestText = Get-Content -LiteralPath $installedManifestPath -Raw
        $installedManifest = $installedManifestText | ConvertFrom-Json
    }
    $scoopOutput = $installOutput + "`n" + $infoOutput + "`n" + $bucketManifestText + "`n" + $installedManifestText
    $urlObserved = @($ExpectedUrl, $ExpectedUrl.Replace('%2F', '/')) |
        Where-Object { $scoopOutput.Contains($_) } |
        Select-Object -First 1
    if (!$urlObserved) {
        throw 'Scoop manifest output did not identify the expected published release URL'
    }
    $installedShortcutEntries = @($installedManifest.shortcuts)
    if ($installedShortcutEntries.Count -eq 0 -or [string]::IsNullOrWhiteSpace([string]$installedShortcutEntries[0][0])) {
        throw 'Installed manifest has no shortcut executable entry'
    }
    $installedExecutableName = [string]$installedShortcutEntries[0][0]
    if ($installedExecutableName -ne $publicExecutableName) {
        throw "Installed manifest executable $installedExecutableName differs from public manifest executable $publicExecutableName"
    }
    $evidence.expected['executable'] = $installedExecutableName
    $exePath = Join-Path $currentTarget $installedExecutableName
    if (!(Test-Path -LiteralPath $exePath -PathType Leaf)) {
        throw "Installed executable from manifest is missing: $exePath"
    }

    $shortcutPath = Join-Path ([Environment]::GetFolderPath('StartMenu')) "Programs\Scoop Apps\$expectedShortcutName"
    if (!(Test-Path -LiteralPath $shortcutPath -PathType Leaf)) {
        throw "Scoop Start-menu shortcut is missing: $shortcutPath"
    }
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcutTargetRaw = [Environment]::ExpandEnvironmentVariables([string]$shortcut.TargetPath)
    $shortcutTargetDirectory = Split-Path -Parent $shortcutTargetRaw
    $shortcutTargetName = Split-Path -Leaf $shortcutTargetRaw
    $shortcutTarget = Join-Path (Resolve-LinkTarget -Path $shortcutTargetDirectory) $shortcutTargetName
    $expectedExePath = (Get-Item -LiteralPath $exePath -Force).FullName
    if ($shortcutTarget -ne $expectedExePath) {
        throw "Shortcut target $shortcutTarget does not match installed executable $expectedExePath"
    }

    $binaries = @(Get-ChildItem -LiteralPath $currentTarget -File -Recurse -Force |
        Where-Object { $_.Extension.ToLowerInvariant() -in @('.exe', '.dll', '.node') } |
        Sort-Object FullName)
    $authenticode = @(
        foreach ($file in $binaries) {
            try {
                $signature = Get-AuthenticodeSignature -LiteralPath $file.FullName
                [ordered]@{
                    path = [IO.Path]::GetRelativePath($currentTarget, $file.FullName)
                    status = [string]$signature.Status
                    signer = if ($signature.SignerCertificate) { [string]$signature.SignerCertificate.Subject } else { $null }
                    thumbprint = if ($signature.SignerCertificate) { [string]$signature.SignerCertificate.Thumbprint } else { $null }
                }
            } catch {
                [ordered]@{
                    path = [IO.Path]::GetRelativePath($currentTarget, $file.FullName)
                    status = 'Error'
                    signer = $null
                    thumbprint = $null
                    error = $_.Exception.Message
                }
            }
        }
    )
    Write-EvidenceJson -Path (Join-Path $OutputDirectory 'authenticode.json') -Value ([ordered]@{
        schema = 1
        generatedBy = 'Get-AuthenticodeSignature'
        files = $authenticode
        statusCounts = @($authenticode | Group-Object { [string]$_['status'] } | ForEach-Object { [ordered]@{ status = $_.Name; count = $_.Count } })
    })

    $gatewayHome = Join-Path $env:RUNNER_TEMP 'hermes-scoop-install-gateway-home'
    $hermesHome = Join-Path $env:RUNNER_TEMP 'hermes-scoop-install-hermes-home'
    $userData = Join-Path $env:RUNNER_TEMP 'hermes-scoop-install-user-data'
    $gatewayLog = Join-Path $env:RUNNER_TEMP 'hermes-scoop-install-gateway.log'
    $gatewayErrorLog = Join-Path $env:RUNNER_TEMP 'hermes-scoop-install-gateway-error.log'
    New-Item -ItemType Directory -Force -Path $gatewayHome, $hermesHome, $userData | Out-Null
    $secretBytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Fill($secretBytes)
    $secret = [Convert]::ToBase64String($secretBytes)
    Write-Output "::add-mask::$secret"
    $wrongSecret = "$secret-wrong"
    $gatewayPort = Get-AvailableLoopbackPort -Minimum 22000 -Maximum 32000
    # Keep the CDP port below Windows' default dynamic allocation range (49152+).
    $cdpPort = Get-AvailableLoopbackPort -Minimum 43000 -Maximum 49152
    $python = (Get-Command python -ErrorAction Stop).Source
    $env:HERMES_DASHBOARD_SESSION_TOKEN = $secret
    $env:HERMES_DESKTOP = '1'
    foreach ($name in @('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'XAI_API_KEY', 'GEMINI_API_KEY', 'HF_TOKEN', 'HUGGINGFACE_TOKEN')) {
        Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
    }
    $env:HERMES_HOME = $gatewayHome
    $gatewayProcess = Start-Process -FilePath $python -ArgumentList @('-m', 'hermes_cli.main', 'serve', '--host', '127.0.0.1', "--port=$gatewayPort", '--skip-build') -WorkingDirectory $UpstreamDirectory -RedirectStandardOutput $gatewayLog -RedirectStandardError $gatewayErrorLog -PassThru -WindowStyle Hidden
    Wait-Http -Uri "http://127.0.0.1:$gatewayPort/api/status"
    $env:HERMES_HOME = $hermesHome
    $env:HERMES_DESKTOP_USER_DATA_DIR = $userData
    $savedPath = $env:PATH
    try {
        $env:PATH = "$currentTarget;$env:SystemRoot\System32;$env:SystemRoot"
        $appProcess = Start-Process -FilePath $exePath -ArgumentList @("--remote-debugging-port=$cdpPort") -WorkingDirectory $currentTarget -PassThru -WindowStyle Hidden
    } finally {
        $env:PATH = $savedPath
    }
    $launchResultPath = Join-Path $OutputDirectory 'launch-evidence.json'
    $acceptanceJs = Join-Path $BucketRoot 'scripts/accept-hermes-desktop-light.cjs'
    & node $acceptanceJs --phase before --cdp-port $cdpPort --app-root $currentTarget --gateway-url "http://127.0.0.1:$gatewayPort" --secret $secret --wrong-secret $wrongSecret --result $launchResultPath
    if ($LASTEXITCODE -ne 0) {
        throw "Existing Electron acceptance driver failed with exit code $LASTEXITCODE"
    }
    $launch = Get-Content -LiteralPath $launchResultPath -Raw | ConvertFrom-Json
    if ($launch.status -ne 'passed' -or $launch.gateway.authenticated -ne $true -or $launch.updater.check.reason -ne 'bundled-not-appinstaller') {
        throw 'Installed app launch evidence did not prove gateway authentication and bundled-not-appinstaller external updater behavior'
    }

    $evidence.install = [ordered]@{
        version = $currentVersion
        prefix = $prefixResolved
        currentPath = $currentPath
        currentTarget = $currentTarget
        executable = $expectedExePath
        shortcut = $shortcutPath
        shortcutTarget = $shortcutTarget
        shortcutTargetRaw = $shortcutTargetRaw
        manifestHash = $manifestHash
        cacheFile = $cacheFile.FullName
        cacheHash = $cacheHash
        manifestContainsExpectedUrl = [bool]$urlObserved
        hashVerifiedFromCache = $cacheHash -eq $ExpectedHash
    }
    $evidence.authenticode = Get-Content -LiteralPath (Join-Path $OutputDirectory 'authenticode.json') -Raw | ConvertFrom-Json
    $evidence.launch = $launch
    $evidence.status = 'passed'
    Write-EvidenceJson -Path (Join-Path $OutputDirectory 'scoop-install-evidence.json') -Value $evidence

    $rows = @(
        '| File | Authenticode status | Signer |',
        '| --- | --- | --- |'
    )
    foreach ($item in $authenticode) {
        $signer = if ($item.signer) { ([string]$item.signer).Replace('|', '\|') } else { 'Not signed' }
        $rows += "| $($item.path.Replace('|', '\|')) | $($item.status) | $signer |"
    }
    Add-Summary @"
## Hermes Desktop Light public Scoop install

- Status: **passed**
- Bucket: `$alias` from `https://github.com/$repo`
- Version: `$currentVersion`
- Prefix: `$prefixResolved`
- `current` target: `$currentTarget`
- Executable: `$expectedExePath`
- Start-menu shortcut target: `$shortcutTarget`
- Published URL/hash: `$manifestUrl` / `$manifestHash`
- Scoop cache SHA256: `$cacheHash`
- GitHub-hosted `windows-latest` runner evidence is **not** a guarantee for a clean general Windows installation.

### Authenticode

$($rows -join "`n")
"@
} catch {
    $evidence.error = $_.Exception.Message
    Write-EvidenceJson -Path (Join-Path $OutputDirectory 'scoop-install-evidence.json') -Value $evidence
    Add-Summary @"
## Hermes Desktop Light public Scoop install

- Status: **failed**
- GitHub-hosted `windows-latest` runner evidence is **not** a guarantee for a clean general Windows installation.
- Error: $($_.Exception.Message)
"@
    throw
} finally {
    Stop-VerificationProcesses
    if ($secret) {
        Remove-Item Env:HERMES_DASHBOARD_SESSION_TOKEN -ErrorAction SilentlyContinue
    }
}
