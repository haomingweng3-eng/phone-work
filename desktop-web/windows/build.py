"""Private Windows build. Only pass an approved, verified Zivora distribution."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
CSC = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
DEST = Path(os.environ["LOCALAPPDATA"]) / "PhoneWork/Windows"
# Microsoft.Web.WebView2 1.0.4402.50 from NuGet
SDK = "ce932a5fc2e49a050839434eec3d31f8ff0b7cb8e2ffcc79cb541b256f4b1f2b"


def build(src, manifest, sdk):
    if hashlib.sha256(sdk.read_bytes()).hexdigest() != SDK:
        raise ValueError("WebView2 package mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        paths = set()
        packaged = []
        for line in manifest.read_text(encoding="utf-8-sig").splitlines():
            item = line[68:]
            if (line[64:68] != "  ./" or not item or PurePosixPath(item).is_absolute()
                    or ".." in item.split("/") or ":" in item or "\\" in item or item.lower() in paths):
                raise ValueError("Unsafe path")
            paths.add(item.lower())
            data = (src / item).read_bytes()
            if hashlib.sha256(data).hexdigest() != line[:64]:
                raise ValueError("Static resource mismatch: " + item)
            # Only the pinned file viewer may release modal focus for split view.
            if item == "assets/chunk-html-preview-bridge-CML1_j4Y.js":
                for old,new in [
                    (b"g={modal:!0},t[0]=g):g=t[0];let _=re(g),y=oe(_.isTop);ae(!0);",
                     b"g={modal:innerWidth<840},t[0]=g):g=t[0];let _=re(g),y=oe(_.isTop);ae(g.modal);"),
                    (b"y.contain(e);let t=e=>{e.key===`Escape`", b"g.modal&&y.contain(e);let t=e=>{e.key===`Escape`"),
                ]:
                    if data.count(old) != 1:
                        raise ValueError("Unexpected file viewer version")
                    data = data.replace(old,new)
            if item == "orca-adapter.js":
                start = b"    async createAgent(args) {"
                if data.count(start) != 1:
                    raise ValueError("Unexpected roster version")
                data = data.replace(start, start + b"""
      // A restored onboarding request may run before any human interaction.
      // Resume one unambiguous matching partner without writing to the station.
      if (!navigator.userActivation.hasBeenActive) {
        const wanted = profile(args);
        const {bots} = await json('/api/bots');
        const matches = bots.filter(b => b.name === wanted.name &&
          b.shape === (wanted.shape || 'circle') &&
          b.color.toLowerCase() === (wanted.color || '#111111').toLowerCase() &&
          (b.instructions || '') === (wanted.instructions || ''));
        if (matches.length !== 1) throw Error('Please create a partner manually');
        const existing = matches[0];
        phonework.bots.set(existing.id, existing);
        const thread = {id:'thread-'+existing.id, bot_id:existing.id, kind:'bot',
          title:existing.name, activity:'idle', updated_at:existing.updated_at};
        return {agent:toAgent(thread.id,thread.title,thread,existing),transcript:[]};
      }""")
            if item == "orca-screen.js":
                for old, new in [
                    (b"view.press = { id: event.pointerId, start, x: event.clientX, y: event.clientY };",
                     b"""view.press = { id: event.pointerId, start, x: event.clientX, y: event.clientY, lastT: performance.now(), points: [] };
    });
    canvas.addEventListener('pointermove', event => {
      const press = view.press;
      if (press?.id !== event.pointerId || press.points.length >= 75) return;
      const now = performance.now();
      if (now - press.lastT < 16) return;
      const cur = point(view, event, true);
      if (!cur) return;
      press.points.push([cur.x, cur.y, Math.max(5, Math.min(120, Math.round(now - press.lastT)))]);
      press.lastT = now;"""),
                    (b"if (drag) return;",
                     b"if (drag) input(view, 'left_click_drag', { startX: press.start.x, startY: press.start.y, ...end, points: press.points });"),
                ]:
                    if data.count(old) != 1:
                        raise ValueError("Unexpected screen viewer version")
                    data = data.replace(old, new)
            packaged.append(hashlib.sha256(data).hexdigest()+line[64:])
            out = stage / "frontend" / item
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(data)
        if not {"index.html","phonework.js","orca-adapter.js","motion/license.open-bot-avatar"} <= paths:
            raise ValueError("Incomplete frontend")
        manifest = stage / "static.sha256"
        manifest.write_text("\n".join(packaged)+"\n", encoding="utf8")
        with zipfile.ZipFile(sdk) as bundle:
            for name in ("lib/net462/Microsoft.Web.WebView2.Core.dll",
                         "lib/net462/Microsoft.Web.WebView2.WinForms.dll",
                         "build/native/x64/WebView2Loader.dll","LICENSE.txt","NOTICE.txt"):
                (stage / Path(name).name).write_bytes(bundle.read(name))
        png = (HERE.parents[1] / "android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png").read_bytes()
        w,h = struct.unpack(">II",png[16:24])
        icon = stage / "app.ico"
        icon.write_bytes(struct.pack("<HHHBBBBHHII",0,1,1,w%256,h%256,0,0,1,32,len(png),22)+png)
        subprocess.run([str(CSC),"/nologo","/target:winexe","/platform:x64","/codepage:65001",
                        "/optimize+","/out:PhoneWork.exe","/win32icon:app.ico",
                        "/resource:"+str(HERE/"window.js")+",window.js","/win32manifest:"+str(HERE/"app.manifest"),
                        "/resource:"+str(manifest.resolve())+",static.sha256",
                        "/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll",
                        "/reference:Microsoft.Web.WebView2.Core.dll",
                        "/reference:Microsoft.Web.WebView2.WinForms.dll",str(HERE/"PhoneWork.cs")],
                       cwd=stage,check=True)
        shutil.copytree(stage,DEST,dirs_exist_ok=True)
        print(DEST / "PhoneWork.exe",len(paths),"verified files")


if __name__ == "__main__":
    build(*map(Path,sys.argv[1:]))
