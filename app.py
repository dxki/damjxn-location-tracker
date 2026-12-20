import os, sqlite3, secrets
from datetime import datetime, timezone
from urllib.parse import urlparse
from functools import wraps
from flask import Flask, request, redirect, render_template, session, abort, url_for, flash
app=Flask(__name__); app.secret_key=os.environ.get("SECRET_KEY",secrets.token_hex(32))
DB=os.environ.get("DATABASE_PATH","/tmp/teahack.sqlite3"); PASSWORD=os.environ.get("DASHBOARD_PASSWORD",""); BASE=os.environ.get("BASE_URL","").rstrip("/")
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.execute("CREATE TABLE IF NOT EXISTS links(code TEXT PRIMARY KEY,destination TEXT,created_at TEXT)")
 c.execute("CREATE TABLE IF NOT EXISTS clicks(id INTEGER PRIMARY KEY AUTOINCREMENT,code TEXT,clicked_at TEXT,shared INTEGER DEFAULT 0,latitude REAL,longitude REAL,accuracy REAL,address TEXT)")
def owner(f):
 @wraps(f)
 def w(*a,**k):
  if not session.get("owner"): return redirect(url_for("login"))
  return f(*a,**k)
 return w
@app.get("/")
def home(): return redirect(url_for("dashboard"))
@app.route("/login",methods=["GET","POST"])
def login():
 if request.method=="POST":
  if PASSWORD and secrets.compare_digest(request.form.get("password",""),PASSWORD):
   session["owner"]=True; return redirect("/dashboard")
  flash("Incorrect password or password not configured.")
 return render_template("login.html")
@app.post("/logout")
def logout(): session.clear(); return redirect("/login")
@app.get("/dashboard")
@owner
def dashboard():
 with db() as c:
  links=c.execute("SELECT l.code,l.destination,COUNT(k.id) clicks,SUM(CASE WHEN k.shared=1 THEN 1 ELSE 0 END) shares FROM links l LEFT JOIN clicks k ON k.code=l.code GROUP BY l.code ORDER BY l.created_at DESC").fetchall()
  locs=c.execute("SELECT k.*,l.code FROM clicks k JOIN links l ON l.code=k.code WHERE k.shared=1 ORDER BY k.id DESC LIMIT 100").fetchall()
 return render_template("dashboard.html",links=links,locations=locs)
@app.post("/create")
@owner
def create():
 dest=request.form.get("destination","").strip(); p=urlparse(dest)
 if p.scheme not in ("http","https") or not p.netloc: flash("Enter a full https:// URL."); return redirect("/dashboard")
 code=secrets.token_urlsafe(8)
 with db() as c: c.execute("INSERT INTO links VALUES(?,?,?)",(code,dest,datetime.now(timezone.utc).isoformat()))
 return render_template("created.html",url=(BASE or request.host_url.rstrip("/"))+"/go/"+code)
@app.get("/go/<code>")
def go(code):
 with db() as c:
  link=c.execute("SELECT destination FROM links WHERE code=?",(code,)).fetchone()
  if not link: abort(404)
  cur=c.execute("INSERT INTO clicks(code,clicked_at) VALUES(?,?)",(code,datetime.now(timezone.utc).isoformat())); cid=cur.lastrowid
 return render_template("consent.html",cid=cid)
def destination(cid):
 with db() as c: row=c.execute("SELECT l.destination FROM clicks k JOIN links l ON l.code=k.code WHERE k.id=?",(cid,)).fetchone()
 if not row: abort(404)
 return row["destination"]
@app.post("/continue/<int:cid>")
def continue_no(cid): return redirect(destination(cid))
@app.post("/share/<int:cid>")
def share(cid):
 try:
  lat=float(request.form["lat"]); lon=float(request.form["lon"]); acc=float(request.form.get("acc",0))
  if not (-90<=lat<=90 and -180<=lon<=180): abort(400)
 except (KeyError,ValueError): abort(400)
 addr=""
 try:
  import urllib.request,urllib.parse,json
  q=urllib.parse.urlencode({"format":"jsonv2","lat":lat,"lon":lon})
  req=urllib.request.Request("https://nominatim.openstreetmap.org/reverse?"+q,headers={"User-Agent":"TeaHackOptIn/1.0"})
  with urllib.request.urlopen(req,timeout=5) as r: addr=json.loads(r.read().decode()).get("display_name","")
 except Exception: pass
 with db() as c: c.execute("UPDATE clicks SET shared=1,latitude=?,longitude=?,accuracy=?,address=? WHERE id=?",(lat,lon,acc,addr,cid))
 return redirect(destination(cid))
@app.errorhandler(404)
def missing(_): return "Link not found.",404
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
