from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

print("ROOT:", ROOT_DIR)
print("AUTH:", (ROOT_DIR / "auth.py").exists())
print("DATABASE:", (ROOT_DIR / "database.py").exists())
print("CORE:", (ROOT_DIR / "core.py").exists())
print("STORAGE:", (ROOT_DIR / "storage.py").exists())
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from fpdf import FPDF

import core
import database
import storage
from auth import (
    configuration_ready,
    current_user,
    login,
    logout,
    require_role,
)
from dashboard_pages import dataset_management


st.set_page_config(
    page_title="Dashboard Kependudukan DKI Jakarta",
    page_icon="📊",
    layout="wide",
)


def render_admin_login() -> None:
    st.sidebar.subheader("Login ADMIN")
    if not configuration_ready():
        st.sidebar.error("Konfigurasi akun ADMIN belum lengkap atau tidak valid.")
        return
    with st.sidebar.form("admin_login_form"):
        username = st.text_input("Username", key="admin_login_username")
        password = st.text_input(
            "Password", type="password", key="admin_login_password"
        )
        submitted = st.form_submit_button("Masuk sebagai ADMIN")
    if submitted:
        if login(username.strip(), password):
            st.rerun()
        st.sidebar.error("Username atau password salah.")


user = current_user()
require_role("ADMIN", "VIEWER")

try:
    database.init_db()
    datasets = database.list_datasets()
except Exception as error:
    st.error(f"Gagal mengakses penyimpanan dataset: {error}")
    st.stop()

st.sidebar.title("📊 Dashboard Kependudukan")
st.sidebar.write(f"Pengguna: **{user['username']}**")
st.sidebar.write(f"Role: **{user['role']}**")
if user["role"] == "ADMIN":
    if st.sidebar.button("Keluar"):
        logout()
        st.rerun()
else:
    render_admin_login()
pages = ["Dashboard", "EDA", "Insight"]
if user["role"] == "ADMIN":
    pages.append("Manajemen Dataset")
if "_redirect_page" in st.session_state:
    st.session_state["page"] = st.session_state.pop("_redirect_page")
if "_pending_active_dataset_id" in st.session_state:
    st.session_state["active_dataset_id"] = st.session_state.pop(
        "_pending_active_dataset_id"
    )
if st.session_state.get("page") not in pages:
    st.session_state["page"] = "Dashboard"
page = st.sidebar.radio("Menu", pages, key="page")

dataset_ids = [dataset["id"] for dataset in datasets]
if st.session_state.get("active_dataset_id") not in dataset_ids:
    st.session_state["active_dataset_id"] = ""
if datasets:
    dataset_by_id = {dataset["id"]: dataset for dataset in datasets}
    active_dataset_id = st.sidebar.selectbox(
        "Pilih dataset",
        options=[""] + dataset_ids,
        format_func=lambda dataset_id: (
            "Pilih dataset..."
            if not dataset_id
            else dataset_by_id[dataset_id]["filename"]
        ),
        key="active_dataset_id",
    )
else:
    active_dataset_id = ""
    st.sidebar.caption("Belum ada dataset tersimpan.")

active_dataset = dataset_by_id.get(active_dataset_id) if datasets else None
if active_dataset:
    st.sidebar.caption(f"Diunggah (UTC): {active_dataset['uploaded_at']}")

if page == "Manajemen Dataset":
    dataset_management.render()
    st.stop()

if active_dataset is None:
    if page == "Dashboard":
        st.header("Dashboard Kependudukan DKI Jakarta")
    elif page == "EDA":
        st.header("Exploratory Data Analysis")
    else:
        st.header("Insight & Rekomendasi")
    if user["role"] == "ADMIN":
        st.info(
            "Pilih dataset tersimpan melalui menu di samping, atau unggah dataset "
            "melalui Manajemen Dataset."
        )
    elif datasets:
        st.info("Pilih dataset tersimpan melalui menu di samping.")
    else:
        st.info("Belum ada dataset. Hubungi admin untuk menambahkan dataset.")
    st.stop()

try:
    active_dataset = database.get_dataset(active_dataset_id)
    if active_dataset is None:
        st.session_state["active_dataset_id"] = ""
        st.rerun()
    source = storage.load_dataset(active_dataset["storage_path"])
    raw_data = core.read_dataset(active_dataset["filename"], source)
    df, cleaning_report = core.clean(raw_data)
except Exception as error:
    st.error(f"Gagal memuat dataset '{active_dataset['filename']}': {error}")
    st.stop()

# ---------- Filter ----------
ymin, ymax = int(df.tahun.min()), int(df.tahun.max())
yr = st.sidebar.slider("Periode", ymin, ymax, (ymin, ymax)) if ymin < ymax else (ymin, ymax)
kota = st.sidebar.multiselect(
    "Kota administrasi", sorted(df.kota_adm.unique()), default=sorted(df.kota_adm.unique())
)
kec_opts = sorted(df[df.kota_adm.isin(kota)].kecamatan.unique())
kec = st.sidebar.multiselect("Kecamatan", kec_opts, default=kec_opts)
d = df[df.tahun.between(*yr) & df.kota_adm.isin(kota) & df.kecamatan.isin(kec)]
if d.empty:
    st.warning("Tidak ada data untuk filter ini.")
    st.stop()
cur = d[d.tahun == d.tahun.max()]
K = core.kpis(d)


def pdf_report() -> bytes:
    require_role("ADMIN")
    report = FPDF()
    report.add_page()
    report.set_font("Helvetica", "B", 14)
    report.cell(
        0,
        10,
        "Laporan Kependudukan DKI Jakarta",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    report.set_font("Helvetica", size=10)
    report.cell(
        0,
        6,
        f"Dataset: {active_dataset['filename']}",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    for key, value in K.items():
        formatted = f"{value:,.2f}" if isinstance(value, float) else f"{value:,}"
        report.cell(0, 6, f"{key}: {formatted}", new_x="LMARGIN", new_y="NEXT")
    report.ln(3)
    for title, insight, recommendation in core.insights(d):
        report.set_font("Helvetica", "B", 10)
        report.multi_cell(
            0,
            6,
            title.encode("latin-1", "replace").decode("latin-1"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        report.set_font("Helvetica", size=9)
        report.multi_cell(
            0,
            5,
            (insight + "\nRekomendasi: " + recommendation)
            .encode("latin-1", "replace")
            .decode("latin-1"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        report.ln(1)
    return bytes(report.output())


def filtered_csv() -> bytes:
    require_role("ADMIN")
    return d.to_csv(index=False).encode("utf-8")


# ---------- Dashboard ----------
if page == "Dashboard":
    st.header("Dashboard Kependudukan DKI Jakarta")
    st.caption(
        f"Dataset: {active_dataset['filename']} · "
        f"Diunggah (UTC): {active_dataset['uploaded_at']}"
    )
    columns = st.columns(5)
    columns[0].metric(
        "Total penduduk",
        f"{K['Total penduduk']:,.0f}",
        f"{K['Pertumbuhan YoY (%)']:.2f}% YoY"
        if not np.isnan(K["Pertumbuhan YoY (%)"])
        else None,
    )
    columns[1].metric("Jumlah kelurahan", K["Jumlah kelurahan"])
    columns[2].metric(
        "Kepadatan rata-rata",
        f"{K['Kepadatan rata-rata (jiwa/km²)']:,.0f}/km²",
    )
    columns[3].metric("Lansia 60+", f"{K['Penduduk lansia 60+ (%)']:.1f}%")
    columns[4].metric("Rasio ketergantungan", f"{K['Rasio ketergantungan']:.1f}")
    st.caption(f"Angka KPI untuk tahun {K['Tahun']}.")

    a, b = st.columns(2)
    with a:
        st.subheader("Kelurahan mana yang paling padat?")
        top = cur.nlargest(10, "kepadatan").sort_values("kepadatan")
        st.plotly_chart(
            px.bar(top, x="kepadatan", y="kelurahan", color="kota_adm", orientation="h"),
            use_container_width=True,
        )
    with b:
        st.subheader("Komposisi usia (piramida penduduk)")
        age_data = [
            (core.AGE_LABEL[age], cur[f"l_{age}"].sum(), cur[f"p_{age}"].sum())
            for age in core.AGE
        ]
        pyramid = go.Figure()
        pyramid.add_bar(
            y=[row[0] for row in age_data],
            x=[-row[1] for row in age_data],
            orientation="h",
            name="Laki-laki",
        )
        pyramid.add_bar(
            y=[row[0] for row in age_data],
            x=[row[2] for row in age_data],
            orientation="h",
            name="Perempuan",
        )
        pyramid.update_layout(barmode="relative", xaxis_title="Jiwa (laki-laki negatif)")
        st.plotly_chart(pyramid, use_container_width=True)
    a, b = st.columns(2)
    with a:
        st.subheader("Tren penduduk per kota")
        trend = d.groupby(["tahun", "kota_adm"], as_index=False).total.sum()
        st.plotly_chart(
            px.line(trend, x="tahun", y="total", color="kota_adm", markers=True),
            use_container_width=True,
        )
    with b:
        st.subheader("Distribusi kepadatan")
        st.plotly_chart(px.histogram(cur, x="kepadatan", nbins=15), use_container_width=True)
    a, b = st.columns(2)
    with a:
        st.subheader("Kepadatan per kota (boxplot)")
        st.plotly_chart(
            px.box(cur, x="kota_adm", y="kepadatan", points="all"),
            use_container_width=True,
        )
    with b:
        st.subheader("Luas wilayah vs penduduk (scatter)")
        st.plotly_chart(
            px.scatter(
                cur,
                x="luas_km2",
                y="total",
                color="kota_adm",
                hover_name="kelurahan",
                size="kepadatan",
            ),
            use_container_width=True,
        )
    if {"lat", "lon"} <= set(cur.columns) and cur[["lat", "lon"]].notna().all().all():
        st.subheader("Peta kepadatan kelurahan")
        map_figure = px.scatter_map(
            cur,
            lat="lat",
            lon="lon",
            size="total",
            color="kepadatan",
            hover_name="kelurahan",
            zoom=10,
            height=500,
            color_continuous_scale="YlOrRd",
        )
        map_figure.update_layout(
            map_style="open-street-map", margin=dict(l=0, r=0, t=0, b=0)
        )
        st.plotly_chart(map_figure, use_container_width=True)
    if user["role"] == "ADMIN":
        st.subheader("Ekspor")
        e1, e2 = st.columns(2)
        e1.download_button(
            "⬇ CSV (data terfilter)",
            filtered_csv(),
            "kependudukan_terfilter.csv",
            "text/csv",
        )
        e2.download_button(
            "⬇ PDF (KPI + insight)",
            pdf_report(),
            "laporan.pdf",
            "application/pdf",
        )

# ---------- EDA ----------
elif page == "EDA":
    st.header("Exploratory Data Analysis")
    st.caption(f"Dataset: {active_dataset['filename']}")
    columns = [
        "total",
        "luas_km2",
        "kepadatan",
        "rasio_jk",
        "pct_lansia",
        "rasio_ketergantungan",
    ]
    st.subheader("Statistik deskriptif")
    st.dataframe(cur[columns].describe().T.round(2), use_container_width=True)
    st.subheader("Outlier (aturan IQR 1,5×)")
    variable = st.selectbox("Variabel", columns, index=2)
    q1, q3 = cur[variable].quantile([0.25, 0.75])
    iqr = q3 - q1
    outliers = cur[
        (cur[variable] < q1 - 1.5 * iqr) | (cur[variable] > q3 + 1.5 * iqr)
    ]
    st.write(
        f"Batas: {q1 - 1.5 * iqr:,.1f} – {q3 + 1.5 * iqr:,.1f}. "
        f"Outlier: **{len(outliers)}** dari {len(cur)} kelurahan."
    )
    st.plotly_chart(
        px.box(cur, y=variable, points="all", hover_name="kelurahan"),
        use_container_width=True,
    )
    if len(outliers):
        st.dataframe(
            outliers[["kota_adm", "kelurahan", variable]],
            use_container_width=True,
        )
    st.subheader("Matriks korelasi")
    st.plotly_chart(
        px.imshow(
            cur[columns].corr().round(2),
            text_auto=True,
            color_continuous_scale="RdBu_r",
            zmin=-1,
            zmax=1,
        ),
        use_container_width=True,
    )
    st.caption("Korelasi menunjukkan keterhubungan, bukan sebab-akibat.")

# ---------- Insight ----------
else:
    st.header("Insight & Rekomendasi")
    st.caption(f"Dataset: {active_dataset['filename']}")
    for index, (title, insight, recommendation) in enumerate(core.insights(d), 1):
        with st.container(border=True):
            st.markdown(f"**{index}. {title}**")
            st.write(insight)
            st.info("💡 " + recommendation)
    if user["role"] == "ADMIN":
        st.download_button(
            "⬇ PDF laporan",
            pdf_report(),
            "laporan.pdf",
            "application/pdf",
        )
