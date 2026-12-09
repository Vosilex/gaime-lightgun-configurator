# Run as Administrator. PC-side only - nothing is written to the lightgun.
# The GAIME v1 reports a different USB serial number on every plug-in, so Windows gives it new
# device IDs each time and HidHide's hide list stops matching. This tells Windows to ignore the
# serial for VID 2E2C / PID 0631, so the device ID depends only on the USB port (stable per port).
# Undo: tools\undo-ignore-serial.ps1 (or: Remove-ItemProperty -Path $key -Name IgnoreHWSerNum2E2C0631)
$key = "HKLM:\SYSTEM\CurrentControlSet\Control\UsbFlags"
New-ItemProperty -Path $key -Name "IgnoreHWSerNum2E2C0631" -PropertyType Binary -Value ([byte[]](1)) -Force | Out-Null
Get-ItemProperty -Path $key -Name "IgnoreHWSerNum2E2C0631"
Write-Host "Done. Unplug the gun and plug it back into the same port."
