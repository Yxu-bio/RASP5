param(
    [Parameter(Mandatory=$true)][string]$SourceCheckout,
    [Parameter(Mandatory=$true)][string]$ToolchainBin,
    [string]$BuildDirectory = (Join-Path ([IO.Path]::GetTempPath()) ("rasp-bt-" + [guid]::NewGuid())),
    [string]$Destination = (Join-Path $PSScriptRoot "../engines/bayestraits")
)
$ErrorActionPreference = "Stop"
$commit = "20e40f395c000fb354672159c0bab1e276df72e9"
$source = (Resolve-Path -LiteralPath $SourceCheckout).Path
$gccDir = (Resolve-Path -LiteralPath $ToolchainBin).Path
$patch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "../docs/patches/bayestraits-5.0.2-binary-moves.patch")).Path
$dest = [IO.Path]::GetFullPath($Destination)
if (Test-Path -LiteralPath $BuildDirectory) { throw "Choose an unused build directory." }
$build = (New-Item -ItemType Directory -Path $BuildDirectory).FullName
$archive = Join-Path $build "source.zip"
git -C $source archive --format=zip -o $archive $commit src
if ($LASTEXITCODE) { throw "Could not read the pinned upstream source." }
Expand-Archive -LiteralPath $archive -DestinationPath $build
$savedPath = $env:PATH
$savedEpoch = $env:SOURCE_DATE_EPOCH
Push-Location -LiteralPath $build
try {
    # Own the patch root even when the caller builds inside another worktree.
    git -C $build init --quiet
    if ($LASTEXITCODE) { throw "Could not initialize an isolated patch root." }
    git -C $build apply --check $patch
    if ($LASTEXITCODE) { throw "Patch does not match the archived source." }
    git -C $build apply $patch
    if ($LASTEXITCODE) { throw "Could not apply the rate proposal patch." }
    $files = Get-ChildItem src/*.c | Sort-Object Name | ForEach-Object { "src/" + $_.Name }
    $env:PATH = "$gccDir;$env:PATH"
    $env:SOURCE_DATE_EPOCH = (git -C $source show -s --format=%ct $commit)
    $name = "BayesTraitsV5-mixed.exe"
    & (Join-Path $gccDir "gcc.exe") -std=gnu11 -O2 -w -DPUBLIC_BUILD -static -s '-Wl,--no-insert-timestamp' -o $name $files -lgsl -lgslcblas -lnlopt -lstdc++ -lwinpthread -lm
    if ($LASTEXITCODE) { throw "Build failed." }
    $banner = "" | & (Join-Path $build $name)
    if ($banner -notcontains "BayesTraits V5.0.2 (RASP binary proposals v1)") {
        throw "Output is not the patched BayesTraits build; the installed file has not been touched."
    }
    [IO.Directory]::CreateDirectory($dest) | Out-Null
    Copy-Item -LiteralPath $name -Destination (Join-Path $dest $name)
    Get-FileHash -LiteralPath (Join-Path $dest $name)
} finally {
    Pop-Location
    $env:PATH = $savedPath
    $env:SOURCE_DATE_EPOCH = $savedEpoch
}
