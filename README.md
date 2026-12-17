# FindIt — Smart Lost & Found Management System

Aplikasi web **lost & found** untuk lingkungan kampus. FindIt membantu mahasiswa melaporkan barang hilang/temuan, menemukan laporan melalui pencarian, mengajukan klaim dengan bukti foto, dan berkoordinasi melalui percakapan yang dapat dipantau admin.

## Fitur aplikasi
- Registrasi, login, logout, dan pembagian peran mahasiswa/admin.
- Membuat, melihat, mengubah, dan mengarsipkan laporan barang hilang maupun temuan.
- Pencarian berdasarkan kata kunci, jenis laporan, dan kategori.
- Pencarian kemiripan foto menggunakan *perceptual hash* (pHash). Ini pencocokan visual dasar, bukan AI yang memahami isi foto.
- Pengajuan klaim barang temuan dengan deskripsi dan 1–5 foto bukti.
- Status klaim: menunggu, perlu bukti tambahan, disetujui, atau ditolak.
- Percakapan antara pemohon dan pelapor; admin dapat ikut memantau percakapan.
- Notifikasi, dashboard mahasiswa, dan panel administrasi.
- SQLite untuk penyimpanan data dan folder `uploads/` untuk foto.

## Teknologi
- Python + Flask
- SQLite
- HTML, CSS, Jinja2
- Pillow + ImageHash untuk pemrosesan dan pembandingan foto

## Menjalankan di Windows
1. Install Python 3.10 atau lebih baru.
2. Extract ZIP ini.
3. Klik dua kali `JALANKAN_DI_WINDOWS.bat`, atau jalankan perintah berikut dari folder proyek:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

4. Buka `http://127.0.0.1:5000` di browser.
5. Hentikan server dengan `Ctrl + C` di terminal.

Aplikasi membuat `findit.db` otomatis pada saat pertama kali dijalankan. Simpan file database dan folder `uploads/` jika ingin memindahkan data ke komputer lain.

## Akun admin demo
- Email: `admin@findit.local`
- Password: `AdminFindIt!2026`

Akun tersebut dibuat otomatis hanya ketika database baru dibuat. Jika memakai database lama, gunakan kredensial admin yang sudah tersimpan di database tersebut. Ganti password demo dan atur `FINDIT_SECRET` sebelum aplikasi dipublikasikan ke server umum.

## Penerapan konsep OOP
Implementasi konsep OOP utama berada di `oop_models.py` dan dipakai oleh `app.py`.

- **Encapsulation:** atribut identitas dan detail pada kelas `Barang` dan `Pengguna` disimpan sebagai atribut privat (`__...`) dan diakses melalui property/getter serta setter yang tervalidasi.
- **Inheritance:** `BarangHilang` dan `BarangTemuan` mewarisi `Barang`; `Mahasiswa` dan `Admin` mewarisi `Pengguna`.
- **Polymorphism:** `tampilkan_jenis()` dioverride oleh `BarangHilang` dan `BarangTemuan`. `hak_akses()` dioverride oleh `Mahasiswa` dan `Admin`. Factory `buat_model_barang()` dan `buat_model_pengguna()` memilih objek turunan sesuai data.
- **Class pendukung:** `KlaimKepemilikan` merepresentasikan pengajuan klaim, sedangkan `Pesan` merepresentasikan pesan percakapan dan validasi isi.

### Diagram kelas (ringkas)
```mermaid
classDiagram
    class Barang {
      -int barang_id
      -str nama
      -str kategori
      -str warna
      -str lokasi
      -str tanggal
      -str deskripsi
      -str foto
      +tampilkan_jenis() str
      +to_dict() dict
    }
    class BarangHilang {
      +tampilkan_jenis() str
    }
    class BarangTemuan {
      +tampilkan_jenis() str
    }
    class Pengguna {
      -int user_id
      -str nama
      -str email
      +hak_akses() str
    }
    class Mahasiswa {
      +hak_akses() str
    }
    class Admin {
      +hak_akses() str
      +dapat_memverifikasi_klaim() bool
    }
    class KlaimKepemilikan {
      +int klaim_id
      +int barang_id
      +int pemohon_id
      +str status
      +dapat_diputuskan() bool
    }
    class Pesan {
      +int pengirim_id
      +int penerima_id
      +str isi
      +valid() bool
    }
    Barang <|-- BarangHilang
    Barang <|-- BarangTemuan
    Pengguna <|-- Mahasiswa
    Pengguna <|-- Admin
    Barang "1" <-- "0..*" KlaimKepemilikan
    Pengguna "1" <-- "0..*" KlaimKepemilikan : pemohon
    Pengguna "1" <-- "0..*" Pesan : pengirim/penerima
```

## Struktur penting
- `app.py` — routing Flask, autentikasi, akses database, dan alur fitur.
- `oop_models.py` — kelas domain OOP.
- `templates/` — halaman antarmuka.
- `static/style.css` — desain responsif.
- `schema.sql` — referensi struktur database.
- `uploads/` — foto laporan dan bukti klaim (dibuat otomatis).

## Catatan penggunaan
- Untuk menguji dua akun sekaligus di satu komputer, buka satu akun di browser biasa dan akun lain di jendela Incognito/Private, keduanya menuju alamat lokal yang sama.
- Admin dapat dibuka melalui browser lain menggunakan akun admin.
- Versi ini ditujukan untuk demo akademik lokal. Sebelum deployment publik, gunakan secret key kuat, aktifkan perlindungan CSRF, HTTPS, dan konfigurasi server produksi.
