"""Tambahkan konten demo FindIt tanpa menghapus data atau akun yang sudah ada.
Jalankan dari folder proyek: python seed_demo.py
Aman dijalankan berulang: laporan/akun demo tidak akan diduplikasi.
"""
import os, sqlite3, json
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

BASE=os.path.abspath(os.path.dirname(__file__))
DB=os.path.join(BASE,"findit.db")
UPLOAD=os.path.join(BASE,"uploads")
os.makedirs(UPLOAD,exist_ok=True)
now=datetime.now()
def stamp(days=0,hour=10): return (now-timedelta(days=days)).replace(hour=hour,minute=15,second=0,microsecond=0).isoformat(timespec="seconds")

users=[
 ("Nadia Putri","demo.nadia@findit.local"),
 ("Rizky Pratama","demo.rizky@findit.local"),
 ("Dinda Maharani","demo.dinda@findit.local"),
 ("Fajar Ramadhan","demo.fajar@findit.local"),
]
reports=[
 ("lost","Dompet Kulit Hitam","Aksesori","Hitam","Perpustakaan Pusat",1,"Dompet kulit warna hitam, terdapat kartu identitas dan beberapa kartu penting.","dompet_hitam.jpg"),
 ("found","Tumbler Biru","Botol Minum","Biru","Kantin Fakultas Vokasi",2,"Tumbler biru tertinggal di meja dekat jendela kantin.","tumbler_biru.jpg"),
 ("found","Earphone Putih","Elektronik","Putih","Gedung K10 Lantai 2",3,"Sepasang earphone putih ditemukan di bangku lorong.","earphone_putih.jpg"),
 ("lost","Tas Ransel Navy","Tas","Biru tua","Laboratorium Komputer",2,"Tas ransel warna navy dengan gantungan kecil di resleting.","tas_ransel.jpg"),
 ("found","Kunci Motor","Aksesori","Perak","Parkiran Gedung A",1,"Satu set kunci motor dengan gantungan karet.","kunci_motor.jpg"),
 ("lost","Smartphone Hitam","Elektronik","Hitam","Ruang Kelas K10.203",4,"Ponsel hitam dengan casing transparan. Layar memiliki sedikit goresan.","smartphone.jpg"),
 ("found","Payung Lipat","Aksesori","Ungu","Selasar Fakultas",5,"Payung lipat warna ungu ditemukan setelah hujan.","payung_lipat.jpg"),
 ("lost","Kartu Mahasiswa","Dokumen","Putih","Area Lobi",1,"Kartu mahasiswa atas nama pemilik, kemungkinan terjatuh saat berjalan.","kartu_mahasiswa.jpg"),
 ("found","Jam Tangan","Aksesori","Hitam","Mushola Kampus",6,"Jam tangan dengan tali gelap ditemukan di dekat rak sepatu.","jam_tangan.jpg"),
 ("lost","Kotak Makan","Perlengkapan","Merah bata","Ruang Diskusi Perpustakaan",2,"Kotak makan warna merah bata dengan tutup abu-abu.","kotak_makan.jpg"),
 ("found","Jaket Abu-abu","Pakaian","Abu-abu","Aula Fakultas Vokasi",7,"Jaket abu-abu tertinggal di kursi bagian belakang aula.","jaket_abu.jpg"),
 ("lost","Kalkulator Ilmiah","Elektronik","Hitam","Lab Komputer 1",3,"Kalkulator ilmiah hitam dengan tulisan nama kecil di bagian belakang.","kalkulator.jpg"),
]
with sqlite3.connect(DB) as c:
 c.row_factory=sqlite3.Row
 # Require the actual app database; initialize tables through app.py first.
 required={"users","reports","claims","conversations","messages","notifications"}
 found={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 if not required.issubset(found): raise SystemExit("Database FindIt belum lengkap. Jalankan python app.py sekali, lalu ulangi seed_demo.py.")
 ids={}
 for name,email in users:
  row=c.execute("SELECT id FROM users WHERE email=?",(email,)).fetchone()
  if row: ids[email]=row["id"]
  else:
   cur=c.execute("INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",(name,email,generate_password_hash("FindItDemo!2026"),"student",stamp()))
   ids[email]=cur.lastrowid
 existing={r[0] for r in c.execute("SELECT title FROM reports WHERE title LIKE '[DEMO] %'")}
 report_ids={}
 for i,(typ,title,cat,color,loc,days,desc,img) in enumerate(reports):
  full="[DEMO] "+title
  row=c.execute("SELECT id FROM reports WHERE title=?",(full,)).fetchone()
  if row: rid=row["id"]
  else:
   owner=ids[users[i%len(users)][1]]
   cur=c.execute("INSERT INTO reports(user_id,type,title,category,color,location,incident_date,description,image,image_hash,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
    (owner,typ,full,cat,color,loc,(now-timedelta(days=days)).date().isoformat(),desc,img,None,"active",stamp(days)))
   rid=cur.lastrowid
  report_ids[title]=rid
 # Sample claim on found report, with sample evidence image; all demo-only records.
 rid=report_ids["Tumbler Biru"]
 claimant=ids[users[2][1]]
 cl=c.execute("SELECT id FROM claims WHERE report_id=? AND user_id=? AND proof LIKE 'DEMO:%'",(rid,claimant)).fetchone()
 if not cl:
  cur=c.execute("INSERT INTO claims(report_id,user_id,contact,proof,evidence_images,status,created_at) VALUES(?,?,?,?,?,?,?)",
   (rid,claimant,"0812-0000-0000","DEMO: Saya memiliki tumbler biru dengan stiker kecil di bagian bawah.",json.dumps(["tumbler_biru.jpg"]),"pending",stamp(1)))
  cid=cur.lastrowid
  c.execute("INSERT OR IGNORE INTO conversations(report_id,claimant_id,created_at) VALUES(?,?,?)",(rid,claimant,stamp(1)))
  conv=c.execute("SELECT id FROM conversations WHERE report_id=? AND claimant_id=?",(rid,claimant)).fetchone()["id"]
  owner=c.execute("SELECT user_id FROM reports WHERE id=?",(rid,)).fetchone()["user_id"]
  c.execute("INSERT INTO messages(report_id,sender_id,receiver_id,body,created_at,conversation_id) VALUES(?,?,?,?,?,?)",(rid,claimant,owner,"Halo, saya ingin memastikan tumbler biru yang ditemukan. Ada stiker kecil di bagian bawah.",stamp(1),conv))
  c.execute("INSERT INTO messages(report_id,sender_id,receiver_id,body,created_at,conversation_id) VALUES(?,?,?,?,?,?)",(rid,owner,claimant,"Halo, terima kasih. Bisa kirimkan foto bukti atau ciri khusus lainnya?",stamp(1,11),conv))
 # Give all existing accounts a single demo notice, without touching login/session data.
 demo_notice="Konten contoh FindIt berhasil ditambahkan. Data bertanda [DEMO] dapat digunakan untuk pengujian."
 for u in c.execute("SELECT id FROM users").fetchall():
  if not c.execute("SELECT 1 FROM notifications WHERE user_id=? AND body=?",(u["id"],demo_notice)).fetchone():
   c.execute("INSERT INTO notifications(user_id,body,link,created_at) VALUES(?,?,?,?)",(u["id"],demo_notice,"/",stamp()))
 print("Berhasil menambahkan 12 laporan dummy, 4 akun contoh, 1 klaim contoh, percakapan, notifikasi, dan gambar.")
 print("Akun contoh (opsional): demo.nadia@findit.local / FindItDemo!2026 dan seterusnya.")
 print("Akun yang sudah ada tidak dihapus atau diubah. Data demo diberi awalan [DEMO].")
