import streamlit as st
import database
import storage
from auth import require_role


def render():
    require_role("ADMIN")

    st.header("Manajemen Dataset")

    uploaded_file = st.file_uploader(
        "Upload dataset",
        type=["csv", "xlsx", "xls", "xlsm"]
    )

    if uploaded_file is not None:
        if st.button("Simpan Dataset"):
            try:
                uploaded_file.seek(0)
                storage_path = storage.save_dataset(
                    uploaded_file.name,
                    uploaded_file.getvalue()
                )

                database.add_dataset(
                    uploaded_file.name,
                    storage_path
                )

                st.success("Dataset berhasil disimpan.")
                st.rerun()

            except Exception as error:
                st.error(f"Gagal menyimpan dataset: {error}")

    st.subheader("Dataset tersimpan")

    datasets = database.list_datasets()

    if not datasets:
        st.info("Belum ada dataset.")
        return

    for dataset in datasets:
        col1, col2 = st.columns([4, 1])

        with col1:
            st.write(dataset["filename"])

        with col2:
            if st.button("Hapus", key=f"hapus_{dataset['id']}"):
                try:
                    database.delete_dataset(dataset["id"])
                    st.success("Dataset berhasil dihapus.")
                    st.rerun()
                except Exception as error:
                    st.error(f"Gagal menghapus: {error}") ini isi codingan
