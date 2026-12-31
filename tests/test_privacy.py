# Checks the privacy rules in database/setup.sql against a local Postgres. See README.md.
# DATABASE_URL must log in as a role that can become "anon", the role website visitors use.
import json, os, uuid, psycopg2
db = psycopg2.connect(os.environ["DATABASE_URL"]); db.autocommit = True
c = db.cursor(); c.execute("set role anon")
def call(fn, *a):
    c.execute(f"select public.{fn}({','.join(['%s'] * len(a))})", [json.dumps(x) if isinstance(x, (dict, list)) else x for x in a])
    return c.fetchone()[0]
def refused(what, f):
    try: r = f()
    except psycopg2.Error as e: print("ok  refused:", what, "-", e.diag.message_primary); return
    raise SystemExit(f"FAILED, allowed: {what} -> {r}")
def check(what, ok):
    if not ok: raise SystemExit("FAILED: " + what)
    print("ok ", what)
def sql(q): c.execute(q); return c.fetchall()
new = lambda: str(uuid.uuid4())
P = [{"id": "p1", "name": "Alex"}]
a, b = new(), new()
ka, kb = call("create_library", a, "Library A", P), call("create_library", b, "Library B", P)
ia = new(); call("put_items", ka, {ia: {"title": "Secret of A"}}); call("put_items", kb, {new(): {"title": "Secret of B"}})
A, B = call("open_library", ka, 0), call("open_library", kb, 0); va = A["view_key"]; V = call("open_library", va, 0)
check("each key opens only its own library", list(A["items"].values()) == [{"title": "Secret of A"}] and list(B["items"].values()) == [{"title": "Secret of B"}])
check("look-only key can read but is marked look-only", V["items"] == A["items"] and V["edit"] is False and V["view_key"] is None)
check("a wrong key opens nothing", call("open_library", "0" * 32, 0) is None and call("open_library", "", 0) is None and call("open_library", a, 0) is None)
for t in ("app.libraries", "app.items", "app.barcodes"): refused("reading " + t, lambda: sql(f"select * from {t}"))
for f in ("app.editable('x')", "app.view_key('x')"): refused("calling " + f, lambda: sql("select " + f))
for n, f in {"add an item": lambda: call("put_items", va, {new(): {}}), "delete an item": lambda: call("delete_item", va, ia), "rename": lambda: call("save_library", va, "x", P),
             "replace links": lambda: call("replace_links", va), "delete the library": lambda: call("delete_library", va), "teach barcodes": lambda: call("remember_barcode", va, "036000291452", {"title": "x"})}.items():
    refused("look-only key tries to " + n, f)
call("delete_item", kb, ia); check("library B cannot delete an item of A", ia in call("open_library", ka, 0)["items"])
call("put_items", kb, {ia: {"title": "copy"}}); check("library B cannot overwrite an item of A", call("open_library", ka, 0)["items"][ia]["title"] == "Secret of A")
refused("taking over an existing library id", lambda: call("create_library", a, "Mine now", P))
refused("an oversized item", lambda: call("put_items", ka, {new(): {"notes": "x" * 9000}}))
check("unchanged library sends no items", call("open_library", ka, call("open_library", ka, 0)["rev"])["items"] is None)
k2 = call("replace_links", ka)
check("replaced links stop working", call("open_library", ka, 0) is None and call("open_library", va, 0) is None)
check("the new link has everything", ia in call("open_library", k2, 0)["items"])
refused("barcode lookup without a library", lambda: call("lookup_barcode", "nope", "036000291452"))
call("remember_barcode", k2, "036000291452", {"title": "First", "type": "game", "who": "Alex", "notes": "private"}); call("remember_barcode", kb, "036000291452", {"title": "Second"})
r = call("lookup_barcode", kb, "036000291452")
check("barcode memory is shared, keeps the first answer and holds no personal fields", r == {"title": "First", "type": "game", "from": "people"})
call("delete_library", k2); check("a deleted library is gone", call("open_library", k2, 0) is None and len(call("open_library", kb, 0)["items"]) == 2)
call("delete_library", kb)
print("All privacy checks passed.")
