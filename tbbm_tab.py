# tbbm_tab.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QTableWidget,
    QTableWidgetItem, QMessageBox, QHeaderView, QFileDialog
)
from PyQt5.QtCore import pyqtSignal
from logger import log_activity
from base_tab import BaseDataTab
from typing import List, Dict, Any, Optional
import pandas as pd

# ... (Kelas ArmadaMobilTangkiDialog tetap sama, tidak perlu diubah)
class ArmadaMobilTangkiDialog(QDialog):
    """
    Dialog untuk mengelola armada mobil tangki untuk TBBM tertentu.
    """
    def __init__(self, armada_data: List[Dict[str, Any]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Armada Mobil Tangki")
        self.setMinimumSize(600, 400)
        self.data_modified = False
        self.armada_data = armada_data
        self._init_ui()
        self.set_armada_data(armada_data)
        log_activity("Dialog 'Armada Mobil Tangki' dibuka.")

    def _init_ui(self):
        layout = QVBoxLayout(self)
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID MT", "Nopol MT", "Kapasitas MT (kL)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)
        button_layout = QHBoxLayout()
        add_button = QPushButton("Tambah Armada")
        delete_button = QPushButton("Hapus Armada")
        button_layout.addWidget(add_button)
        button_layout.addWidget(delete_button)
        layout.addLayout(button_layout)
        save_cancel_layout = QHBoxLayout()
        save_button = QPushButton("Simpan")
        cancel_button = QPushButton("Batal")
        save_cancel_layout.addStretch()
        save_cancel_layout.addWidget(save_button)
        save_cancel_layout.addWidget(cancel_button)
        layout.addLayout(save_cancel_layout)
        add_button.clicked.connect(self.add_row)
        delete_button.clicked.connect(self.delete_row)
        save_button.clicked.connect(self.accept)
        cancel_button.clicked.connect(self.reject)
        self.table.itemChanged.connect(self._mark_as_modified)

    def _mark_as_modified(self):
        self.data_modified = True

    def set_armada_data(self, armada_data: List[Dict[str, Any]]):
        self.table.setRowCount(0)
        self.mt_id_counter = 0
        for armada_item in armada_data:
            id_mt = armada_item.get("id_mt", "")
            if id_mt.startswith("K") and id_mt[1:].isdigit():
                self.mt_id_counter = max(self.mt_id_counter, int(id_mt[1:]))
            row_position = self.table.rowCount()
            self.table.insertRow(row_position)
            id_item = BaseDataTab.create_non_editable_item(id_mt)
            self.table.setItem(row_position, 0, id_item)
            self.table.setItem(row_position, 1, QTableWidgetItem(armada_item.get("nopol_mt", "")))
            self.table.setItem(row_position, 2, QTableWidgetItem(str(armada_item.get("kapasitas_kl", 0.0))))
        self.data_modified = False

    def get_validated_data(self) -> Optional[List[Dict[str, Any]]]:
        armada_list = []
        for r in range(self.table.rowCount()):
            id_item = self.table.item(r, 0)
            nopol_item = self.table.item(r, 1)
            kapasitas_item = self.table.item(r, 2)
            if not all([id_item, nopol_item, kapasitas_item]): continue
            id_mt = id_item.text()
            nopol_mt = nopol_item.text()
            kapasitas_str = kapasitas_item.text()
            if not nopol_mt.strip():
                QMessageBox.warning(self, "Input Tidak Lengkap", f"Nopol MT di baris {r+1} tidak boleh kosong.")
                return None
            try:
                kapasitas_kl = float(kapasitas_str)
                if kapasitas_kl <= 0: raise ValueError
            except (ValueError, TypeError):
                QMessageBox.warning(self, "Input Tidak Valid", f"Kapasitas MT di baris {r+1} harus berupa angka positif.")
                return None
            armada_list.append({"id_mt": id_mt, "nopol_mt": nopol_mt, "kapasitas_kl": kapasitas_kl})
        return armada_list

    def add_row(self):
        self._mark_as_modified()
        row_position = self.table.rowCount()
        self.table.insertRow(row_position)
        self.mt_id_counter += 1
        id_mt = f"K{self.mt_id_counter}"
        id_item = BaseDataTab.create_non_editable_item(id_mt)
        self.table.setItem(row_position, 0, id_item)
        self.table.setItem(row_position, 1, QTableWidgetItem(f"B{1000 + self.mt_id_counter}XYZ"))
        self.table.setItem(row_position, 2, QTableWidgetItem("8.0"))
        self.table.setCurrentCell(row_position, 1)
        self.table.edit(self.table.currentIndex())

    def delete_row(self):
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, "Peringatan", "Pilih baris yang ingin dihapus.")
            return
        reply = QMessageBox.question(self, "Konfirmasi Hapus", f"Hapus {len(selected_rows)} baris armada?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            self._mark_as_modified()
            for index in sorted(selected_rows, reverse=True):
                self.table.removeRow(index.row())

    def accept(self):
        if not self.data_modified:
            super().accept()
            return
        new_data = self.get_validated_data()
        if new_data is not None:
            self.armada_data = new_data
            log_activity("Perubahan data armada divalidasi dan disimpan.")
            super().accept()
        else:
            log_activity("Penyimpanan data armada gagal karena validasi.")

    def reject(self):
        if self.data_modified:
            reply = QMessageBox.question(self, 'Buang Perubahan', "Anda yakin ingin membuang perubahan?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.Yes:
                log_activity("Perubahan data armada dibuang.")
                super().reject()
        else:
            super().reject()


class TBBMTab(BaseDataTab):
    """
    [DIUBAH] Tab QWidget untuk mengelola data TBBM dengan tombol pembaruan peta manual.
    """
    request_map_update = pyqtSignal()

    def __init__(self, parent=None):
        headers = ["ID TBBM", "Nama TBBM", "Koordinat TBBM (lat,long)", "Armada", "Total Kapasitas (kL)"]
        # Panggil __init__ dari BaseDataTab
        super().__init__("Data TBBM", headers, parent)
        
        self.tbbm_data = {}
        self.tbbm_id_counter = 0
        
        # Panggil _init_ui dari parent (BaseDataTab) sudah dilakukan di super().__init__
        # Kita hanya perlu menambahkan ribbon
        self._add_manual_update_ribbon()
        self._setup_table_columns()
        log_activity("Tab 'Data TBBM' diinisialisasi.")

    def _add_manual_update_ribbon(self):
        """[BARU] Menambahkan ribbon dengan tombol pembaruan peta manual."""
        ribbon_layout = QHBoxLayout()
        self.update_map_button = QPushButton("Tampilkan di Peta")
        self.update_map_button.setStyleSheet("background-color: #2196F3; color: white;")
        
        self.load_from_file_button = QPushButton("Muat Data dari File...")
        
        ribbon_layout.addWidget(self.load_from_file_button)
        ribbon_layout.addStretch()
        ribbon_layout.addWidget(self.update_map_button)
        
        # Masukkan ribbon di bagian atas layout utama
        self.layout().insertLayout(0, ribbon_layout)

        # Hubungkan sinyal dari tombol baru
        self.update_map_button.clicked.connect(self.request_map_update.emit)
        self.load_from_file_button.clicked.connect(self.load_data_from_file)

    def _setup_table_columns(self):
        self.table.setColumnWidth(0, 80)
        self.table.setColumnWidth(1, 200)
        self.table.setColumnWidth(2, 250)
        self.table.setColumnWidth(3, 100)
        self.table.setColumnWidth(4, 180)

    def load_data_from_file(self):
        """Membuka dialog file dan memuat data TBBM dari CSV atau Excel."""
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getOpenFileName(self, "Muat Data TBBM dari File", "", 
                                                   "File Data (*.csv *.xlsx);;CSV Files (*.csv);;Excel Files (*.xlsx)", 
                                                   options=options)
        if not file_name:
            return

        try:
            if file_name.endswith('.csv'):
                df = pd.read_csv(file_name)
            else:
                df = pd.read_excel(file_name)

            required_cols = ["Nama TBBM", "Koordinat TBBM (lat,long)"]
            if not all(col in df.columns for col in required_cols):
                QMessageBox.warning(self, "Format File Salah", f"File harus memiliki kolom: {', '.join(required_cols)}")
                return

            reply = QMessageBox.question(self, "Konfirmasi Muat Data", 
                                         "Ini akan menghapus semua data TBBM saat ini. Data armada tidak akan dimuat dari file. Lanjutkan?",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.No:
                return

            self.table.setRowCount(0)
            self.tbbm_data.clear()
            self.tbbm_id_counter = 0

            for index, row in df.iterrows():
                self.add_row(default_name=str(row["Nama TBBM"]), 
                             default_coords=str(row["Koordinat TBBM (lat,long)"]))

            self.get_tbbm_data()
            self.data_changed.emit()
            log_activity(f"Data TBBM berhasil dimuat dari file: {file_name}")
            QMessageBox.information(self, "Berhasil", f"{len(df)} data TBBM berhasil dimuat.")

        except Exception as e:
            QMessageBox.critical(self, "Error Membaca File", f"Terjadi kesalahan saat membaca file:\n{e}")
            log_activity(f"Gagal memuat data TBBM dari file: {e}")

    def _on_item_changed(self, item: QTableWidgetItem):
        if item.column() in [1, 2]:
            self.get_tbbm_data()
            super()._on_item_changed(item)

    def add_row(self, default_name: Optional[str] = None, default_coords: Optional[str] = None):
        row_position = self.table.rowCount()
        self.table.insertRow(row_position)
        
        self.tbbm_id_counter += 1
        id_tbbm = f"T{self.tbbm_id_counter}"
        
        name_to_set = default_name or f"TBBM {self.tbbm_id_counter}"
        coords_to_set = default_coords or "0.0,0.0"

        self.table.setItem(row_position, 0, self.create_non_editable_item(id_tbbm))
        self.table.setItem(row_position, 1, QTableWidgetItem(name_to_set))
        self.table.setItem(row_position, 2, QTableWidgetItem(coords_to_set))

        details_button = QPushButton("Details")
        details_button.clicked.connect(lambda _, r=row_position: self.show_armada_details(r))
        self.table.setCellWidget(row_position, 3, details_button)

        self.table.setItem(row_position, 4, self.create_non_editable_item("0.0", "#f0f0f0"))
        
        self.get_tbbm_data()
        log_activity(f"Baris TBBM baru ditambahkan dengan ID: {id_tbbm}.")
        self.data_changed.emit()

        if not default_name:
            self.table.setCurrentCell(row_position, 1)
            self.table.edit(self.table.currentIndex())

    def _before_row_deleted(self, row_index: int):
        id_tbbm_item = self.table.item(row_index, 0)
        if id_tbbm_item:
            id_tbbm = id_tbbm_item.text()
            if id_tbbm in self.tbbm_data:
                del self.tbbm_data[id_tbbm]
                log_activity(f"Data untuk TBBM ID: {id_tbbm} dihapus dari model.")

    def show_armada_details(self, row: int):
        id_tbbm_item = self.table.item(row, 0)
        if not id_tbbm_item: return
        id_tbbm = id_tbbm_item.text()
        
        current_armada = self.tbbm_data.get(id_tbbm, {}).get("armada", [])
        
        dialog = ArmadaMobilTangkiDialog(current_armada, self)
        if dialog.exec_() == QDialog.Accepted:
            self.tbbm_data[id_tbbm]["armada"] = dialog.armada_data
            self._update_total_capacity_display(row)
            self.data_changed.emit()

    def _update_total_capacity_display(self, row: int):
        id_tbbm_item = self.table.item(row, 0)
        capacity_item = self.table.item(row, 4)
        if not id_tbbm_item or not capacity_item: return

        id_tbbm = id_tbbm_item.text()
        armada = self.tbbm_data.get(id_tbbm, {}).get("armada", [])
        total_kapasitas = sum(item.get("kapasitas_kl", 0.0) for item in armada)
        
        capacity_item.setText(f"{total_kapasitas:.2f}")

    def get_tbbm_data(self) -> Dict[str, Any]:
        updated_data = {}
        for r in range(self.table.rowCount()):
            id_item = self.table.item(r, 0)
            nama_item = self.table.item(r, 1)
            koordinat_item = self.table.item(r, 2)

            if not all([id_item, nama_item, koordinat_item]):
                continue
            
            id_tbbm = id_item.text()
            nama = nama_item.text()
            koordinat_str = koordinat_item.text()
            
            try:
                lat, lon = map(float, koordinat_str.replace(" ", "").split(','))
            except (ValueError, IndexError):
                lat, lon = 0.0, 0.0
                koordinat_item.setText("0.0,0.0")

            existing_armada = self.tbbm_data.get(id_tbbm, {}).get("armada", [])
            updated_data[id_tbbm] = {"nama": nama, "koordinat": {"latitude": lat, "longitude": lon}, "armada": existing_armada}
        
        self.tbbm_data = updated_data
        return self.tbbm_data

    def set_tbbm_data(self, data: Dict[str, Any]):
        self.tbbm_data = data
        self.table.setRowCount(0)
        self.tbbm_id_counter = 0

        sorted_ids = sorted(data.keys(), key=lambda x: int(x[1:]) if x.startswith('T') and x[1:].isdigit() else float('inf'))

        for id_tbbm in sorted_ids:
            tbbm_info = data[id_tbbm]
            row_position = self.table.rowCount()
            self.table.insertRow(row_position)
            
            if id_tbbm.startswith("T") and id_tbbm[1:].isdigit():
                self.tbbm_id_counter = max(self.tbbm_id_counter, int(id_tbbm[1:]))

            self.table.setItem(row_position, 0, self.create_non_editable_item(id_tbbm))
            self.table.setItem(row_position, 1, QTableWidgetItem(tbbm_info.get("nama", "")))
            
            lat = tbbm_info.get("koordinat", {}).get("latitude", 0.0)
            lon = tbbm_info.get("koordinat", {}).get("longitude", 0.0)
            self.table.setItem(row_position, 2, QTableWidgetItem(f"{lat},{lon}"))

            details_button = QPushButton("Details")
            details_button.clicked.connect(lambda _, r=row_position: self.show_armada_details(r))
            self.table.setCellWidget(row_position, 3, details_button)
            
            total_kapasitas = sum(item.get("kapasitas_kl", 0.0) for item in tbbm_info.get("armada", []))
            self.table.setItem(row_position, 4, self.create_non_editable_item(f"{total_kapasitas:.2f}", "#f0f0f0"))
            
        log_activity("Data TBBM berhasil dimuat ke tabel.")
