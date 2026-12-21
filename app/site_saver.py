"""Full page saver: DOM + every loaded resource (css/js/img/fonts/media/shaders/wasm/json)."""
import os
import re
import json
import base64
import hashlib
import mimetypes
import threading
import urllib.request
from urllib.parse import urlparse, urljoin

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

COLLECT_JS = r"""
(function(live){
 const sv = window.__sv = {done:false,n:0,total:0,res:{},fail:[],html:'',src:''};
 (async()=>{
  const abs=(u)=>{try{return new URL(u,document.baseURI).href}catch(e){return null}};
  const urls=new Map();
  const add=(u,k)=>{ if(!u) return; u=abs(u); if(!u||!/^https?:/.test(u)) return; u=u.split('#')[0]; if(!urls.has(u)) urls.set(u,k||''); };
  performance.getEntriesByType('resource').forEach(e=>add(e.name,e.initiatorType));
  document.querySelectorAll('[src],[href],[poster],[data-src]').forEach(el=>{
    if(el.tagName==='A') return;
    for(const a of ['src','href','poster','data-src']){ const v=el.getAttribute(a); if(v) add(v,'tag'); }
  });
  document.querySelectorAll('[srcset]').forEach(el=>{
    el.getAttribute('srcset').split(',').forEach(p=>{ const u=p.trim().split(/\s+/)[0]; if(u) add(u,'tag'); });
  });
  sv.total=urls.size;
  const q=[...urls.entries()]; let i=0;
  async function worker(){
    while(i<q.length){
      const [u,k]=q[i++];
      try{
        const r=await fetch(u,{credentials:'include'});
        if(!r.ok) throw 0;
        const b=await r.blob();
        if(b.size>40e6) throw 0;
        const d=await new Promise((ok,no)=>{const f=new FileReader();f.onload=()=>ok(f.result);f.onerror=no;f.readAsDataURL(b);});
        sv.res[u]={k:k,t:b.type,b:d.substring(d.indexOf(',')+1)};
      }catch(e){ sv.fail.push([u,k]); }
      sv.n++;
    }
  }
  await Promise.all(Array.from({length:8},worker));
  try{ sv.src = await (await fetch(location.href,{credentials:'include'})).text(); }catch(e){}
  try{
    const c=document.documentElement.cloneNode(true);
    if(!live || !sv.src) c.querySelectorAll('script').forEach(s=>s.remove());
    c.querySelectorAll('[src],[href],[poster],[data-src]').forEach(el=>{
      if(el.tagName==='A') return;
      for(const a of ['src','href','poster','data-src']){
        const v=el.getAttribute(a);
        if(v && !/^(data:|javascript:|#|blob:|about:)/i.test(v)){ const x=abs(v); if(x) el.setAttribute(a,x); }
      }
    });
    c.querySelectorAll('[srcset]').forEach(el=>{
      el.setAttribute('srcset', el.getAttribute('srcset').split(',').map(p=>{
        const t=p.trim().split(/\s+/); if(t[0]) t[0]=abs(t[0])||t[0]; return t.join(' ');
      }).join(', '));
    });
    try{
      (document.adoptedStyleSheets||[]).forEach(s=>{
        let t=''; for(const r of s.cssRules) t+=r.cssText+'\n';
        const st=document.createElement('style'); st.textContent=t; (c.querySelector('head')||c).appendChild(st);
      });
    }catch(e){}
    sv.html='<!DOCTYPE html>\n'+c.outerHTML;
  }catch(e){}
  sv.done=true;
 })();
 return true;
})(%LIVE%)
"""

SHIM = r"""<script>(function(){const M=%MAP%,B=%BASE%;
function key(u){try{return new URL(u,B).href.split('#')[0]}catch(e){return null}}
function get(u){const e=M[key(u)];if(!e)return null;const s=atob(e[1]),a=new Uint8Array(s.length);for(let i=0;i<s.length;i++)a[i]=s.charCodeAt(i);return new Blob([a],{type:e[0]});}
const of=window.fetch;
window.fetch=function(i,o){const u=typeof i==='string'?i:(i&&i.url)||String(i);const b=get(u);
 if(b)return Promise.resolve(new Response(b,{status:200,headers:{'Content-Type':b.type}}));return of.apply(this,arguments);};
const oo=XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open=function(m,u){const b=get(String(u));if(b)arguments[1]=URL.createObjectURL(b);return oo.apply(this,arguments);};
})();</script>"""

SERVER_PY = r'''import http.server, socketserver, os, json, mimetypes, webbrowser, threading
os.chdir(os.path.dirname(os.path.abspath(__file__)))
HTML = %HTML%
FILES = %FILES%
MAP = %MAP%
OPEN = %OPEN%
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        raw = self.path
        path = raw.split('#')[0]
        rel = MAP.get(path) or MAP.get(path.split('?')[0])
        if not rel and FILES + '/' in path:
            rel = FILES + '/' + path.split(FILES + '/', 1)[1].split('?')[0]
        if not rel or not os.path.isfile(rel):
            rel = HTML
        with open(rel, 'rb') as f:
            data = f.read()
        ct = mimetypes.guess_type(rel)[0] or 'application/octet-stream'
        if rel.endswith('.wasm'): ct = 'application/wasm'
        self.send_response(200)
        self.send_header('Content-Type', ct)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *a): pass
socketserver.TCPServer.allow_reuse_address = True
with socketserver.ThreadingTCPServer(('127.0.0.1', 0), H) as s:
    url = 'http://127.0.0.1:%d' % s.server_address[1] + OPEN
    print('Serving', url)
    threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    s.serve_forever()
'''

EMBED_EXT = {".glsl", ".vert", ".frag", ".vs", ".fs", ".wgsl", ".json", ".wasm", ".bin", ".txt",
             ".obj", ".gltf", ".glb", ".hdr", ".ktx", ".ktx2", ".basis", ".mtl", ".fbx", ".lottie",
             ".atlas", ".xml", ".csv", ".data", ".dat", ".mp3", ".ogg", ".wav", ".woff", ".woff2"}
EMBED_LIMIT = 60 * 1024 * 1024


def _safe_name(url, mime):
    p = urlparse(url)
    base = os.path.basename(p.path) or "index"
    base = re.sub(r"[^\w.\-]", "_", base)[-60:]
    ext = os.path.splitext(base)[1]
    if not ext:
        ext = mimetypes.guess_extension((mime or "").split(";")[0].strip()) or ""
        base += ext
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    return f"{h}_{base}"


def _candidates(url, doc_url):
    """All textual forms of `url` that may appear in the document source."""
    out = {url}
    p = urlparse(url)
    d = urlparse(doc_url)
    out.add("//" + p.netloc + p.path + (("?" + p.query) if p.query else ""))
    if p.netloc == d.netloc:
        pq = p.path + (("?" + p.query) if p.query else "")
        out.add(pq)
        ddir = d.path.rsplit("/", 1)[0] + "/"
        if p.path.startswith(ddir):
            out.add(pq[len(ddir):])
            out.add("./" + pq[len(ddir):])
    res = set()
    for c in out:
        res.add(c)
        res.add(c.replace("&", "&amp;"))
    return res


class SiteSaver(QObject):
    finished = pyqtSignal(str)
    _bg_done = pyqtSignal()

    def __init__(self, page, path, live=True, parent=None):
        super().__init__(parent)
        self.page = page
        self.path = path
        self.live = live
        self.doc_url = page.url().toString()
        self.res = {}      # url -> dict(k,t,data(bytes))
        self.html = ""
        self.src = ""
        self.fail = []
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._bg_done.connect(self._finalize)
        self._keys = []

    def start(self):
        self.page.runJavaScript(COLLECT_JS.replace("%LIVE%", "true" if self.live else "false"))
        self._timer.start(400)

    def _poll(self):
        self.page.runJavaScript(
            "window.__sv ? [window.__sv.done, window.__sv.n, window.__sv.total] : null", self._on_poll
        )

    def _on_poll(self, st):
        if not st:
            return
        if st[0]:
            self._timer.stop()
            self.page.runJavaScript("Object.keys(window.__sv.res)", self._on_keys)

    def _on_keys(self, keys):
        self._keys = list(keys or [])
        self._pull_next()

    def _pull_next(self):
        if not self._keys:
            self.page.runJavaScript("JSON.stringify(window.__sv.fail)", self._on_fail)
            return
        k = self._keys.pop()
        self.page.runJavaScript(f"window.__sv.res[{json.dumps(k)}]", lambda r, k=k: self._got(k, r))

    def _got(self, k, r):
        if r:
            try:
                self.res[k] = {"k": r.get("k", ""), "t": r.get("t", ""), "data": base64.b64decode(r.get("b", ""))}
            except Exception:
                pass
        self._pull_next()

    def _on_fail(self, fl):
        try:
            self.fail = json.loads(fl or "[]")
        except Exception:
            self.fail = []
        self.page.runJavaScript("window.__sv.html", self._on_html)

    def _on_html(self, h):
        self.html = h or ""
        self.page.runJavaScript("window.__sv.src", self._on_src)

    def _on_src(self, s):
        self.src = s or ""
        self.page.runJavaScript("delete window.__sv; true")
        threading.Thread(target=self._bg_fetch, daemon=True).start()

    def _bg_fetch(self):
        for u, k in self.fail:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Referer": self.doc_url})
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = r.read(40 * 1024 * 1024)
                    self.res[u] = {"k": k, "t": r.headers.get_content_type() or "", "data": data}
            except Exception:
                pass
        self._bg_done.emit()

    def _finalize(self):
        try:
            self.finished.emit(self._write())
        except Exception as e:
            self.finished.emit(f"Ошибка сохранения: {e}")

    def _write(self):
        root, _ = os.path.splitext(self.path)
        files_dir = root + "_files"
        files_name = os.path.basename(files_dir)
        os.makedirs(files_dir, exist_ok=True)

        names = {u: _safe_name(u, r["t"]) for u, r in self.res.items()}

        def rewrite_css(text, css_url):
            def repl_url(m):
                q, raw = m.group(1), m.group(2).strip()
                if raw.startswith(("data:", "#")):
                    return m.group(0)
                a = urljoin(css_url, raw).split("#")[0]
                n = names.get(a)
                return f"url({q}{n}{q})" if n else m.group(0)

            def repl_imp(m):
                a = urljoin(css_url, m.group(2)).split("#")[0]
                n = names.get(a)
                return f"@import {m.group(1)}{n}{m.group(1)}" if n else m.group(0)

            text = re.sub(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", repl_url, text)
            return re.sub(r"@import\s+(['\"])([^'\"]+)\1", repl_imp, text)

        for u, r in self.res.items():
            data = r["data"]
            ext = os.path.splitext(names[u])[1].lower()
            if ext == ".css" or "css" in (r["t"] or ""):
                try:
                    data = rewrite_css(data.decode("utf-8", "replace"), u).encode("utf-8")
                except Exception:
                    pass
            with open(os.path.join(files_dir, names[u]), "wb") as f:
                f.write(data)

        html = self.src if (self.live and self.src) else self.html
        if not html:
            html = self.src
        html = re.sub(r"<base\b[^>]*>", "", html, flags=re.I)
        html = re.sub(r"\s(integrity|crossorigin)(=(\"[^\"]*\"|'[^']*'|[^\s>]+))?", "", html, flags=re.I)

        pairs = []
        for u in self.res:
            for c in _candidates(u, self.doc_url):
                pairs.append((c, f"{files_name}/{names[u]}"))
        pairs.sort(key=lambda x: -len(x[0]))
        if pairs:
            lookup = dict(pairs)
            pat = re.compile(
                r"(?<=[\"'(=\s,])(" + "|".join(re.escape(c) for c, _ in pairs) + r")(?=[\"')\s,>;#]|$)"
            )
            html = pat.sub(lambda m: lookup[m.group(1)], html)

        # inline <style> blocks / style attrs: url() with remaining absolute refs
        html = re.sub(
            r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)",
            lambda m: (
                f"url({m.group(1)}{files_name}/{names[urljoin(self.doc_url, m.group(2).strip()).split('#')[0]]}{m.group(1)})"
                if not m.group(2).strip().startswith(("data:", "#", files_name))
                and urljoin(self.doc_url, m.group(2).strip()).split("#")[0] in names
                else m.group(0)
            ),
            html,
        )

        if self.live and self.src:
            emb, total = {}, 0
            for u, r in self.res.items():
                ext = os.path.splitext(urlparse(u).path)[1].lower()
                if r["k"] in ("fetch", "xmlhttprequest") or ext in EMBED_EXT:
                    sz = len(r["data"])
                    if total + sz > EMBED_LIMIT:
                        continue
                    total += sz
                    emb[u] = [r["t"] or "application/octet-stream", base64.b64encode(r["data"]).decode()]
            shim = SHIM.replace("%MAP%", json.dumps(emb).replace("</", "<\\/")).replace("%BASE%", json.dumps(self.doc_url))
            m = re.search(r"<head[^>]*>", html, re.I)
            if m:
                html = html[: m.end()] + shim + html[m.end():]
            else:
                html = shim + html

        with open(self.path, "w", encoding="utf-8", newline="") as f:
            f.write(html)
        extra = ""
        if self.live and self.src:
            dp = urlparse(self.doc_url)
            origin_map = {}
            for u in self.res:
                p = urlparse(u)
                origin_map[p.path + (("?" + p.query) if p.query else "")] = f"{files_name}/{names[u]}"
            srv = (SERVER_PY
                   .replace("%HTML%", json.dumps(os.path.basename(self.path)))
                   .replace("%FILES%", json.dumps(files_name))
                   .replace("%MAP%", json.dumps(origin_map))
                   .replace("%OPEN%", json.dumps((dp.path or "/") + (("?" + dp.query) if dp.query else ""))))
            srv_path = root + "_serve.py"
            with open(srv_path, "w", encoding="utf-8") as f:
                f.write(srv)
            extra = f"\n\nЖивая копия (скрипты/WebGL) работает только по http, не по file://.\nЗапусти: python {os.path.basename(srv_path)}"
        return f"Сохранено: {self.path}\nФайлов: {len(self.res)} → {files_dir}{extra}"
