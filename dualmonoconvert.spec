# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec — DualMonoConvert v1.2 — macOS

block_cipher = None

a = Analysis(
    ['dualmonoconvert.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'numpy',
        'numpy.core._multiarray_umath',
        'numpy.core._multiarray_tests',
        'soundfile',
        'pydub',
        'audioop',
        'PyQt6',
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'cffi',
        '_cffi_backend',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DualMonoConvert',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=True,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='DualMonoConvert',
)

app = BUNDLE(
    coll,
    name='DualMonoConvert.app',
    icon=None,
    bundle_identifier='com.dualmonoconvert.app',
    info_plist={
        'CFBundleName': 'DualMonoConvert',
        'CFBundleDisplayName': 'DualMonoConvert',
        'CFBundleVersion': '1.2.0',
        'CFBundleShortVersionString': '1.2',
        'CFBundleInfoDictionaryVersion': '6.0',
        'CFBundlePackageType': 'APPL',
        'NSHighResolutionCapable': True,
        'NSRequiresAquaSystemAppearance': False,
        'NSMicrophoneUsageDescription': 'DualMonoConvert does not use the microphone.',
        'CFBundleDocumentTypes': [
            {
                'CFBundleTypeName': 'Audio File',
                'CFBundleTypeRole': 'Viewer',
                'LSItemContentTypes': [
                    'public.audio',
                    'com.microsoft.waveform-audio',
                    'public.aiff-audio',
                    'public.mp3',
                ],
            }
        ],
    },
)
