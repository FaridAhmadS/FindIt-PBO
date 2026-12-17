import os, sqlite3, secrets, hashlib, re
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from PIL import Image
import imagehash
from oop_models import Barang, BarangHilang, BarangTemuan, Pengguna, Mahasiswa, Admin, KlaimKepemilikan, Pesan, buat_model_barang, buat_model_pengguna

BASE = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE, "findit.db")
UPLOAD_DIR = os.path.join(BASE, "uploads")
ALLOWED = {"png", "jpg", "jpeg", "webp"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024

app = Flask(__name__)
app.secret_key = os.environ.get("FINDIT_SECRET", "change-this-secret-key-before-deploying")
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_SIZE + 1024 * 1024
os.makedirs(UPLOAD_DIR, exist_ok=True)

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'student', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reports(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          type TEXT NOT NULL CHECK(type IN ('lost','found')), title TEXT NOT NULL,
          category TEXT NOT NULL, color TEXT, location TEXT NOT NULL, incident_date TEXT NOT NULL,
          description TEXT, image TEXT, image_hash TEXT, status TEXT NOT NULL DEFAULT 'active',
          created_at TEXT NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS claims(
          id INTEGER PRIMARY KEY AUTOINCREMENT, report_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
          contact TEXT NOT NULL, proof TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
          created_at TEXT NOT NULL, FOREIGN KEY(report_id) REFERENCES reports(id),
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS messages(
          id INTEGER PRIMARY KEY AUTOINCREMENT, report_id INTEGER NOT NULL,
          sender_id INTEGER NOT NULL, receiver_id INTEGER NOT NULL, body TEXT NOT NULL,
          created_at TEXT NOT NULL, FOREIGN KEY(report_id) REFERENCES reports(id),
          FOREIGN KEY(sender_id) REFERENCES users(id), FOREIGN KEY(receiver_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS conversations(
          id INTEGER PRIMARY KEY AUTOINCREMENT, report_id INTEGER NOT NULL,
          claimant_id INTEGER NOT NULL, created_at TEXT NOT NULL,
          UNIQUE(report_id, claimant_id),
          FOREIGN KEY(report_id) REFERENCES reports(id),
          FOREIGN KEY(claimant_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS notifications(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, body TEXT NOT NULL,
          link TEXT, is_read INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_reports_status ON reports(status);
        CREATE INDEX IF NOT EXISTS idx_reports_category ON reports(category);
        CREATE INDEX IF NOT EXISTS idx_messages_report ON messages(report_id);
        """)
        # Safe, additive migrations: existing users, reports, claims and messages remain intact.
        claim_cols = {row[1] for row in c.execute("PRAGMA table_info(claims)").fetchall()}
        if "evidence_images" not in claim_cols:
            c.execute("ALTER TABLE claims ADD COLUMN evidence_images TEXT NOT NULL DEFAULT '[]'")
        msg_cols = {row[1] for row in c.execute("PRAGMA table_info(messages)").fetchall()}
        if "conversation_id" not in msg_cols:
            c.execute("ALTER TABLE messages ADD COLUMN conversation_id INTEGER")
        c.execute("CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id)")
        admin = c.execute("SELECT id FROM users WHERE email=?", ("admin@findit.local",)).fetchone()
        if not admin:
            c.execute("INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                      ("Administrator FindIt","admin@findit.local",generate_password_hash("AdminFindIt!2026"),"admin",now()))

def now():
    return datetime.now().isoformat(timespec="seconds")

def current_user():
    if not session.get("user_id"): return None
    with db() as c:
        row=c.execute("SELECT id,name,email,role FROM users WHERE id=?", (session["user_id"],)).fetchone()
        if not row: return None
        # Objek Mahasiswa/Admin menentukan hak akses melalui polymorphism.
        account=buat_model_pengguna(row)
        return dict(row, role_label=account.hak_akses())

def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("user_id"):
            flash("Silakan masuk terlebih dahulu.", "warning")
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        u = current_user()
        if not u or u["role"] != "admin":
            abort(403)
        admin_model=buat_model_pengguna(u)
        if not isinstance(admin_model, Admin) or not admin_model.dapat_memverifikasi_klaim():
            abort(403)
        return fn(*a, **kw)
    return wrapper

def allowed_file(name):
    return "." in name and name.rsplit(".",1)[1].lower() in ALLOWED

def save_image(file):
    if not file or not file.filename: return None, None
    if not allowed_file(file.filename):
        raise ValueError("Format foto harus JPG, PNG, atau WEBP.")
    file.stream.seek(0, os.SEEK_END); size=file.stream.tell(); file.stream.seek(0)
    if size > MAX_IMAGE_SIZE: raise ValueError("Ukuran foto maksimal 5 MB.")
    try:
        img = Image.open(file.stream)
        img.verify()
        file.stream.seek(0)
        img = Image.open(file.stream).convert("RGB")
        img.thumbnail((1600,1600))
        name = secrets.token_hex(16) + ".jpg"
        path = os.path.join(UPLOAD_DIR, name)
        img.save(path, "JPEG", quality=88, optimize=True)
        return name, str(imagehash.phash(img))
    except Exception:
        raise ValueError("File foto tidak valid atau rusak.")

@app.context_processor
def inject_globals():
    return {"me": current_user(), "year": datetime.now().year}

@app.route("/")
def index():
    q=request.args.get("q","").strip()
    typ=request.args.get("type","all")
    cat=request.args.get("category","all")
    sql="""SELECT r.*,u.name AS reporter FROM reports r JOIN users u ON u.id=r.user_id
           WHERE r.status='active'"""
    args=[]
    if typ in ("lost","found"): sql+=" AND r.type=?"; args.append(typ)
    if cat!="all": sql+=" AND r.category=?"; args.append(cat)
    if q:
        sql+=" AND (r.title LIKE ? OR r.color LIKE ? OR r.location LIKE ? OR r.description LIKE ?)"
        args += [f"%{q}%"]*4
    sql+=" ORDER BY r.created_at DESC"
    with db() as c:
        reports=c.execute(sql,args).fetchall()
        reports=[dict(r, jenis_label=buat_model_barang(r).tampilkan_jenis()) for r in reports]
        stats=c.execute("""SELECT COUNT(*) total,
          SUM(CASE WHEN type='lost' THEN 1 ELSE 0 END) lost,
          SUM(CASE WHEN type='found' THEN 1 ELSE 0 END) found
          FROM reports WHERE status='active'""").fetchone()
    return render_template("index.html", reports=reports, stats=stats, q=q, typ=typ, cat=cat)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        if not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$",email) or len(password)<8:
            flash("Periksa nama, email, dan password (minimal 8 karakter).","danger")
        else:
            try:
                with db() as c:
                    c.execute("INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                              (name,email,generate_password_hash(password),now()))
                flash("Akun berhasil dibuat. Silakan masuk.","success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Email sudah terdaftar.","danger")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        with db() as c: u=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
        if u and check_password_hash(u["password_hash"],password):
            session.clear(); session["user_id"]=u["id"]
            return redirect(url_for("admin") if u["role"]=="admin" else url_for("dashboard"))
        flash("Email atau password tidak sesuai.","danger")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear(); flash("Kamu sudah keluar dari akun.","success"); return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    u=current_user()
    with db() as c:
        reports=c.execute("SELECT * FROM reports WHERE user_id=? ORDER BY created_at DESC",(u["id"],)).fetchall()
        claims=c.execute("""SELECT cl.*,r.title FROM claims cl JOIN reports r ON r.id=cl.report_id
                           WHERE cl.user_id=? ORDER BY cl.created_at DESC""",(u["id"],)).fetchall()
        notes=c.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 12",(u["id"],)).fetchall()
        c.execute("UPDATE notifications SET is_read=1 WHERE user_id=?",(u["id"],))
    return render_template("dashboard.html",reports=reports,claims=claims,notes=notes)

@app.route("/report/new", methods=["GET","POST"])
@login_required
def new_report():
    if request.method=="POST":
        try:
            image,ihash=save_image(request.files.get("image"))
            tipe=request.form.get("type", "lost")
            if tipe not in ("lost", "found"): raise ValueError("Jenis laporan tidak valid.")
            model_cls=BarangTemuan if tipe == "found" else BarangHilang
            barang=model_cls(None, request.form.get("title", ""), request.form.get("category", "Lainnya"),
                             request.form.get("color", ""), request.form.get("location", ""),
                             request.form.get("incident_date", ""), request.form.get("description", ""), image)
            if not barang.nama or not barang.lokasi or not barang.tanggal:
                raise ValueError("Nama barang, lokasi, dan tanggal wajib diisi.")
            with db() as c:
                c.execute("""INSERT INTO reports(user_id,type,title,category,color,location,incident_date,
                           description,image,image_hash,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                          (session["user_id"],tipe,barang.nama,barang.kategori,barang.warna,
                           barang.lokasi,barang.tanggal,barang.deskripsi,image,ihash,now()))
            flash("Laporan berhasil diterbitkan.","success")
            return redirect(url_for("dashboard"))
        except (ValueError,KeyError) as e: flash(str(e) or "Lengkapi data laporan.","danger")
    return render_template("report_form.html")

@app.route("/report/<int:rid>/edit", methods=["GET","POST"])
@login_required
def edit_report(rid):
    with db() as c:
        r=c.execute("SELECT * FROM reports WHERE id=?",(rid,)).fetchone()
        if not r: abort(404)
        if r["user_id"]!=session["user_id"] and current_user()["role"]!="admin": abort(403)
        if request.method=="POST":
            try:
                image,ihash=save_image(request.files.get("image"))
                values=(request.form.get("title","").strip(),request.form.get("category",r["category"]),request.form.get("color","").strip(),request.form.get("location","").strip(),request.form.get("incident_date",r["incident_date"]),request.form.get("description","").strip(),image or r["image"],ihash or r["image_hash"],rid)
                if not values[0] or not values[3]: raise ValueError("Nama barang dan lokasi wajib diisi.")
                c.execute("UPDATE reports SET title=?,category=?,color=?,location=?,incident_date=?,description=?,image=?,image_hash=? WHERE id=?",values)
                flash("Laporan berhasil diperbarui.","success")
                return redirect(url_for("report_detail",rid=rid))
            except ValueError as e: flash(str(e),"danger")
    return render_template("edit_report.html",r=r)

@app.route("/report/<int:rid>/delete", methods=["POST"])
@login_required
def delete_report(rid):
    with db() as c:
        r=c.execute("SELECT * FROM reports WHERE id=?",(rid,)).fetchone()
        if not r: abort(404)
        if r["user_id"]!=session["user_id"] and current_user()["role"]!="admin": abort(403)
        c.execute("UPDATE reports SET status='removed' WHERE id=?",(rid,))
    flash("Laporan berhasil diarsipkan.","success")
    return redirect(url_for("dashboard"))

@app.route("/report/<int:rid>")
def report_detail(rid):
    with db() as c:
        r=c.execute("SELECT r.*,u.name reporter FROM reports r JOIN users u ON u.id=r.user_id WHERE r.id=?",(rid,)).fetchone()
    if not r: abort(404)
    r=dict(r, jenis_label=buat_model_barang(r).tampilkan_jenis())
    return render_template("detail.html",r=r)

@app.route("/claim/<int:rid>", methods=["POST"])
@login_required
def claim(rid):
    import json
    proof=request.form.get("proof","").strip()
    contact=request.form.get("contact","").strip()
    claim_model=KlaimKepemilikan(None, rid, session["user_id"], contact, proof)
    if not claim_model.dapat_diputuskan(): abort(400)
    if not proof or not contact:
        flash("Kontak dan deskripsi bukti kepemilikan wajib diisi.","danger")
        return redirect(url_for("report_detail",rid=rid))
    files=request.files.getlist("evidence_images")
    files=[f for f in files if f and f.filename]
    if not files:
        flash("Unggah minimal satu foto bukti kepemilikan.","danger")
        return redirect(url_for("report_detail",rid=rid))
    if len(files)>5:
        flash("Maksimal 5 foto bukti.","danger")
        return redirect(url_for("report_detail",rid=rid))
    saved=[]
    try:
        for f in files:
            name,_=save_image(f)
            if name: saved.append(name)
    except ValueError as e:
        flash(str(e),"danger")
        return redirect(url_for("report_detail",rid=rid))
    with db() as c:
        r=c.execute("SELECT * FROM reports WHERE id=?",(rid,)).fetchone()
        if not r: abort(404)
        if r["user_id"]==session["user_id"]:
            flash("Kamu tidak dapat mengklaim laporan sendiri.","warning")
            return redirect(url_for("report_detail",rid=rid))
        if r["type"]!="found" or r["status"]!="active":
            flash("Klaim hanya dapat diajukan pada laporan barang temuan yang masih aktif.","warning")
            return redirect(url_for("report_detail",rid=rid))
        existing=c.execute("SELECT id FROM claims WHERE report_id=? AND user_id=? AND status IN ('pending','reviewing','need_more')",(rid,session["user_id"])).fetchone()
        if existing:
            flash("Kamu masih memiliki pengajuan klaim yang sedang diproses untuk barang ini.","warning")
            return redirect(url_for("report_detail",rid=rid))
        c.execute("INSERT INTO claims(report_id,user_id,contact,proof,evidence_images,created_at) VALUES(?,?,?,?,?,?)",
                  (rid,session["user_id"],contact,proof,json.dumps(saved),now()))
        c.execute("INSERT OR IGNORE INTO conversations(report_id,claimant_id,created_at) VALUES(?,?,?)",
                  (rid,session["user_id"],now()))
        conv=c.execute("SELECT id FROM conversations WHERE report_id=? AND claimant_id=?",(rid,session["user_id"])).fetchone()
        admin_ids=[x[0] for x in c.execute("SELECT id FROM users WHERE role='admin'").fetchall()]
        targets=set([r["user_id"]]+admin_ids)
        for uid in targets:
            c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",
                      (uid,"Pengajuan klaim baru untuk: "+r["title"],url_for("messages",rid=rid,conversation_id=conv["id"]),now()))
    flash("Pengajuan klaim dan bukti foto berhasil dikirim. Admin akan memeriksanya.","success")
    return redirect(url_for("messages",rid=rid,conversation_id=conv["id"]))

@app.route("/claim/<int:cid>/evidence", methods=["POST"])
@login_required
def update_claim_evidence(cid):
    import json
    files=[f for f in request.files.getlist("evidence_images") if f and f.filename]
    extra=request.form.get("proof"," ").strip()
    if not files and not extra:
        flash("Tambahkan foto atau keterangan bukti baru.","warning")
        return redirect(url_for("dashboard"))
    if len(files)>5:
        flash("Maksimal 5 foto dalam satu pengiriman.","danger")
        return redirect(url_for("dashboard"))
    with db() as c:
        cl=c.execute("SELECT * FROM claims WHERE id=? AND user_id=?",(cid,session["user_id"])).fetchone()
        if not cl: abort(404)
        if cl["status"] not in ("need_more","pending","reviewing"):
            flash("Pengajuan ini sudah diputuskan dan tidak dapat diubah.","warning")
            return redirect(url_for("dashboard"))
        try:
            saved=json.loads(cl["evidence_images"] or "[]")
            for f in files:
                name,_=save_image(f)
                if name: saved.append(name)
        except ValueError as e:
            flash(str(e),"danger")
            return redirect(url_for("dashboard"))
        proof=cl["proof"]+("\nBukti tambahan: "+extra if extra else "")
        c.execute("UPDATE claims SET evidence_images=?,proof=?,status='pending' WHERE id=?",(json.dumps(saved),proof,cid))
        report=c.execute("SELECT title FROM reports WHERE id=?",(cl["report_id"],)).fetchone()
        for a in c.execute("SELECT id FROM users WHERE role='admin'").fetchall():
            c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",(a["id"],"Bukti tambahan diterima untuk klaim "+report["title"],url_for("admin"),now()))
    flash("Bukti tambahan berhasil dikirim ke admin.","success")
    return redirect(url_for("dashboard"))

@app.route("/messages/<int:rid>", methods=["GET","POST"])
@login_required
def messages(rid):
    u=current_user()
    with db() as c:
        r=c.execute("SELECT * FROM reports WHERE id=?",(rid,)).fetchone()
        if not r: abort(404)
        conv_id=request.args.get("conversation_id",type=int)
        peer=request.args.get("peer",type=int)
        if conv_id:
            conv=c.execute("SELECT * FROM conversations WHERE id=? AND report_id=?",(conv_id,rid)).fetchone()
        elif u["role"]=="admin":
            conv=None
        elif u["id"]==r["user_id"]:
            if not peer: abort(400)
            conv=c.execute("SELECT * FROM conversations WHERE report_id=? AND claimant_id=?",(rid,peer)).fetchone()
        else:
            c.execute("INSERT OR IGNORE INTO conversations(report_id,claimant_id,created_at) VALUES(?,?,?)",(rid,u["id"],now()))
            conv=c.execute("SELECT * FROM conversations WHERE report_id=? AND claimant_id=?",(rid,u["id"])).fetchone()
        if not conv: abort(404)
        is_admin=u["role"]=="admin"
        if not is_admin and u["id"] not in (r["user_id"],conv["claimant_id"]): abort(403)
        claimant=c.execute("SELECT id,name FROM users WHERE id=?",(conv["claimant_id"],)).fetchone()
        owner=c.execute("SELECT id,name FROM users WHERE id=?",(r["user_id"],)).fetchone()
        if request.method=="POST":
            body=request.form.get("body","").strip()
            pesan_model=Pesan(u["id"], claimant["id"] if u["id"] != claimant["id"] else owner["id"], body, now())
            if pesan_model.valid():
                receiver=claimant["id"] if (is_admin or u["id"]==owner["id"]) else owner["id"]
                c.execute("INSERT INTO messages(report_id,sender_id,receiver_id,body,created_at,conversation_id) VALUES(?,?,?,?,?,?)",
                          (rid,u["id"],receiver,body,now(),conv["id"]))
                participants={owner["id"],claimant["id"]}
                participants.discard(u["id"])
                for uid in participants:
                    c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",
                              (uid,"Pesan baru di percakapan "+r["title"],url_for("messages",rid=rid,conversation_id=conv["id"]),now()))
                # Notify other admins too, so the moderation team can follow up.
                if not is_admin:
                    for a in c.execute("SELECT id FROM users WHERE role='admin' AND id!=?",(u["id"],)).fetchall():
                        c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",
                                  (a["id"],"Aktivitas chat baru pada "+r["title"],url_for("messages",rid=rid,conversation_id=conv["id"]),now()))
                return redirect(url_for("messages",rid=rid,conversation_id=conv["id"]))
        msgs=c.execute("SELECT m.*,s.name sender FROM messages m JOIN users s ON s.id=m.sender_id WHERE m.conversation_id=? ORDER BY m.created_at,m.id",(conv["id"],)).fetchall()
    return render_template("messages.html",r=r,msgs=msgs,peer=claimant,owner=owner,conversation=conv,is_admin=(u["role"]=="admin"))

@app.route("/image-search", methods=["GET","POST"])
def image_search():
    matches=[]
    if request.method=="POST":
        try:
            file=request.files.get("image")
            if not file or not file.filename: raise ValueError("Pilih foto terlebih dahulu.")
            if not allowed_file(file.filename): raise ValueError("Gunakan JPG, PNG, atau WEBP.")
            img=Image.open(file.stream).convert("RGB"); img.thumbnail((1000,1000)); target=imagehash.phash(img)
            with db() as c:
                rows=c.execute("""SELECT r.*,u.name reporter FROM reports r JOIN users u ON u.id=r.user_id
                                  WHERE r.status='active' AND r.image_hash IS NOT NULL""").fetchall()
            scored=[]
            for r in rows:
                try:
                    distance=target-imagehash.hex_to_hash(r["image_hash"])
                    scored.append((distance,r))
                except Exception: pass
            matches=[{"report":r,"score":max(0,100-int(d/64*100))} for d,r in sorted(scored,key=lambda x:x[0])[:12]]
            if not matches: flash("Belum ada laporan dengan foto untuk dibandingkan.","warning")
        except Exception as e: flash(str(e),"danger")
    return render_template("image_search.html",matches=matches)

@app.route("/admin")
@login_required
@admin_required
def admin():
    with db() as c:
        reports=c.execute("SELECT r.*,u.name reporter FROM reports r JOIN users u ON u.id=r.user_id ORDER BY r.created_at DESC").fetchall()
        claims=c.execute("""SELECT cl.*,r.title,r.user_id owner_id,u.name claimant,cv.id conversation_id FROM claims cl JOIN reports r ON r.id=cl.report_id
                            JOIN users u ON u.id=cl.user_id LEFT JOIN conversations cv ON cv.report_id=cl.report_id AND cv.claimant_id=cl.user_id ORDER BY cl.created_at DESC""").fetchall()
        import json
        claims=[dict(x, evidence_list=json.loads(x["evidence_images"] or "[]")) for x in claims]
        users=c.execute("SELECT id,name,email,role,created_at FROM users ORDER BY created_at DESC").fetchall()
        conversations=c.execute("SELECT cv.id conversation_id,cv.report_id,r.title,r.user_id owner_id,o.name owner_name,cv.claimant_id,p.name claimant_name,MAX(m.created_at) last_message,COUNT(m.id) message_count FROM conversations cv JOIN reports r ON r.id=cv.report_id JOIN users o ON o.id=r.user_id JOIN users p ON p.id=cv.claimant_id LEFT JOIN messages m ON m.conversation_id=cv.id GROUP BY cv.id ORDER BY COALESCE(MAX(m.created_at),cv.created_at) DESC").fetchall()
    return render_template("admin.html",reports=reports,claims=claims,users=users,conversations=conversations)

@app.route("/admin/report/<int:rid>/<action>",methods=["POST"])
@login_required
@admin_required
def admin_report_action(rid,action):
    status={"resolve":"resolved","reopen":"active","remove":"removed"}.get(action)
    if not status: abort(404)
    with db() as c:
        r=c.execute("SELECT * FROM reports WHERE id=?",(rid,)).fetchone()
        if not r: abort(404)
        c.execute("UPDATE reports SET status=? WHERE id=?",(status,rid))
        c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",
                  (r["user_id"],"Status laporan '"+r["title"]+"' diperbarui menjadi "+status,url_for("dashboard"),now()))
    flash("Status laporan diperbarui.","success"); return redirect(url_for("admin"))

@app.route("/admin/claim/<int:cid>/<action>",methods=["POST"])
@login_required
@admin_required
def admin_claim_action(cid,action):
    status={"approve":"approved","reject":"rejected","request":"need_more"}.get(action)
    if not status: abort(404)
    with db() as c:
        cl=c.execute("SELECT * FROM claims WHERE id=?",(cid,)).fetchone()
        if not cl: abort(404)
        if status=="approved" and not cl["evidence_images"]:
            flash("Klaim tidak dapat disetujui karena belum ada bukti foto.","danger")
            return redirect(url_for("admin"))
        c.execute("UPDATE claims SET status=? WHERE id=?",(status,cid))
        label={"approved":"disetujui","rejected":"ditolak","need_more":"memerlukan bukti tambahan"}[status]
        c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",
                  (cl["user_id"],"Pengajuan klaimmu "+label,url_for("dashboard"),now()))
        report=c.execute("SELECT user_id,title FROM reports WHERE id=?",(cl["report_id"],)).fetchone()
        c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",
                  (report["user_id"],"Status klaim untuk "+report["title"]+" diperbarui: "+label,url_for("admin"),now()))
        if status=="approved":
            c.execute("UPDATE reports SET status='resolved' WHERE id=?",(cl["report_id"],))
    flash("Keputusan klaim disimpan.","success"); return redirect(url_for("admin"))

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR,filename)

@app.errorhandler(403)
def forbidden(e): return render_template("error.html",code=403,message="Halaman ini khusus admin."),403
@app.errorhandler(404)
def not_found(e): return render_template("error.html",code=404,message="Halaman yang kamu cari tidak ditemukan."),404
@app.errorhandler(413)
def too_large(e): return render_template("error.html",code=413,message="Ukuran unggahan terlalu besar. Maksimal foto 5 MB."),413

init_db()
if __name__=="__main__":
    app.run(debug=True)
