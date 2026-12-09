$ErrorActionPreference = "Stop"

$mobileRoot = Split-Path -Parent $PSScriptRoot
$androidRoot = Join-Path $mobileRoot "android"
$manifestPath = Join-Path $androidRoot "app\src\main\AndroidManifest.xml"
$variablesPath = Join-Path $androidRoot "variables.gradle"

if (-not (Test-Path $manifestPath)) {
    throw "Android n'est pas encore initialisé. Lance d'abord : npx cap add android"
}

[xml]$manifest = Get-Content -Raw -Path $manifestPath
$androidNamespace = "http://schemas.android.com/apk/res/android"
$application = $manifest.SelectSingleNode("/manifest/application")
if ($null -eq $application) {
    throw "Balise <application> introuvable dans AndroidManifest.xml."
}
$application.SetAttribute("usesCleartextTraffic", $androidNamespace, "true")
$application.SetAttribute("allowBackup", $androidNamespace, "false")

# Namespace-aware lookup (XPath prefix is registered explicitly).
$ns = New-Object System.Xml.XmlNamespaceManager($manifest.NameTable)
$ns.AddNamespace("android", $androidNamespace)
$cameraPermission = $manifest.SelectSingleNode("/manifest/uses-permission[@android:name='android.permission.CAMERA']", $ns)
if ($null -eq $cameraPermission) {
    $permission = $manifest.CreateElement("uses-permission")
    $permission.SetAttribute("name", $androidNamespace, "android.permission.CAMERA")
    [void]$manifest.DocumentElement.PrependChild($permission)
}
$manifest.Save($manifestPath)

if (Test-Path $variablesPath) {
    $variables = Get-Content -Raw -Path $variablesPath
    if ($variables -match '(?m)^\s*minSdkVersion\s*=\s*\d+') {
        $variables = [regex]::Replace($variables, '(?m)^(\s*minSdkVersion\s*=\s*)\d+', '${1}26')
        [System.IO.File]::WriteAllText($variablesPath, $variables, [System.Text.UTF8Encoding]::new($false))
    }
}

Write-Host "Configuration Android V1 appliquee :" -ForegroundColor Green
Write-Host "- Trafic HTTP autorise pour le reseau local (ne pas exposer l'application sur un reseau public)."
Write-Host "- Permission camera declaree pour le scan QR."
Write-Host "- Sauvegarde Android des donnees privees desactivee pour eviter de restaurer un jeton sans sa cle Keystore."
Write-Host "- Android minSdk cible : 26 si le fichier variables.gradle est present."
