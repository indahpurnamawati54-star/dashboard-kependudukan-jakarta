"""Pengolahan data: data contoh, pembersihan (Pandas), fitur turunan, insight."""
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

AGE = ["0_14", "15_29", "30_44", "45_59", "60_plus"]
AGE_LABEL = {"0_14": "0-14", "15_29": "15-29", "30_44": "30-44", "45_59": "45-59", "60_plus": "60+"}
KEYS = ["tahun", "kota_adm", "kecamatan", "kelurahan", "luas_km2"]
REQ = KEYS + [f"{s}_{a}" for s in ("l", "p") for a in AGE]
NUM = ["luas_km2"] + REQ[5:]
SUPPORTED_DATASET_SUFFIXES = {".csv", ".xlsx", ".xls", ".xlsm"}
WIL = {  # kota: (lat, lon, {kecamatan: [kelurahan]})
 "Jakarta Pusat": (-6.186, 106.834, {"Tanah Abang": ["Bendungan Hilir", "Kebon Melati", "Petamburan"], "Johar Baru": ["Galur", "Tanah Tinggi", "Kampung Rawa"]}),
 "Jakarta Utara": (-6.138, 106.863, {"Koja": ["Tugu Utara", "Lagoa", "Rawa Badak Selatan"], "Cilincing": ["Kalibaru", "Semper Barat", "Sukapura"]}),
 "Jakarta Barat": (-6.168, 106.764, {"Tambora": ["Jembatan Besi", "Duri Selatan", "Krendang"], "Cengkareng": ["Kapuk", "Duri Kosambi", "Rawa Buaya"]}),
 "Jakarta Selatan": (-6.261, 106.810, {"Tebet": ["Menteng Dalam", "Manggarai", "Kebon Baru"], "Kebayoran Baru": ["Senayan", "Gandaria Utara", "Pulo"]}),
 "Jakarta Timur": (-6.225, 106.900, {"Matraman": ["Pal Meriam", "Kayu Manis", "Utan Kayu Utara"], "Cakung": ["Rawa Terate", "Jatinegara", "Penggilingan"]}),
}

def sample_data() -> pd.DataFrame:
    """DATA SINTETIS untuk demo. Ganti dengan CSV dari data.jakarta.go.id (format sama)."""
    rng = np.random.default_rng(42)
    rows = []
    for kota, (la, lo, kecs) in WIL.items():
        for kec, kels in kecs.items():
            for kel in kels:
                luas = round(rng.uniform(1.0, 6.0), 2)
                dens = rng.uniform(8000, 40000)
                share = rng.dirichlet([22, 24, 22, 18, 10 + rng.uniform(0, 8)])
                lat, lon = la + rng.normal(0, .02), lo + rng.normal(0, .02)
                for i, th in enumerate(range(2020, 2025)):
                    tot = dens * luas * (1 + rng.normal(.005, .008)) ** i
                    sex = rng.uniform(.49, .51)
                    r = {"tahun": th, "kota_adm": kota, "kecamatan": kec, "kelurahan": kel,
                         "luas_km2": luas, "lat": lat, "lon": lon}
                    for j, a in enumerate(AGE):
                        r[f"l_{a}"] = int(tot * share[j] * sex)
                        r[f"p_{a}"] = int(tot * share[j] * (1 - sex))
                    rows.append(r)
    return pd.DataFrame(rows)


def read_dataset(filename: str, content: bytes) -> pd.DataFrame:
    """Parse a supported uploaded dataset without relying on its original path."""
    suffix = Path(filename).suffix.lower()
    stream = BytesIO(content)
    if suffix == ".csv":
        return pd.read_csv(stream)
    if suffix in SUPPORTED_DATASET_SUFFIXES - {".csv"}:
        return pd.read_excel(stream)
    raise ValueError("Format file tidak didukung. Pilih CSV atau file Excel.")


def clean(df: pd.DataFrame):
    """Pipeline: nama kolom -> duplikat -> tipe data -> missing value -> fitur turunan."""
    rep = {"baris_awal": len(df)}
    df = df.copy()
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    miss = [c for c in REQ if c not in df.columns]
    if miss:
        raise ValueError("Kolom wajib tidak ditemukan: " + ", ".join(miss))
    for c in ["kota_adm", "kecamatan", "kelurahan"]:
        df[c] = df[c].astype("string").str.strip().str.title()
    rep["duplikat_dihapus"] = int(df.duplicated().sum())
    df = df.drop_duplicates()
    df["tahun"] = pd.to_numeric(df["tahun"], errors="coerce")
    for c in NUM + ["lat", "lon"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    rep["missing_sebelum"] = int(df[NUM].isna().sum().sum())
    n = len(df)
    df = df.dropna(subset=["tahun", "kota_adm", "kecamatan", "kelurahan"])
    rep["baris_dibuang_tanpa_kunci"] = n - len(df)
    df["tahun"] = df["tahun"].astype(int)
    for c in NUM:  # isi median per kelurahan, sisanya median global
        df[c] = df[c].fillna(df.groupby("kelurahan")[c].transform("median")).fillna(df[c].median())
    df = df[df["luas_km2"] > 0]
    L = df[[f"l_{a}" for a in AGE]].sum(axis=1); P = df[[f"p_{a}" for a in AGE]].sum(axis=1)
    df["laki_laki"], df["perempuan"] = L, P
    df["total"] = L + P
    df["kepadatan"] = df["total"] / df["luas_km2"]
    df["rasio_jk"] = L / P * 100
    old = df["l_60_plus"] + df["p_60_plus"]
    kid = df["l_0_14"] + df["p_0_14"]
    prod = df["total"] - old - kid
    df["pct_lansia"] = old / df["total"] * 100
    df["rasio_ketergantungan"] = (kid + old) / prod * 100
    rep["baris_akhir"] = len(df)
    return df.reset_index(drop=True), rep

def kpis(d: pd.DataFrame) -> dict:
    th = d["tahun"].max()
    cur = d[d.tahun == th]
    prev = d[d.tahun == th - 1]
    g = (cur.total.sum() / prev.total.sum() - 1) * 100 if len(prev) and prev.total.sum() else np.nan
    return {"Tahun": th, "Total penduduk": cur.total.sum(), "Jumlah kelurahan": cur.kelurahan.nunique(),
            "Kepadatan rata-rata (jiwa/km²)": cur.total.sum() / cur.luas_km2.sum(),
            "Pertumbuhan YoY (%)": g, "Penduduk lansia 60+ (%)": cur.pct_lansia.mean(),
            "Rasio ketergantungan": cur.rasio_ketergantungan.mean()}

def insights(d: pd.DataFrame):
    """3-5 temuan dengan angka + rekomendasi (bahasa 'berhubungan', bukan 'menyebabkan')."""
    cur = d[d.tahun == d.tahun.max()]
    out = []
    top = cur.nlargest(3, "kepadatan")
    out.append(("Kepadatan terpusat di beberapa kelurahan",
        f"Tiga kelurahan terpadat: " + "; ".join(f"{r.kelurahan} ({r.kepadatan:,.0f} jiwa/km²)" for r in top.itertuples()) +
        f". Median kepadatan seluruh kelurahan {cur.kepadatan.median():,.0f} jiwa/km².",
        "Prioritaskan layanan dasar (air bersih, sanitasi, ruang terbuka) di kelurahan terpadat."))
    k = cur.groupby("kota_adm").kepadatan.mean().sort_values(ascending=False)
    out.append(("Kesenjangan antar kota administrasi",
        f"{k.index[0]} memiliki rata-rata kepadatan tertinggi ({k.iloc[0]:,.0f}), {k.iloc[0]/k.iloc[-1]:.1f}x dibanding {k.index[-1]} ({k.iloc[-1]:,.0f}).",
        "Alokasi anggaran per kapita perlu mempertimbangkan perbedaan kepadatan antar wilayah."))
    r = cur[["kepadatan", "pct_lansia"]].corr().iloc[0, 1]
    arah = "lebih tinggi" if r > 0 else "lebih rendah"
    out.append(("Kepadatan dan proporsi lansia",
        f"Korelasi kepadatan dengan persentase lansia r = {r:.2f}; kelurahan padat cenderung punya proporsi lansia {arah}. "
        "Ini hubungan statistik, bukan bukti sebab-akibat.",
        "Telaah lebih lanjut dengan data tambahan (migrasi, harga hunian) sebelum menyimpulkan penyebab."))
    kt = cur.rasio_ketergantungan.mean()
    out.append(("Struktur usia dan beban penduduk produktif",
        f"Rasio ketergantungan rata-rata {kt:.1f}: tiap 100 penduduk usia 15-59 berhubungan dengan {kt:.0f} penduduk usia 0-14 dan 60+. "
        f"Proporsi lansia rata-rata {cur.pct_lansia.mean():.1f}%.",
        "Siapkan layanan kesehatan lansia di kelurahan dengan proporsi 60+ di atas rata-rata."))
    a = d.groupby("tahun").total.sum()
    if len(a) > 1:
        cg = ((a.iloc[-1] / a.iloc[0]) ** (1 / (len(a) - 1)) - 1) * 100
        out.append(("Tren pertumbuhan penduduk",
            f"Total penduduk {a.index[0]}-{a.index[-1]} berubah dari {a.iloc[0]:,.0f} menjadi {a.iloc[-1]:,.0f} (CAGR {cg:.2f}% per tahun).",
            "Gunakan proyeksi pertumbuhan ini untuk perencanaan kapasitas sekolah dan puskesmas."))
    return out
