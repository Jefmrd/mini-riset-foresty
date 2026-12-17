import sqlite3, os, shutil, hashlib
from pathlib import Path

print("Versi SQLite:", sqlite3.sqlite_version)

def sha(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]

def hitung_token(path, tokens):
    if not os.path.exists(path):
        return 0
    with open(path, "rb") as f:
        data = f.read()
    return sum(1 for t in tokens if t.encode() in data)

# 1. Buat folder bersih untuk file database dummy
folder = "hasil_demo"
if os.path.exists(folder):
    shutil.rmtree(folder)
os.makedirs(folder)

db = os.path.join(folder, "asal.db")
tokens_hapus = [f"DELMSG_{i:02d}_SYNTH" for i in range(1, 6)]    # ID 1-5 (akan dihapus)
tokens_simpan = [f"ACTMSG_{i:02d}_SYNTH" for i in range(6, 11)]  # ID 6-10 (tetap ada)

# 2. Buat database mode WAL + secure_delete=ON + matikan auto-checkpoint
c = sqlite3.connect(db, isolation_level=None)
c.executescript("""
    PRAGMA journal_mode = WAL;
    PRAGMA secure_delete = ON;
    PRAGMA wal_autocheckpoint = 0;
""")
c.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, body TEXT)")
for i, t in enumerate(tokens_hapus + tokens_simpan, 1):
    c.execute("INSERT INTO messages VALUES (?, ?)", (i, f"Pesan {t} " + "X" * 40))

# Pindahkan 10 pesan ke file .db dulu, lalu HAPUS 5 pesan (ID 1-5)
c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
c.execute("DELETE FROM messages WHERE id <= 5")

# 3. Gandakan jadi 2 salinan bukti yang identik: salinan_ro & salinan_rw
ro = os.path.join(folder, "salinan_ro.db")
rw = os.path.join(folder, "salinan_rw.db")
for target in (ro, rw):
    shutil.copy2(db, target)
    shutil.copy2(db + "-wal", target + "-wal")
c.close()

# Hapus file asal supaya folder hasil_demo hanya menampilkan 2 salinan uji
for ext in ("", "-wal", "-shm"):
    if os.path.exists(db + ext):
        os.remove(db + ext)

hash_awal_db = sha(ro)
hash_awal_wal = sha(ro + "-wal")

print("\n=== 1. KONDISI AWAL (sebelum dibuka) ===")
print("Hash .db     :", hash_awal_db)
print("Hash .db-wal :", hash_awal_wal)
print("Token di .db :", hitung_token(ro, tokens_hapus), "/ 5")

# 4. UJI 1: Buka dengan mode read-only immutable
print("\n=== 2. UJI READ-ONLY IMMUTABLE (salinan_ro.db) ===")
uri_ro = Path(ro).resolve().as_uri() + "?mode=ro&immutable=1"
cr = sqlite3.connect(uri_ro, uri=True)
baris_ro = cr.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
cr.close()
print("Baris terbaca:", baris_ro, "(SALAH! harusnya 5, karena -wal diabaikan)")
print("Hash .db     :", sha(ro), "->", "UTUH" if sha(ro) == hash_awal_db else "BERUBAH")
print("Hash .db-wal :", sha(ro + "-wal") or "HILANG", "->", "UTUH" if sha(ro + "-wal") == hash_awal_wal else "BERUBAH/HILANG")
print("Token di .db :", hitung_token(ro, tokens_hapus), "/ 5")

# 5. UJI 2: Buka dengan koneksi BIASA (default) lalu tutup
print("\n=== 3. UJI KONEKSI BIASA / DEFAULT (salinan_rw.db) ===")
cw = sqlite3.connect(rw)
baris_rw = cw.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
cw.close()
print("Baris terbaca:", baris_rw, "(BENAR, karena SQLite membaca -wal)")
print("Hash .db     :", sha(rw), "->", "UTUH" if sha(rw) == hash_awal_db else "BERUBAH!")
print("Hash .db-wal :", sha(rw + "-wal") or "HILANG (file terhapus!)")
print("Token di .db :", hitung_token(rw, tokens_hapus), "/ 5")

print("\n=== 4. FILE TERSISA DI FOLDER hasil_demo ===")
for f in sorted(os.listdir(folder)):
    print(" -", f)
