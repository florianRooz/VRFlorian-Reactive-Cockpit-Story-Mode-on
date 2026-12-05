param([ValidateSet('player','core','media','install-test','assemble-test')][string]$Mode='player')
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
function Resolve-Interpreter([string]$Exe, [bool]$ViaPy=$false) {
 try {
  $argsList=@('-c','import sys,json,ctypes; assert sys.version_info >= (3,10); print(sys.executable)')
  if($ViaPy){$argsList=@('-3')+$argsList}
  $result=& $Exe @argsList 2>$null
  if($LASTEXITCODE -eq 0 -and $result -and (Test-Path -LiteralPath ([string]$result).Trim() -PathType Leaf)){return ([string]$result).Trim()}
 } catch {}
 return $null
}
$pythonExe=$null
if($env:RC_PYTHON_EXE){
 $pythonExe=Resolve-Interpreter $env:RC_PYTHON_EXE
 if(!$pythonExe){throw 'The Python interpreter selected by the launcher is unavailable. Recheck Python in the launcher.'}
}else{
 $py=Get-Command py.exe -ErrorAction SilentlyContinue
 if($py){$pythonExe=Resolve-Interpreter $py.Source $true}
 if(!$pythonExe){$cmd=Get-Command python.exe -ErrorAction SilentlyContinue;if($cmd){$pythonExe=Resolve-Interpreter $cmd.Source}}
 if(!$pythonExe){
  foreach($dir in @((Join-Path $env:LOCALAPPDATA 'Programs\Python'),(Join-Path $env:LOCALAPPDATA 'Python'))){
   foreach($file in @(Get-ChildItem $dir -Filter python.exe -Recurse -ErrorAction SilentlyContinue)){
    $pythonExe=Resolve-Interpreter $file.FullName;if($pythonExe){break}
   };if($pythonExe){break}
  }
 }
}
if(!$pythonExe){throw 'Python 3.10 or newer was not found. Open the launcher and use its Python setup.'}
Write-Host "Using Python: $pythonExe"
if($Mode -eq 'install-test' -or $Mode -eq 'assemble-test') {
 Add-Type -AssemblyName System.Windows.Forms
 $folder=New-Object System.Windows.Forms.FolderBrowserDialog
 if($Mode -eq 'install-test'){
  $folder.Description='Close Reactive Cockpit and Story Mode first. Select the existing Reactive Cockpit folder, or a new empty folder.'
 }else{
  $folder.Description='Select your COMPLETE story_assets folder, including Missions I, II, III and Living World.'
 }
 if($folder.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK){exit 0}
 $selected=$folder.SelectedPath
 if($Mode -eq 'install-test'){
  & $pythonExe (Join-Path $PSScriptRoot 'PRIVATE_TEST_TOOLS.py') install $selected
 }else{
  $save=New-Object System.Windows.Forms.SaveFileDialog
  $save.Filter='ZIP archives (*.zip)|*.zip';$save.FileName='VRFlorian_Reactive_Cockpit_V2.3.0_COMPLETE.zip'
  if($save.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK){exit 0}
  & $pythonExe (Join-Path $PSScriptRoot 'PRIVATE_TEST_TOOLS.py') assemble $selected $save.FileName
 }
 exit $LASTEXITCODE
}
if($Mode -eq 'media') { & $pythonExe (Join-Path $PSScriptRoot 'CHECK_MEDIA.py'); exit $LASTEXITCODE }
if($Mode -eq 'core') { & $pythonExe (Join-Path $PSScriptRoot 'reactive_cockpit.py') run; exit $LASTEXITCODE }
# Ordinary RC can run without story media when Story Mode is disabled.
$story=$false
$state=Join-Path $PSScriptRoot 'user_data\launcher_state.json'
if(Test-Path -LiteralPath $state){$story=[bool]((Get-Content -LiteralPath $state -Raw | ConvertFrom-Json).story_mode_enabled)}
if($story){
 & $pythonExe (Join-Path $PSScriptRoot 'CHECK_MEDIA.py') --active
 if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
}
Set-Location -LiteralPath (Join-Path $PSScriptRoot 'Story Platform')
& $pythonExe '.\platform.py' run
exit $LASTEXITCODE
