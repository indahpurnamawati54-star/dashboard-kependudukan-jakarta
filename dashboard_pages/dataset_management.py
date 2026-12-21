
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
            dataset_id = storage.new_dataset_id()
            filename = storage.original_filename(uploaded_file.name)
            storage_path = None

            try:
                storage_path = storage.save_dataset(
                    dataset_id,
                    filename,
                    uploaded_file.getvalue()
                )

                database.add_dataset(
                    dataset_id,
                    filename,
                    storage_path
                )

                st.success("Dataset berhasil disimpan.")
                st.rerun()

            except Exception as error:
                if storage_path:
                    try:
                        storage.remove_saved_file(storage_path)
                    except Exception:
                        pass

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
                    storage.delete_dataset_file(
                        dataset["storage_path"]
                    )

                    database.remove_dataset(dataset["id"])

                    st.success("Dataset berhasil dihapus.")
                    st.rerun()

                except Exception as error:
                    st.error(f"Gagal menghapus dataset: {error}")
