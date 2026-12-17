"""Model domain FindIt: contoh enkapsulasi, inheritance, dan polymorphism."""
from dataclasses import dataclass
from typing import Optional


class Barang:
    """Kelas induk untuk seluruh laporan barang. Atribut disimpan secara privat."""
    def __init__(self, barang_id: Optional[int], nama: str, kategori: str,
                 warna: str = "", lokasi: str = "", tanggal: str = "",
                 deskripsi: str = "", foto: Optional[str] = None):
        self.__barang_id = barang_id
        self.__nama = (nama or "").strip()
        self.__kategori = (kategori or "Lainnya").strip()
        self.__warna = (warna or "").strip()
        self.__lokasi = (lokasi or "").strip()
        self.__tanggal = (tanggal or "").strip()
        self.__deskripsi = (deskripsi or "").strip()
        self.__foto = foto

    @property
    def barang_id(self): return self.__barang_id
    @property
    def nama(self): return self.__nama
    @nama.setter
    def nama(self, value):
        if not value or not value.strip(): raise ValueError("Nama barang wajib diisi.")
        self.__nama = value.strip()
    @property
    def kategori(self): return self.__kategori
    @kategori.setter
    def kategori(self, value): self.__kategori = (value or "Lainnya").strip()
    @property
    def warna(self): return self.__warna
    @property
    def lokasi(self): return self.__lokasi
    @property
    def tanggal(self): return self.__tanggal
    @property
    def deskripsi(self): return self.__deskripsi
    @property
    def foto(self): return self.__foto

    def tampilkan_jenis(self):
        """Akan dioverride oleh kelas turunan (polymorphism)."""
        return "Laporan Barang"

    def to_dict(self):
        return {"id": self.barang_id, "title": self.nama, "category": self.kategori,
                "color": self.warna, "location": self.lokasi,
                "incident_date": self.tanggal, "description": self.deskripsi,
                "image": self.foto, "jenis_label": self.tampilkan_jenis()}


class BarangHilang(Barang):
    def tampilkan_jenis(self): return "Barang Hilang"


class BarangTemuan(Barang):
    def tampilkan_jenis(self): return "Barang Temuan"


def buat_model_barang(data):
    """Factory: memilih objek turunan berdasarkan tipe laporan dari database/form."""
    tipe = data["type"] if "type" in data.keys() else "lost"
    cls = BarangTemuan if tipe == "found" else BarangHilang
    return cls(data["id"] if "id" in data.keys() else None,
               data["title"], data["category"], data["color"], data["location"],
               data["incident_date"], data["description"], data["image"])


class Pengguna:
    """Kelas induk akun FindIt dengan enkapsulasi data pengguna."""
    def __init__(self, user_id, nama, email):
        self.__user_id, self.__nama, self.__email = user_id, nama, email
    @property
    def user_id(self): return self.__user_id
    @property
    def nama(self): return self.__nama
    @property
    def email(self): return self.__email
    def hak_akses(self): return "Pengguna"


class Mahasiswa(Pengguna):
    def hak_akses(self): return "Mahasiswa"


class Admin(Pengguna):
    def hak_akses(self): return "Administrator"
    def dapat_memverifikasi_klaim(self): return True


@dataclass
class KlaimKepemilikan:
    klaim_id: Optional[int]
    barang_id: int
    pemohon_id: int
    kontak: str
    bukti: str
    status: str = "pending"

    def dapat_diputuskan(self): return self.status in {"pending", "reviewing", "need_more"}


@dataclass
class Pesan:
    pengirim_id: int
    penerima_id: int
    isi: str
    waktu: str

    def valid(self): return bool(self.isi and self.isi.strip())


def buat_model_pengguna(data):
    """Factory akun berdasarkan role yang tersimpan di database."""
    cls = Admin if data["role"] == "admin" else Mahasiswa
    return cls(data["id"], data["name"], data["email"])
