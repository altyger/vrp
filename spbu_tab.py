# spbu_tab.py
from PyQt5.QtWidgets import QTableWidgetItem, QWidget, QPushButton, QFileDialog, QMessageBox, QHBoxLayout
from PyQt5.QtCore import pyqtSignal
from logger import log_activity
from base_tab import BaseDataTab
from typing import Dict, Any, Optional
import pandas as pd

class SPBUTab(BaseDataTab):
    """
    [DIUBAH] Tab QWidget untuk mengelola data SPBU dengan tombol pembaruan peta manual.
    """
    request_map_update = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None):
        """
        Inisialisasi SPBUTab.
        """
        headers = ["ID SPBU", "Nama SPBU", "Koordinat SPBU (lat,long)", "Demand/Hari (kL)"]
        super().__init__("Data SPBU", headers, parent)
        
        self.spbu_data: Dict[str, Any] = {}
        self.spbu_id_counter: int = 0
        
        self._add_manual_update_ribbon()
        self._setup_table_columns()
        log_activity("Tab 'Data SPBU' diinisialisasi.")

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
        """Mengatur lebar kolom awal untuk tabel."""
        self.table.setColumnWidth(0, 80)
        self.table.setColumnWidth(1, 200)
        self.table.setColumnWidth(2, 250)
        self.table.setColumnWidth(3, 150)

    def load_data_from_file(self):
        """Membuka dialog file dan memuat data dari CSV atau Excel."""
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getOpenFileName(self, "Muat Data SPBU dari File", "", 
                                                   "File Data (*.csv *.xlsx);;CSV Files (*.csv);;Excel Files (*.xlsx)", 
                                                   options=options)
        if not file_name:
            return

        try:
            if file_name.endswith('.csv'):
                df = pd.read_csv(file_name)
            else:
                df = pd.read_excel(file_name)

            # Validasi kolom yang diperlukan
            required_cols = ["Nama SPBU", "Koordinat SPBU (lat,long)", "Demand/Hari (kL)"]
            if not all(col in df.columns for col in required_cols):
                QMessageBox.warning(self, "Format File Salah", f"File harus memiliki kolom: {', '.join(required_cols)}")
                return

            # Konfirmasi sebelum menghapus data lama
            reply = QMessageBox.question(self, "Konfirmasi Muat Data", 
                                         "Ini akan menghapus semua data SPBU saat ini dan menggantinya dengan data dari file. Lanjutkan?",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.No:
                return

            self.table.setRowCount(0)
            self.spbu_data.clear()
            self.spbu_id_counter = 0

            for index, row in df.iterrows():
                self._add_row_from_data(row)

            self.get_spbu_data()
            self.data_changed.emit()
            log_activity(f"Data SPBU berhasil dimuat dari file: {file_name}")
            QMessageBox.information(self, "Berhasil", f"{len(df)} data SPBU berhasil dimuat.")

        except Exception as e:
            QMessageBox.critical(self, "Error Membaca File", f"Terjadi kesalahan saat membaca file:\n{e}")
            log_activity(f"Gagal memuat data SPBU dari file: {e}")

    def _add_row_from_data(self, data_row):
        """Menambahkan baris ke tabel dari objek data (misal, baris pandas)."""
        row_position = self.table.rowCount()
        self.table.insertRow(row_position)

        self.spbu_id_counter += 1
        id_spbu = f"D{self.spbu_id_counter}"
        
        nama_spbu = str(data_row["Nama SPBU"])
        koordinat = str(data_row["Koordinat SPBU (lat,long)"])
        demand = str(data_row["Demand/Hari (kL)"])

        self.table.setItem(row_position, 0, self.create_non_editable_item(id_spbu))
        self.table.setItem(row_position, 1, QTableWidgetItem(nama_spbu))
        self.table.setItem(row_position, 2, QTableWidgetItem(koordinat))
        self.table.setItem(row_position, 3, QTableWidgetItem(demand))

    def _on_item_changed(self, item: QTableWidgetItem):
        """Memperbarui model data internal saat item tabel berubah."""
        self.get_spbu_data()
        super()._on_item_changed(item)

    def add_row(self):
        """Menambahkan baris default baru untuk SPBU."""
        row_position = self.table.rowCount()
        self.table.insertRow(row_position)

        self.spbu_id_counter += 1
        id_spbu = f"D{self.spbu_id_counter}"
        
        self.table.setItem(row_position, 0, self.create_non_editable_item(id_spbu))
        self.table.setItem(row_position, 1, QTableWidgetItem(f"SPBU {self.spbu_id_counter}"))
        self.table.setItem(row_position, 2, QTableWidgetItem("0.0,0.0"))
        self.table.setItem(row_position, 3, QTableWidgetItem("0.0"))

        self.get_spbu_data()
        log_activity(f"Baris SPBU baru ditambahkan dengan ID: {id_spbu}.")
        self.data_changed.emit()

        self.table.setCurrentCell(row_position, 1)
        self.table.edit(self.table.currentIndex())

    def _before_row_deleted(self, row_index: int):
        """Menghapus data SPBU dari model internal sebelum baris dihapus."""
        id_spbu_item = self.table.item(row_index, 0)
        if id_spbu_item:
            id_spbu = id_spbu_item.text()
            if id_spbu in self.spbu_data:
                del self.spbu_data[id_spbu]
                log_activity(f"Data untuk SPBU ID: {id_spbu} dihapus dari model.")

    def get_spbu_data(self) -> Dict[str, Any]:
        """
        Mem-parse seluruh tabel untuk memperbarui kamus spbu_data internal.
        """
        updated_data = {}
        for r in range(self.table.rowCount()):
            id_item = self.table.item(r, 0)
            nama_item = self.table.item(r, 1)
            koordinat_item = self.table.item(r, 2)
            demand_item = self.table.item(r, 3)

            if not all([id_item, nama_item, koordinat_item, demand_item]):
                continue

            id_spbu = id_item.text()
            nama = nama_item.text()
            
            try:
                lat, lon = map(float, koordinat_item.text().replace(" ", "").split(','))
                koordinat = {"latitude": lat, "longitude": lon}
            except (ValueError, IndexError):
                koordinat = {"latitude": 0.0, "longitude": 0.0}
                koordinat_item.setText("0.0,0.0")

            try:
                demand = float(demand_item.text())
            except ValueError:
                demand = 0.0
                demand_item.setText("0.0")

            updated_data[id_spbu] = {"nama": nama, "koordinat": koordinat, "demand_per_day": demand}
            
        self.spbu_data = updated_data
        return self.spbu_data

    def set_spbu_data(self, data: Dict[str, Any]):
        """Mengisi tabel dengan data SPBU yang diberikan."""
        self.spbu_data = data
        self.table.setRowCount(0)
        self.spbu_id_counter = 0

        sorted_ids = sorted(data.keys(), key=lambda x: int(x[1:]) if x.startswith('D') and x[1:].isdigit() else float('inf'))

        for id_spbu in sorted_ids:
            spbu_info = data[id_spbu]
            row_position = self.table.rowCount()
            self.table.insertRow(row_position)

            if id_spbu.startswith("D") and id_spbu[1:].isdigit():
                self.spbu_id_counter = max(self.spbu_id_counter, int(id_spbu[1:]))

            self.table.setItem(row_position, 0, self.create_non_editable_item(id_spbu))
            self.table.setItem(row_position, 1, QTableWidgetItem(spbu_info.get("nama", "")))
            
            lat = spbu_info.get("koordinat", {}).get("latitude", 0.0)
            lon = spbu_info.get("koordinat", {}).get("longitude", 0.0)
            self.table.setItem(row_position, 2, QTableWidgetItem(f"{lat},{lon}"))
            
            demand = spbu_info.get("demand_per_day", 0.0)
            self.table.setItem(row_position, 3, QTableWidgetItem(str(demand)))
            
        log_activity("Data SPBU berhasil dimuat ke tabel.")
