# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

# vgamepad (ViGEm Xbox pad output) loads its ViGEmClient.dll from its own folder; the ViGEmBus installer is left out
vgamepad_dll = collect_data_files('vgamepad', includes=['win/vigem/client/x64/ViGEmClient.dll'])


a = Analysis(
    ['run_gaime.pyw'],
    pathex=[],
    binaries=[],
    datas=[('gaime/assets', 'gaime/assets')] + vgamepad_dll,
    hiddenimports=['usb1', 'vgamepad'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['cv2', 'pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='GaimeLightgun',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='gaime/assets/lightgun-config-icon-8bit.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='GaimeLightgun',
)
