"""The ET card clicked on the live hydroai.net/data, then the page scrolled on with the pointer left where the click was (Chromium's own scroll gesture), once or twice.

    python tests/scroll_after_click.py 1366x768,1470x840,2048x1100 public        # the portal as it is on the web
    python tests/scroll_after_click.py 1366x768,1470x840 public,fixed .          # and this copy of it (the folder with index.html)

The globe must come to rest where it is meant to, and the wheel must zoom the map once the pointer has been moved on it. Found on 2026-12-31: with six
cards the ET card stands in the left column of a laptop window, over the globe's place, and the second stroke of a scroll went to the globe."""
import os, sys, threading, http.server, urllib.request, functools
from playwright.sync_api import sync_playwright
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
f = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=os.path.expanduser(sys.argv[3]) if len(sys.argv) > 3 else '.')); f.daemon_threads = True; threading.Thread(target=f.serve_forever, daemon=True).start()
FIX = f'http://127.0.0.1:{f.server_address[1]}/'; PUB = 'https://hyunglok-kim.github.io/prithvi-openet-portal/'
live = urllib.request.urlopen(urllib.request.Request('https://hydroai.net/data', headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read().decode(); assert live.count(f'data-src="{PUB}index.html') == 1
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        b = (live.replace(f'data-src="{PUB}index.html', f'data-src="{FIX}index.html') if 'fixed' in self.path else live).encode(); self.send_response(200 if '/data' in self.path else 404); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
h = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); h.daemon_threads = True; threading.Thread(target=h.serve_forever, daemon=True).start()
GL = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
ST = """() => { const p = window.__portal, m = p.map, g = p.globeView(), c = m.getCenter(); return { cls: document.documentElement.className.replace('embed multi', '').trim(), zoom: +m.getZoom().toFixed(2), want: +g.zoom.toFixed(2), lng: +c.lng.toFixed(1), wantLng: +g.center[0].toFixed(1), wheels: window.__w || 0, sz: m.scrollZoom.isEnabled() }; }"""
COUNT = "() => { window.__w = 0; document.querySelector('#map').addEventListener('wheel', () => { window.__w++; }, { capture: true, passive: true }); }"
sizes = [tuple(int(x) for x in s.split('x')) for s in sys.argv[1].split(',')]; bad = 0
with sync_playwright() as pw:
    br = pw.chromium.launch(args=GL)
    for W, H_ in sizes:
        for which in sys.argv[2].split(','):
            for times in (1, 2):
                ctx = br.new_context(viewport={'width': W, 'height': H_}); pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:120])); cdp = ctx.new_cdp_session(pg)
                pg.goto(f'http://127.0.0.1:{h.server_address[1]}/data?{which}', wait_until='load'); pg.wait_for_timeout(1200)
                c = pg.locator('a.hd-card[href="#et"]'); c.scroll_into_view_if_needed(); pg.wait_for_timeout(300); b = c.bounding_box(); x, y = b['x'] + b['width'] / 2, min(b['y'] + b['height'] / 2, H_ - 60)
                pg.mouse.move(x, y); pg.mouse.click(x, y); fr = None
                for _ in range(120):
                    fr = next((q for q in pg.frames if q.url.startswith((FIX, PUB))), None)
                    try:
                        if fr and fr.evaluate("!!(window.__portal && window.__portal.map)"): break
                    except Exception: pass
                    pg.wait_for_timeout(250)
                fr.wait_for_function("document.querySelector('#boot') === null", timeout=60000); pg.wait_for_timeout(1500); a = fr.evaluate(ST); fr.evaluate(COUNT)
                for i in range(times):
                    cdp.send('Input.synthesizeScrollGesture', {'x': x, 'y': y, 'yDistance': -420, 'speed': 1200, 'gestureSourceType': 'mouse'})
                    if i + 1 < times: pg.wait_for_timeout(700)
                y1 = pg.evaluate('scrollY'); pg.wait_for_timeout(8500); z = fr.evaluate(ST); good = abs(z['zoom'] - z['want']) < 0.02 and abs(z['lng'] - z['wantLng']) < 0.2 and not errs and z['cls'] == ''; bad += not good
                pg.evaluate("() => { const r = document.querySelector('#hd-panel-et iframe').getBoundingClientRect(); scrollTo(0, r.top + scrollY + 420 - innerHeight / 2 + 200); }"); pg.wait_for_timeout(300); fr.evaluate("() => { const m = window.__portal.map; window.__z0 = m.getZoom(); }"); ft = pg.evaluate("() => { const r = document.querySelector('#hd-panel-et iframe').getBoundingClientRect(); return [r.left, r.top]; }"); mb = fr.evaluate("() => { const r = document.querySelector('#map').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
                pg.mouse.move(ft[0] + mb[0] - 90, ft[1] + mb[1]); pg.mouse.move(ft[0] + mb[0], ft[1] + mb[1], steps=12); pg.mouse.wheel(0, -300); pg.wait_for_timeout(1500); dz = fr.evaluate("() => +(window.__portal.map.getZoom() - window.__z0).toFixed(2)")
                print(f"{W}x{H_} portal {which:6} | {times} scroll gesture(s), pointer ({x:.0f}, {y:.0f}) | at first: {a['cls'] or 'open'} | page moved {y1:.0f} px, wheel events on the map {z['wheels']} | {'RESTS AS DESIGNED' if good else 'CUT SHORT'}: zoom {z['zoom']} of {z['want']}, facing {z['lng']} of {z['wantLng']} | afterwards the wheel zooms the map: {dz > 0.05} ({dz}) {errs or ''}", flush=True)
                ctx.close()
    br.close()
print('not as designed:', bad)
