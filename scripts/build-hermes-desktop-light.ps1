$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = (Get-Location).Path
$source = Join-Path $root 'upstream'
$out = Join-Path $root 'output'
New-Item -ItemType Directory -Path $out | Out-Null
$commit = (git -C $source rev-parse HEAD).Trim()
if ($commit -notmatch '^[a-f0-9]{40}$' -or $env:SOURCE_REF -cne $commit) {
    throw 'Builder checkout is not the exact admitted upstream Desktop release commit'
}
if ($env:LICENSE_SHA256 -cnotmatch '^[a-f0-9]{64}$' -or
    $env:CONDITIONS_FINGERPRINT -cnotmatch '^[a-f0-9]{64}$') {
    throw 'Desktop-release admission digests are missing or malformed'
}
$channel = $env:UPSTREAM_CHANNEL
if ($channel -cnotin @('canary', 'stable')) {
    throw 'Desktop release channel is not an official Desktop channel'
}
# The Scoop version is derived from the official Desktop build tag without a bucket revision.
if ($channel -ceq 'canary' -and
    $env:PACKAGE_VERSION -notmatch '^v[0-9]+\.[0-9]+\.[0-9]+\+canary\.[0-9]{8}T[0-9]{6}Z$') {
    throw 'Canary Desktop release package identity is not an official canary tag'
}
if ($channel -ceq 'stable' -and
    $env:PACKAGE_VERSION -notmatch '^v[0-9]+\.[0-9]+\.[0-9]+-rc\.[1-9][0-9]*$') {
    throw 'Stable Desktop release package identity is not an official stable build tag'
}
$upstreamTag = $env:UPSTREAM_TAG
$upstreamSourceTag = $env:UPSTREAM_SOURCE_TAG
if ($channel -ceq 'canary') {
    if ($upstreamTag -notmatch '^(?:v[^+\s]+\+canary\.20\d{6}T\d{6}Z|canary\.20\d{6}T\d{6}Z-v\d+\.\d+\.\d+)$') {
        throw 'Desktop release source tag is not an official canary tag'
    }
    if ($upstreamSourceTag -cne $upstreamTag) {
        throw 'Canary Desktop build tag and source tag must be the same immutable tag'
    }
} else {
    if ($upstreamSourceTag -notmatch '^v\d+\.\d+\.\d+$') {
        throw 'Stable Desktop build needs an official release tag as its source tag'
    }
    if ($upstreamTag -cnotmatch "^rc\.[1-9][0-9]*-$([regex]::Escape($upstreamSourceTag))$") {
        throw 'Stable Desktop build tag is not the release claim of the admitted release tag'
    }
}
$claimTag = $env:UPSTREAM_CLAIM_TAG
$claimObject = $env:UPSTREAM_CLAIM_OBJECT
if ($channel -ceq 'stable') {
    if ($claimTag -cne $upstreamTag -or $claimObject -notmatch '^[a-f0-9]{40}$') {
        throw 'Stable Desktop build needs the release claim tag and its annotated tag object'
    }
    if ((git -C $source rev-parse "refs/tags/$claimTag").Trim() -cne $claimObject) {
        throw 'Stable Desktop release claim tag does not resolve to the admitted tag object'
    }
    # Upstream preparation refuses a stable build without the claim it was
    # published under; it also derives the reproducible build epoch from it.
    $env:RELEASE_CLAIM_TAG = $claimTag
    $env:RELEASE_CLAIM_OBJECT = $claimObject
}
$tagCommit = (git -C $source rev-parse "refs/tags/$upstreamSourceTag^{commit}").Trim()
if ($tagCommit -cne $commit) {
    throw 'Official Desktop release tag does not point to the admitted commit'
}
$desktopVersion = $env:DESKTOP_VERSION
if ($desktopVersion -notmatch '^\d+\.\d+\.\d+\.\d+$') {
    throw 'Official Desktop product version is malformed'
}
$bundleGraphDir = Join-Path $source 'apps/desktop/.hermes-bundle-graph'
if ($channel -ceq 'canary') {
    # Canary no longer builds Electron.  It extracts the official Light x64
    # MSIX from the immutable release tag archive and repacks Scoop's payload.
    if ($env:DESKTOP_ARTIFACT_SHA256 -cnotmatch '^[a-f0-9]{64}$') {
        throw 'Official Light MSIX digest is missing or malformed'
    }
    if ($env:DESKTOP_ARTIFACT_URL -notmatch '^https://hermes-assets\.nousresearch\.com/releases/tag/[A-Za-z0-9._%+-]+/HermesLight-[A-Za-z0-9._+-]+-win-x64\.msix$') {
        throw 'Official Light MSIX URL is not an immutable tag archive artifact'
    }
    $staging = Join-Path $root 'staging'
    New-Item -ItemType Directory -Path $staging | Out-Null
    $msixPath = Join-Path $staging 'official-light-win-x64.msix'
    Write-Host 'Downloading the official Hermes Desktop Light x64 MSIX'
    curl.exe --fail --location --silent --show-error --retry 3 --output $msixPath $env:DESKTOP_ARTIFACT_URL
    $msixHash = (Get-FileHash -LiteralPath $msixPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($msixHash -cne $env:DESKTOP_ARTIFACT_SHA256) {
        throw 'Official Light MSIX SHA256 does not match the admitted handoff'
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $extract = Join-Path $staging 'extract'
    [IO.Compression.ZipFile]::ExtractToDirectory($msixPath, $extract)
    $app = Join-Path $extract 'app'
    if (!(Test-Path -LiteralPath $app -PathType Container)) {
        throw 'Official Light MSIX has no app payload'
    }
    $pack = Join-Path $staging 'pack'
    Move-Item -LiteralPath $app -Destination $pack
    $stampPath = Join-Path $pack 'resources/install-stamp.json'
    $stampText = [IO.File]::ReadAllText($stampPath, [Text.UTF8Encoding]::new($false))
    $stamp = $stampText | ConvertFrom-Json
    if ($stamp.payload -cne 'light' -or $stamp.commit -cne $commit -or $stamp.tag -cne $upstreamSourceTag -or $stamp.updateMechanism -cne 'app-installer') {
        throw 'Official Light MSIX does not carry the admitted light/app-installer stamp'
    }
    # Scoop owns updates.  Normalize both the resource stamp and the compiled
    # stamp baked into the Electron main chunk so runtime and metadata agree.
    $updateOwner = [regex]::Matches($stampText, '"updateMechanism"\s*:\s*"app-installer"')
    if ($updateOwner.Count -ne 1) {
        throw 'Official Light MSIX stamp does not name app-installer exactly once'
    }
    $stampRewrite = $updateOwner[0].Value.Replace('"app-installer"', '"external"')
    $stampText = $stampText.Remove($updateOwner[0].Index, $updateOwner[0].Length).Insert($updateOwner[0].Index, $stampRewrite)
    [IO.File]::WriteAllText($stampPath, $stampText, [Text.UTF8Encoding]::new($false))
    $compiledLiteral = 'updateMechanism:"app-installer"'
    $compiledReplacement = 'updateMechanism:"external"' + (' ' * ($compiledLiteral.Length - 'updateMechanism:"external"'.Length))
    $chunkMatches = @()
    $distRoot = Join-Path $pack 'resources/app.asar.unpacked/dist'
    foreach ($file in Get-ChildItem -LiteralPath $distRoot -Recurse -File | Where-Object { $_.Extension -in '.mjs', '.js' }) {
        $text = [IO.File]::ReadAllText($file.FullName, [Text.UTF8Encoding]::new($false))
        if (!$text.Contains($compiledLiteral) -or !$text.Contains("tag:`"$upstreamSourceTag`"") -or !$text.Contains("commit:`"$commit`"")) {
            continue
        }
        $literalCount = [regex]::Matches($text, [regex]::Escape($compiledLiteral)).Count
        if ($literalCount -ne 1) {
            throw "Compiled install stamp occurs $literalCount times in $($file.Name)"
        }
        $chunkMatches += $file
        if ($chunkMatches.Count -gt 1) {
            throw 'Compiled install stamp occurs in more than one bundle chunk'
        }
        $rewritten = $text.Replace($compiledLiteral, $compiledReplacement)
        if ($rewritten.Length -ne $text.Length) {
            throw 'Compiled stamp rewrite changed the bundle chunk length'
        }
        [IO.File]::WriteAllText($file.FullName, $rewritten, [Text.UTF8Encoding]::new($false))
    }
    if ($chunkMatches.Count -ne 1) {
        throw 'Could not find exactly one compiled install stamp chunk'
    }
    $stamp = $stampText | ConvertFrom-Json
    if ($stamp.updateMechanism -cne 'external') {
        throw 'Normalized Light stamp is not Scoop-owned'
    }
    python "$source/scripts/bundles/desktop.py" --tag $upstreamSourceTag --variant light --prepare-only
    $prepared = Get-Content "$source/.build/desktop-job/prepared.json" -Raw | ConvertFrom-Json
} else {
    python "$source/scripts/bundles/desktop.py" --tag $upstreamSourceTag --variant light -- --dir
    $prepared = Get-Content "$source/.build/desktop-job/prepared.json" -Raw | ConvertFrom-Json
    $pack = Join-Path $source 'apps/desktop/release/win-unpacked'
    if (!(Test-Path -LiteralPath $pack)) { throw 'No unpacked Windows application was built' }
    $stamp = Get-Content "$pack/resources/install-stamp.json" -Raw | ConvertFrom-Json
    if ($stamp.payload -cne 'light' -or $stamp.commit -cne $commit -or $stamp.tag -cne $upstreamSourceTag -or $stamp.updateMechanism -cne 'external') {
        throw 'Wrong payload, provenance, tag, or update owner'
    }
}
if (Test-Path "$pack/resources/agent-payload") { throw 'Light unexpectedly contains a local agent' }
$bucket = Join-Path $root 'bucket'
& $prepared.node "$bucket/scripts/hermes-desktop-light-bundle-graph.mjs" $source $bundleGraphDir $pack
$repository = $env:GITHUB_REPOSITORY
$runUrl = "https://github.com/$env:GITHUB_REPOSITORY/actions/runs/$env:GITHUB_RUN_ID"
$bucketCommit = (git -C $bucket rev-parse HEAD).Trim()
$noticeMetadata = & python "$bucket/scripts/hermes-desktop-light-notices.py" `
    --source $source `
    --pack $pack `
    --source-ref $upstreamSourceTag `
    --commit $commit `
    --bucket-repository $repository `
    --bucket-commit $bucketCommit `
    --run-url $runUrl | ConvertFrom-Json
# The packaged Light executable is the official product identity for the
# admitted tag.  Resolve it from the exact source so a channel whose identity
# drifted fails here instead of publishing a manifest for a missing file.
$identityExe = [string](& $prepared.node -e "process.env.HERMES_DESKTOP_VARIANT='light';process.env.HERMES_BUILD_COMMIT='';process.env.HERMES_PAYLOAD_TAG=process.argv[2];process.stdout.write(String(require(process.argv[1]).windowsExecutableName))" (Join-Path $source 'apps/desktop/product-identity.cjs') $upstreamSourceTag).Trim()
$expectedExe = if ($channel -ceq 'canary') { 'hermes-light-canary.exe' } else { 'Hermes Light.exe' }
if ("$identityExe.exe" -cne $expectedExe) {
    throw "Desktop Light identity executable $identityExe.exe does not match the $channel channel contract $expectedExe"
}
$exeName = $expectedExe
$exe = Get-Item (Join-Path $pack $exeName)
if ($channel -ceq 'canary') {
    # The official MSIX is built and tested upstream; validate our repack delta
    # statically instead of launching Electron again.
    $smoke = 'static MSIX repack validation; no native launch'
    $nativeChecks = @{}
} else {
    # Use the exact managed Node admitted by upstream preparation.
    & $prepared.node "$root/bucket/scripts/smoke-hermes-desktop-light.cjs" $source $exe.FullName $out
    $smoke = 'two native launches; renderer loaded; localStorage retained'
    $nativeChecks = Get-Content "$out/native-checks.json" -Raw | ConvertFrom-Json
}
$name = "hermes-desktop-light-$($env:PACKAGE_VERSION)-windows-x64.zip"
Compress-Archive -Path "$pack/*" -DestinationPath "$out/$name" -CompressionLevel Optimal
$receipt = @{
    schema = 2
    upstream = 'NousResearch/hermes-agent'
    sourceRef = $env:SOURCE_REF
    commit = $commit
    desktopTag = $upstreamTag
    desktopSourceTag = $upstreamSourceTag
    desktopClaimTag = $claimTag
    desktopClaimObject = $claimObject
    upstreamChannel = $channel
    desktopVersion = $desktopVersion
    desktopFeedUrl = $env:DESKTOP_FEED_URL
    desktopFeedEtag = $env:DESKTOP_FEED_ETAG
    desktopFeedLastModified = $env:DESKTOP_FEED_LAST_MODIFIED
    desktopArtifactUrl = $env:DESKTOP_ARTIFACT_URL
    desktopArtifactSha256 = $env:DESKTOP_ARTIFACT_SHA256
    version = $env:PACKAGE_VERSION
    preview = $false
    development = $true
    channel = 'desktop-release'
    distribution = 'unofficial-light'
    artifact = $name
    sha256 = (Get-FileHash "$out/$name" -Algorithm SHA256).Hash.ToLowerInvariant()
    payload = $stamp.payload
    updateMechanism = $stamp.updateMechanism
    executable = $exe.Name
    smoke = $smoke
    nativeChecks = $nativeChecks
    notices = $noticeMetadata
    signing = 'unsigned unofficial build'
    licenseSha256 = $env:LICENSE_SHA256
    conditionsFingerprint = $env:CONDITIONS_FINGERPRINT
    bucketCommit = $bucketCommit
    run = $runUrl
}
$receipt | ConvertTo-Json -Depth 10 | Set-Content "$out/provenance.json" -Encoding utf8NoBOM
