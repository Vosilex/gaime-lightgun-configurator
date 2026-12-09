# Run as Administrator. Undoes tools\ignore-serial.ps1: Windows again uses the gun's (changing) USB serial number.
$key = "HKLM:\SYSTEM\CurrentControlSet\Control\UsbFlags"
$name = "IgnoreHWSerNum2E2C0631"
if (Get-ItemProperty -Path $key -Name $name -ErrorAction SilentlyContinue) {
    Remove-ItemProperty -Path $key -Name $name
    Write-Host "Removed $name. Unplug the gun and plug it back in."
} else {
    Write-Host "$name is not set - nothing to undo."
}
