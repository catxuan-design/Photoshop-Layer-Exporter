import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files
root=Path(SPECPATH)
datas=[('release.json', '.'), ('VERSION', '.'), ('assets/app.ico', 'assets'), ('assets', 'assets'), ('app/web', 'app/web')]
binaries=[]
hidden=['webview.platforms.edgechromium', 'webview.platforms.winforms', 'clr', 'folder_runtime']
d,b,h=collect_all('psd_tools'); datas+=d; binaries+=b; hidden+=h

a=Analysis(['launcher.pyw'], pathex=[str(root)] + [str(root/p) for p in []],
    datas=datas, binaries=binaries, hiddenimports=hidden, runtime_hooks=[str(root/'folder_hook.py')],
    excludes=['matplotlib', 'tkinterdnd2', 'tkinter', '_tkinter'], noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='app_runtime',console=False,
    icon='assets/app.ico',version=os.environ.get('WEBUI_BUILD_VERSION_FILE'),disable_windowed_traceback=False)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=True,name='app_runtime')
