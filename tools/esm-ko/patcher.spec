# PyInstaller: one NVForeverKoreanPatcher.exe with package/ inside (build_package.py first).
a = Analysis(["patcher.py"], datas=[("package", "package")], excludes=["unittest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="NVForeverKoreanPatcher", console=False, upx=False)
