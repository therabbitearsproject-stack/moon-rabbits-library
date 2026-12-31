# Drives the real site in a browser against a local Postgres holding database/setup.sql.
# Book, album and shop lookups use stand-in answers. See README.md.
import json, os, re, http.server, threading, psycopg2
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).parent.parent; DSN = os.environ["DATABASE_URL"]; SITE = "https://site.test/lib/"; API = "https://db.test"
def rpc(route):
    fn = route.request.url.rsplit("/", 1)[1]; a = json.loads(route.request.post_data); c = psycopg2.connect(DSN); c.autocommit = True; k = c.cursor()
    try:
        k.execute("set role anon"); k.execute(f"select public.{fn}({','.join(f'{n} => %s' for n in a)})", [json.dumps(v) if isinstance(v, (dict, list)) else v for v in a.values()])
        route.fulfill(status=200, body=json.dumps(k.fetchone()[0]), content_type="application/json", headers={"access-control-allow-origin": "*"})
    except psycopg2.Error as e: route.fulfill(status=403, body=json.dumps({"code": e.pgcode, "message": str(e)}), content_type="application/json", headers={"access-control-allow-origin": "*"})
    finally: c.close()
offline = False
def handle(route):
    u = route.request.url; cors = {"access-control-allow-origin": "*", "access-control-allow-headers": "*"}
    if u.startswith(API):
        if offline: return route.abort()
        return route.fulfill(status=204, headers=cors) if route.request.method == "OPTIONS" else rpc(route)
    if u.startswith(SITE):
        f = ROOT / "docs" / (u[len(SITE):].split("#")[0].split("?")[0] or "index.html"); t = f.read_text(encoding="utf-8") if f.suffix != ".png" else None
        if t is None: return route.fulfill(path=str(f))
        if f.name == "config.js": t = f"window.MOON={{url:'{API}',key:'test'}}"
        if f.name == "index.html": t = re.sub(r"connect-src \S+", "connect-src " + API, t)
        return route.fulfill(body=t, content_type={".js": "text/javascript", ".svg": "image/svg+xml"}.get(f.suffix, "text/html"))
    if "openlibrary" in u and "9780140328721" in u: return route.fulfill(json={"ISBN:9780140328721": {"title": "Alpha", "authors": [{"name": "A. Writer"}], "publish_date": "Oct 1988", "url": "https://openlibrary.org/x"}}, headers=cors)
    if "openlibrary" in u: return route.fulfill(json={}, headers=cors)
    if "googleapis.com/books" in u: return route.fulfill(json={"totalItems": 0}, headers=cors)
    if "musicbrainz" in u: return route.fulfill(json={"releases": []}, headers=cors)
    route.abort()
def eq(what, got, want):
    if got != want: raise SystemExit(f"FAILED {what}\n  got  {got!r}\n  want {want!r}")
    print("ok ", what)
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def device(url=SITE, w=390):
        g = b.new_context(viewport={"width": w, "height": 844}, permissions=["clipboard-read", "clipboard-write"]).new_page()
        g.on("pageerror", lambda e: errs.append(str(e))); g.on("console", lambda m: errs.append(m.text) if m.type == "error" and "fonts" not in m.text and "ERR_FAILED" not in m.text else None)
        g.route("**/*", handle); g.goto(url); g.wait_for_timeout(500); return g
    def scan(g, code, wait=600): g.fill("#code", code); g.press("#code", "Enter"); g.wait_for_timeout(wait); return g.inner_text("#msg")
    titles = lambda g: sorted(g.locator("#list b").all_inner_texts())
    n = device(); n.screenshot(path="shot-welcome.png")
    n.click("text=Start your library"); n.fill("#liblist input >> nth=0", "Home library"); n.fill("#liblist input >> nth=1", "Alex"); n.click("#liblist button:text-is(\"Save\")"); n.wait_for_timeout(400)
    print("   ", n.inner_text("#lmsg")); n.screenshot(path="shot-links.png")
    edit = n.evaluate("moon.editLink(document.querySelector('#lib').value)"); view = n.evaluate("moon.viewLink(document.querySelector('#lib').value)")
    eq("the address bar holds the library's own link", n.url, edit); eq("look-only link is different", edit == view, False)
    n.click("text=Add a person"); n.fill("#liblist .mem >> nth=1 >> input", "Sam"); n.click("#liblist button:text-is(\"Save\")"); n.wait_for_timeout(300); n.click("#lclose")
    n.click("#scan"); eq("scan a book", scan(n, "9780140328721"), "Got 9780140328721. Scan the next one whenever you like.")
    scan(n, "045496590420"); scan(n, "036000291452"); eq("busy lookup is explained", "daily limit" in (scan(n, "711719541028"), n.inner_text("#notetext"))[1], True); n.click("#sclose"); n.click("#notebtn")
    eq("titles found", titles(n), ["Alpha", "The Legend of Zelda: Breath of the Wild", "Unknown 036000291452", "Unknown 711719541028"])
    n.click("#chips >> text=Video games"); eq("console filter", n.locator("#plats button").all_inner_texts(), ["All consoles 1", "Nintendo Switch 1"]); n.click("#chips >> text=All")
    n.click("#list >> text=Unknown 036000291452"); n.fill("#f_title", "Rare Game"); n.select_option("#f_type", "game"); n.fill("#f_platform", "n64"); n.click("#save"); n.wait_for_timeout(300)
    s = device(edit); eq("an invited person sees everything", len(titles(s)), 4)
    s.click("#scan"); s.click("#wholist >> text=Sam"); eq("duplicate warning names the owner", scan(s, "9780140328721"), "Alex already has Alpha.")
    s.click("#anyway"); s.wait_for_timeout(300); s.click("#sclose"); eq("own copy added", len(titles(s)), 5)
    n.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); n.wait_for_timeout(500); eq("the first device catches up", len(titles(n)), 5)
    v = device(view); eq("look-only person sees everything", len(titles(v)), 5); eq("and has no way to add", (v.inner_text("#scan"), v.is_visible("#byhand"), v.is_visible("#import")), ("Check an item", False, False))
    v.click("#list button >> nth=0"); eq("or edit", (v.is_visible("#save"), v.is_visible("#del")), (False, False)); v.click("#eclose")
    v.click("#scan"); eq("look-only check", scan(v, "9780140328721").count("already has"), 2); v.click("#sclose")
    d = device(); d.click("text=Start your library"); d.fill("#liblist input >> nth=0", "Dana's shelf"); d.fill("#liblist input >> nth=1", "Dana"); d.click("#liblist button:text-is(\"Save\")"); d.wait_for_timeout(400); d.click("#lclose")
    eq("a stranger's library is empty and separate", (titles(d), d.locator("#lib option").all_inner_texts()), ([], ["Dana's shelf"]))
    d.click("#scan"); scan(d, "036000291452"); d.click("#sclose"); eq("barcodes other people fixed are recognised", titles(d), ["Rare Game"])
    d.evaluate("u => { location.hash = u.split('#')[1] }", view); d.wait_for_timeout(600); eq("both libraries on one device", d.locator("#lib option").all_inner_texts(), ["All libraries", "Dana's shelf", "Home library"] if d.locator("#lib option").all_inner_texts()[1][0] == "D" else ["All libraries", "Home library", "Dana's shelf"])
    d.click("#scan"); m = scan(d, "9780140328721"); eq("alerts reach across libraries", "in Home library already has Alpha" in m, True); d.click("#sclose")
    eq("only own library offered for adding", d.locator("#me option").all_inner_texts(), ["Choose…", "Dana"])
    n.click("#import"); n.fill("#itext", "Title,Author\n" + "\n".join(f"Audio {i},X" for i in range(250))); n.click("#igo"); n.wait_for_timeout(1500); eq("import 250", n.inner_text("#prev"), "Done. Imported 250."); n.click("#iclose")
    global_n = len(errs); offline = True; n.click("#byhand"); n.fill("#f_title", "Offline"); n.click("#save"); n.wait_for_timeout(300); eq("offline save is reported", n.inner_text("#emsg"), "That did not save. Check your connection and try again."); offline = False; del errs[global_n:]
    n.click("#save"); n.wait_for_timeout(400); eq("and works on retry", n.locator("#editor[open]").count(), 0)
    n.click("#manage"); n.click("#liblist >> text=Replace all links"); n.click("#liblist >> text=Tap again: old links stop working"); n.wait_for_timeout(600); n.click("#lclose")
    s.reload(); s.wait_for_timeout(600); eq("a replaced link is locked out", (titles(s), "replaced" in s.inner_text("#notetext")), ([], True))
    n.reload(); n.wait_for_timeout(700); eq("the owner keeps everything", n.inner_text("#count"), "256 owned"); eq("no sideways scrolling", n.evaluate("document.documentElement.scrollWidth"), 390)
    n.screenshot(path="shot-home.png"); eq("no page errors", errs, []); b.close()
print("All site checks passed.")
