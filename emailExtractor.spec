# -*- mode: python ; coding: utf-8 -*-
# Build: pyinstaller emailExtractor.spec --distpath release --workpath release/work

a = Analysis(
    ['emailExtractor.py'],
    datas=[('email_extractor/assets', 'email_extractor/assets'),
           ('email_extractor/tlds.txt', 'email_extractor'),
           ('LICENSE', '.'), ('PRIVACY.md', '.'), ('ACCEPTABLE_USE.md', '.')],
    hiddenimports=['PySide6.QtSvg'],
    excludes=['tkinter', 'numpy', 'pandas', 'matplotlib', 'PIL', 'lxml', 'PyQt5', 'trio'],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='EmailExtractor',
          console=False, upx=False, icon='email_extractor/assets/icon.ico')
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='EmailExtractor')
