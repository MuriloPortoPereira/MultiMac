# -*- mode: python ; coding: utf-8 -*-

import os

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('assets', 'assets'),
    ],
    hiddenimports=[
        'wx',
        'wx.adv',
        'wx.lib.newevent',
        'wx.lib.agw.gradientbutton',
        'engine.config',
        'engine.logger',
        'engine.apple_catalog',
        'engine.installer_catalog',
        'engine.installer_index',
        'engine.downloader',
        'engine.installer_extractor',
        'engine.installer_scanner',
        'engine.build_engine',
        'engine.utils',
        'logic_drive',
        'logic_installer',
        'theme',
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
    name='MultiMac',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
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
    upx=False,
    upx_exclude=[],
    name='MultiMac',
)

app = BUNDLE(
    coll,
    name='MultiMac.app',
    icon='assets/icon.icns',
    bundle_identifier='com.multimac.app',
    info_plist={
        'CFBundleDisplayName': 'MultiMac',
        'CFBundleName': 'MultiMac',
        'CFBundleShortVersionString': '2.3.0',
        'CFBundleVersion': '2.3.0',
        'LSBackgroundOnly': False,
        'NSHighResolutionCapable': True,
        'NSRequiresAquaSystemAppearance': False,
        'NSDesktopFolderUsageDescription': (
            'MultiMac precisa acessar a pasta Mesa (Desktop) para salvar e organizar '
            'os instaladores oficiais do macOS em ~/Desktop/MultiMac.'
        ),
        'NSDownloadsFolderUsageDescription': (
            'MultiMac pode ler instaladores existentes na pasta Downloads caso você selecione essa pasta.'
        ),
        'NSRemovableVolumesUsageDescription': (
            'MultiMac precisa acessar volumes removíveis para criar pendrives inicializáveis do macOS.'
        ),
    },
)
