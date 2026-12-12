"""Build the pinned official Ren'Py WASM runtime with atomic offline delivery."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile
from PIL import Image
from tools.story_model import ROOT
from tools.build import sdk as sdk_tools

WEB_SHA256 = '954db897e65f51ea63cb2fb7b203d02be0447f4e22069514020bbe6c6691fdfc'
WEB_VERSION = '8.5.3'
TEMPLATES = Path(__file__).with_name('pwa')

def ensure_web(sdk: Path, runtime: Path) -> Path:
    archive = runtime / f'renpy-{WEB_VERSION}-web.zip'
    if not sdk_tools.archive_is_valid(archive, WEB_SHA256):
        sdk_tools._download_atomic(f'https://www.renpy.org/dl/{WEB_VERSION}/{archive.name}', archive, WEB_SHA256)
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        if len(names) != len(set(names)) or any('..' in Path(name).parts or not name.startswith('web/') for name in names):
            raise ValueError('Unsafe official web archive')
        with tempfile.TemporaryDirectory(prefix='web-extract-', dir=runtime) as temp:
            bundle.extractall(temp)
            candidate = Path(temp) / 'web'
            for name in ('renpy.wasm', 'renpy.js', 'renpy.data', 'index.html', 'renpy-pre.js'):
                if not (candidate / name).is_file(): raise ValueError(f'Incomplete web SDK: {name}')
            shutil.copytree(candidate, sdk / 'web', dirs_exist_ok=True)
    return sdk / 'web'

def add_pwa(destination: Path, version: str) -> dict:
    html_path = destination / 'index.html'
    html = html_path.read_text(encoding='utf-8')
    html = html.replace('<html lang="en-us">', '<html lang="zh-CN">')
    html = html.replace('content="#000"', 'content="#112b36"')
    html = html.replace('Import Saves', '导入存档').replace('Export Saves', '导出存档').replace('Download Log', '下载日志')
    # Replace only the official registration block. The engine scripts and APIs stay intact.
    registration = re.compile(r'      // Register the service worker\..*?(?=  </script>)', re.DOTALL)
    if len(registration.findall(html)) != 1: raise ValueError('Official HTML registration layout changed')
    html = registration.sub('', html)
    controls = '''<aside id="pwaControls" aria-label="离线与安装">
      <span id="offlineStatus" role="status">正在保存完整离线内容…</span>
      <span id="offlineProgress" aria-live="polite"></span>
      <button id="retryOffline" hidden>重试下载</button>
      <button id="installPwa" hidden>安装到设备</button>
      <form id="historySearchControls" hidden>
        <label for="historyQuery">搜索已读文字</label>
        <input id="historyQuery" type="search" maxlength="80" placeholder="输入关键词" autocomplete="off">
        <button id="historyQueryClear" type="button">清除关键词</button>
        <span id="historySearchStatus" role="status"></span>
      </form>
    </aside>
    <p id="orientationHint" role="status">请横屏阅读，画面与文字会更清晰</p>
    <style>
      #statusDiv, #inputDiv {
        box-sizing: border-box;
        width: min(100%, max(50%, 360px));
        min-width: 0;
        overflow-wrap: anywhere;
      }
      #inputDiv input {
        box-sizing: border-box;
        max-width: 100%;
      }
    </style>
    <style>
      #pwaControls {
        position: fixed;
        right: max(8px, env(safe-area-inset-right));
        top: max(8px, env(safe-area-inset-top));
        z-index: 30;
        font: 12px sans-serif;
        color: #d9eff4;
        background: #112b36dd;
        padding: 6px 9px;
        border-radius: 6px;
        max-width: 70vw;
        max-height: calc(100% - 28px);
        max-height: calc(100dvh - max(8px, env(safe-area-inset-top)) - max(8px, env(safe-area-inset-bottom)) - 12px);
        overflow-y: auto;
        overscroll-behavior: contain;
        overflow-wrap: anywhere;
      }
      #offlineProgress { display: block; margin-top: 3px; }
      #pwaControls button {
        color: #fff;
        background: #234552;
        border: 1px solid #91d4e0;
        border-radius: 4px;
        cursor: pointer;
        padding: 6px 8px;
      }
      #retryOffline, #installPwa { margin: 6px 4px 0 0; }
      #pwaControls :focus-visible { outline: 2px solid #91d4e0; outline-offset: 2px; }
      #orientationHint { display: none; }
      @media (max-width: 760px) and (orientation: portrait) {
        #orientationHint {
          display: block; position: fixed; bottom: 24px; left: 16px; right: 16px;
          margin: 0; text-align: center; z-index: 30; font: 14px sans-serif; color: #d9eff4;
          pointer-events: none;
        }
      }
      #historySearchControls[hidden] { display: none; }
      #historySearchControls {
        display: grid; grid-template-columns: minmax(0, 1fr) auto;
        align-items: center; gap: 6px; margin-top: 8px; max-width: 280px;
      }
      #historySearchControls label, #historySearchStatus { grid-column: 1 / -1; }
      #historySearchStatus:empty { display: none; }
      #historyQuery {
        box-sizing: border-box; min-width: 0; width: 100%; font: 16px sans-serif;
        color: #e3edf1; background: #142d3c; border: 1px solid #91d4e0;
        border-radius: 4px; padding: 8px;
      }
      #historyQueryClear { min-height: 36px; }
      @media (pointer: coarse) { #pwaControls button, #historyQuery { min-height: 44px; } }
    </style>
    <style>@font-face{font-family:RainInterface;src:url("./ui-font.woff2") format("woff2");font-display:swap}#pwaControls,#historyQuery,#historyQueryClear{font-family:RainInterface,sans-serif}</style>
    <script src="pwa-client.js" defer></script>'''
    html_path.write_text(html.replace('</body>', controls + '\n</body>'), encoding='utf-8', newline='\n')
    shutil.copy2(TEMPLATES / 'client.js', destination / 'pwa-client.js')
    shutil.copy2(TEMPLATES / 'ui-font.woff2', destination / 'ui-font.woff2')
    manifest_path = destination / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    manifest.update({'id':'./', 'name':'雨停之前', 'short_name':'雨停之前', 'lang':'zh-CN',
        'description':'六章离线中文视觉小说；17句配音、两个结局与鉴赏室。',
        'start_url':'./index.html', 'scope':'./', 'display':'standalone',
        'background_color':'#112b36', 'theme_color':'#112b36', 'orientation':'landscape', 'version':version})
    manifest.pop('display_override', None)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    # Symbols are developer debugging data and not needed for gameplay or offline caching.
    (destination / 'index.html.symbols').unlink(missing_ok=True)
    (destination / 'pwa_catalog.json').unlink(missing_ok=True)
    (destination / '.nojekyll').touch()
    # Retain the native "download for offline" API: the catalog is already cached
    # as part of this complete build, so Ren'Py's loadCache sees equal versions.
    native_catalog = {'version':version, 'files':[path.relative_to(destination).as_posix()
        for path in sorted(destination.rglob('*')) if path.is_file() and path.name != 'service-worker.js']}
    (destination / 'pwa_catalog.json').write_text(json.dumps(native_catalog)+'\n', encoding='utf-8')
    files = []
    for path in sorted(destination.rglob('*')):
        if not path.is_file() or path.name == 'service-worker.js': continue
        raw = path.read_bytes()
        if len(raw) >= 50_000_000: raise ValueError(f'Web file exceeds 50 MB cache budget: {path.name}')
        files.append({'path':path.relative_to(destination).as_posix(), 'bytes':len(raw), 'sha256':hashlib.sha256(raw).hexdigest()})
    revision = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:24]
    catalog = {'revision':revision, 'version':version, 'files':files}
    sw = (TEMPLATES / 'service-worker.js').read_text().replace('/* BUILD_CONFIG */', json.dumps(catalog, ensure_ascii=False))
    (destination / 'service-worker.js').write_text(sw, encoding='utf-8')
    return catalog

def stage_project(destination: Path) -> None:
    """Keep Ren'Py dump/compile and local persistent writes away from authors."""
    shutil.copytree(ROOT / 'game', destination / 'game', ignore=shutil.ignore_patterns('saves'))
    for name in ('old-game', 'licenses'):
        if (ROOT / name).is_dir(): shutil.copytree(ROOT / name, destination / name)
    for name in ('PLAYER_README.txt', 'CREDITS.md', 'LICENSE', 'VERSION', 'progressive_download.txt'):
        if (ROOT / name).is_file(): shutil.copy2(ROOT / name, destination / name)
    # Reuse the authored icon/background without modifying the source project.
    with Image.open(ROOT / 'game/gui/window_icon.png') as icon:
        icon.convert('RGBA').resize((512,512), Image.Resampling.LANCZOS).save(destination / 'web-icon.png')
    assets = json.loads((ROOT / 'game/data/asset_manifest.json').read_text())['assets']
    background = next(asset for asset in assets if asset['id'] == 'station')
    # The loading image is included both in the wrapper and official game.zip.
    # A bounded preview avoids duplicating a full 1080p scene twice on download.
    source = ROOT / 'game' / background['file']
    with Image.open(source) as image:
        if image.width <= 640 and image.height <= 360:
            shutil.copy2(source, destination / 'web-presplash.png')
        else:
            image = image.convert('RGB')
            image.thumbnail((640, 360), Image.Resampling.LANCZOS)
            image.save(destination / 'web-presplash.png', optimize=True)

def validate_web_runtime(destination: Path) -> dict:
    """The launcher can exit zero after an interrupted archive writer."""
    for name in ('index.html', 'manifest.json', 'renpy.wasm', 'renpy.js', 'renpy.data', 'game.zip'):
        file = destination / name
        if not file.is_file() or not file.stat().st_size:
            raise ValueError(f'Incomplete official web build: {name}')
    if (destination / 'renpy.wasm').read_bytes()[:4] != b'\x00asm':
        raise ValueError('Invalid official web WASM header')
    try:
        with zipfile.ZipFile(destination / 'game.zip') as archive:
            names = archive.namelist()
            if not names or len(names) != len(set(names)):
                raise ValueError('Empty or duplicate official game ZIP entries')
            if any(name.startswith('/') or '..' in Path(name).parts for name in names):
                raise ValueError('Unsafe official game ZIP path')
            corrupt = archive.testzip()
            if corrupt is not None:
                raise ValueError(f'Official game ZIP CRC mismatch: {corrupt}')
    except (zipfile.BadZipFile, EOFError, RuntimeError) as error:
        raise ValueError('Incomplete or corrupt official game ZIP') from error
    return {'game_zip_entries': len(names), 'game_zip_sha256': sdk_tools._sha256_file(destination / 'game.zip'),
            'game_zip_crc': 'passed'}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, default=ROOT / '.runtime/renpy-8.5.3-sdk')
    parser.add_argument('--destination', type=Path, default=ROOT / 'dist/web')
    args = parser.parse_args()
    sdk, destination = args.sdk.resolve(), args.destination.resolve()
    if not destination.is_relative_to(ROOT / 'dist') or destination == ROOT / 'dist':
        raise SystemExit('Web output must be a child of this project dist directory')
    runtime = ROOT / '.runtime'; runtime.mkdir(exist_ok=True)
    if not sdk_tools.sdk_is_usable(sdk): raise SystemExit('Run python -m tools.build.sdk first')
    ensure_web(sdk, runtime)
    interpreter = sdk / 'lib' / ('py3-windows-x86_64/python.exe' if os.name == 'nt' else 'py3-linux-x86_64/python')
    version = (ROOT/'VERSION').read_text().strip()
    archive_path = ROOT / 'dist' / f'BeforeTheRainStops-{version}-web.zip'
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='rain-web-stage-') as temp, tempfile.TemporaryDirectory(prefix='.rain-web-build-', dir=destination.parent) as output:
        project = Path(temp) / 'project'
        candidate = Path(output) / 'web'
        stage_project(project)
        environment = {**os.environ, 'RENPY_PATH_TO_SAVES': str(Path(temp) / 'user-saves')}
        subprocess.run([str(interpreter), str(sdk/'renpy.py'), str(sdk/'launcher'), 'web_build', str(project), '--destination', str(candidate)], check=True, env=environment)
        # A fresh output also prevents a failed command from reusing yesterday's ZIP.
        runtime_evidence = validate_web_runtime(candidate)
        catalog = add_pwa(candidate, version)
        completed_zip = Path(output) / 'delivery.zip'
        with zipfile.ZipFile(completed_zip, 'w', zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(candidate.rglob('*')):
                if path.is_file(): archive.write(path, path.relative_to(candidate).as_posix())
        with zipfile.ZipFile(completed_zip) as archive:
            if archive.testzip() is not None: raise ValueError('Final PWA ZIP failed CRC validation')
        backup = Path(output) / 'previous-web'
        if destination.exists(): os.replace(destination, backup)
        try:
            os.replace(candidate, destination)
            os.replace(completed_zip, archive_path)
        except BaseException:
            if destination.exists(): shutil.rmtree(destination)
            if backup.exists(): os.replace(backup, destination)
            raise
    # The launcher's archive predates PWA customization and is never delivered.
    destination.with_suffix('.zip').unlink(missing_ok=True)
    report = {'status':'built', 'engine':'RenPy 8.5.3 official WASM', 'web_sdk_sha256':WEB_SHA256,
        'official_runtime_validation':runtime_evidence,
        'runtime_files':len(catalog['files']), 'offline_bytes':sum(file['bytes'] for file in catalog['files']),
        'revision':catalog['revision'], 'version':version, 'web_zip_sha256':sdk_tools._sha256_file(archive_path),
        'scope':'relative; supports /Rain/ and local test subpaths', 'browser_execution':'requires actual smoke test'}
    (ROOT/'reports').mkdir(exist_ok=True)
    (ROOT/'reports/web-build.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))

if __name__ == '__main__': main()
