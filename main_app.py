# main_app.py
import sys
import json
import os
import numpy as np # [BARU] Diperlukan untuk memeriksa cache
from PyQt5.QtWidgets import (QApplication, QMainWindow, QTabWidget, QVBoxLayout, 
                             QWidget, QHBoxLayout, QPushButton, QFileDialog, 
                             QMessageBox, QProgressDialog, QLabel, QComboBox, QCheckBox)
from PyQt5.QtCore import Qt, QCoreApplication, QThread
from logger import log_activity
from typing import Dict, Any, Optional

# Impor kelas tab dan worker
from tbbm_tab import TBBMTab
from spbu_tab import SPBUTab
from process_logic import ProcessWorker # Akan menggunakan versi yang diperbarui
from output_tab import OutputTab
from map_tab import MapTab
from graph_utils import build_road_graph

# --- Constants ---
APP_NAME = "Cluster Sim"
TMP_DIR = "tmp"
SIMULATION_DIR = "simulation"
ROAD_DATA_DIR = os.path.join(TMP_DIR, "road_data")
TEMP_DATA_FILE = os.path.join(TMP_DIR, "app_state.json")
DEFAULT_TBBM_DATA = {"T1": {"nama": "TBBM Default", "koordinat": {"latitude": 0.0, "longitude": 0.0}, "armada": []}}
DEFAULT_APP_DATA = {"tbbm_data": DEFAULT_TBBM_DATA, "spbu_data": {}, "road_data_path": None}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        log_activity("Aplikasi Cluster Sim dimulai.")
        self.setWindowTitle(APP_NAME)
        self.setGeometry(100, 100, 1200, 800)

        self.current_project_file: Optional[str] = None
        self.data_modified: bool = False
        self.road_data: Optional[Dict[str, Any]] = None
        self.road_graph = None
        self.processing_thread: Optional[QThread] = None
        self.process_worker: Optional[ProcessWorker] = None
        self.road_data_path: Optional[str] = None

        self._init_ui()
        self._connect_signals()
        
        self.load_app_state()
        self.update_all_tabs_except_map()
        self._update_analysis_button_state() # [BARU] Periksa status cache saat startup
        self.showMaximized()

    def _init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        ribbon_layout = self._create_ribbon()
        main_layout.addLayout(ribbon_layout)

        self.tab_widget = QTabWidget()
        self.tbbm_tab = TBBMTab()
        self.spbu_tab = SPBUTab()
        self.output_tab = OutputTab()
        self.map_tab = MapTab()

        self.tab_widget.addTab(self.tbbm_tab, "Data TBBM")
        self.tab_widget.addTab(self.spbu_tab, "Data SPBU")
        self.tab_widget.addTab(self.output_tab, "Output & Hasil")
        self.tab_widget.addTab(self.map_tab, "Peta")
        
        main_layout.addWidget(self.tab_widget)

    def _create_ribbon(self) -> QHBoxLayout:
        ribbon_layout = QHBoxLayout()
        ribbon_layout.setAlignment(Qt.AlignLeft)
        
        self.save_button = QPushButton("Simpan Proyek")
        self.save_as_button = QPushButton("Simpan Sebagai...")
        self.open_button = QPushButton("Buka Proyek")
        self.load_road_data_button = QPushButton("Muat Data Jalan (GeoJSON)")
        self.reset_data_button = QPushButton("Reset Data")
        
        self.tbbm_selection_label = QLabel("Pilih TBBM untuk Analisis:")
        self.tbbm_selection_combo = QComboBox()
        self.tbbm_selection_combo.setMinimumWidth(150)

        # --- [DIUBAH] Tombol proses dipecah menjadi dua ---
        self.force_recalc_checkbox = QCheckBox("Hitung Ulang Matriks")
        self.calc_matrix_button = QPushButton("1. Hitung Matriks Jarak")
        self.calc_matrix_button.setStyleSheet("background-color: #f44336; color: white;")
        
        self.run_analysis_button = QPushButton("2. Jalankan Analisis")
        self.run_analysis_button.setStyleSheet("background-color: #4CAF50; color: white;")
        self.run_analysis_button.setEnabled(False) # Awalnya nonaktif
        # --- Akhir Perubahan ---

        buttons = [self.open_button, self.save_button, self.save_as_button, 
                   self.load_road_data_button, self.reset_data_button]
        for btn in buttons:
            ribbon_layout.addWidget(btn)
            
        ribbon_layout.addStretch()
        
        ribbon_layout.addWidget(self.tbbm_selection_label)
        ribbon_layout.addWidget(self.tbbm_selection_combo)
        ribbon_layout.addWidget(self.force_recalc_checkbox)
        ribbon_layout.addWidget(self.calc_matrix_button)
        ribbon_layout.addWidget(self.run_analysis_button)
        
        return ribbon_layout

    def _connect_signals(self):
        self.open_button.clicked.connect(self.open_project_action)
        self.save_button.clicked.connect(self.save_project_action)
        self.save_as_button.clicked.connect(self.save_as_project_action)
        self.reset_data_button.clicked.connect(self.reset_application_data)
        
        # [DIUBAH] Hubungkan sinyal tombol baru
        self.calc_matrix_button.clicked.connect(self.calculate_matrix_action)
        self.run_analysis_button.clicked.connect(self.run_analysis_action)
        
        self.load_road_data_button.clicked.connect(self.load_road_data_action)
        
        self.tbbm_tab.data_changed.connect(self.mark_as_modified)
        self.spbu_tab.data_changed.connect(self.mark_as_modified)
        self.spbu_tab.data_changed.connect(self._update_analysis_button_state) # Periksa cache jika data SPBU berubah
        
        self.tbbm_tab.request_map_update.connect(self.handle_manual_map_update)
        self.spbu_tab.request_map_update.connect(self.handle_manual_map_update)
        
        self.tab_widget.currentChanged.connect(self.on_tab_changed)

    def mark_as_modified(self):
        if not self.data_modified:
            self.data_modified = True
            self.setWindowTitle(f"{APP_NAME}*")
        self.update_output_with_input_data()
        self.update_tbbm_selection_combo()

    def on_tab_changed(self, index: int):
        if hasattr(self, 'previous_tab_index') and self.previous_tab_index == self.tab_widget.indexOf(self.map_tab):
            self.map_tab.save_map_view_state()
        self.previous_tab_index = index

    def update_all_tabs_except_map(self):
        self.update_output_with_input_data()
        self.update_tbbm_selection_combo()

    def update_tbbm_selection_combo(self):
        self.tbbm_selection_combo.clear()
        tbbm_data = self.tbbm_tab.get_tbbm_data()
        if tbbm_data:
            for tbbm_id, info in tbbm_data.items():
                self.tbbm_selection_combo.addItem(f"{info['nama']} ({tbbm_id})", tbbm_id)
        else:
            self.tbbm_selection_combo.addItem("Tidak ada TBBM", None)

    def update_output_with_input_data(self):
        road_path_display = self.road_data_path if self.road_data_path else "Data jalan belum dimuat"
        self.output_tab.set_input_data_text(
            self.tbbm_tab.get_tbbm_data(),
            self.spbu_tab.get_spbu_data(),
            road_path_display
        )

    def update_map_tab_with_current_data(self, cluster_assignments=None, generated_routes=None):
        selected_tbbm_id = self.tbbm_selection_combo.currentData()
        all_tbbm_data = self.tbbm_tab.get_tbbm_data()
        
        self.map_tab.set_data(
            all_tbbm_data,
            self.spbu_tab.get_spbu_data(),
            self.road_data,
            cluster_assignments,
            generated_routes,
            selected_tbbm_id
        )

    def handle_manual_map_update(self):
        log_activity("Menerima permintaan pembaruan peta manual.")
        self.update_map_tab_with_current_data()
        self.tab_widget.setCurrentWidget(self.map_tab)

    # --- [BARU] Logika untuk memecah proses ---

    def _get_cache_path(self) -> Optional[str]:
        """Mendapatkan path file cache matriks berdasarkan jumlah SPBU."""
        spbu_data = self.spbu_tab.get_spbu_data()
        if not spbu_data:
            return None
        
        num_spbu = len(spbu_data)
        use_road_str = "road" if self.road_graph else "haversine"
        cache_filename = f"dist_matrix_{num_spbu}_{use_road_str}.npy"
        return os.path.join(TMP_DIR, cache_filename)

    def _update_analysis_button_state(self):
        """Mengaktifkan atau menonaktifkan tombol analisis berdasarkan keberadaan cache."""
        cache_path = self._get_cache_path()
        if cache_path and os.path.exists(cache_path):
            self.run_analysis_button.setEnabled(True)
            self.run_analysis_button.setToolTip("Cache matriks jarak ditemukan. Siap untuk analisis.")
            log_activity(f"Cache ditemukan: {cache_path}. Tombol analisis diaktifkan.")
        else:
            self.run_analysis_button.setEnabled(False)
            self.run_analysis_button.setToolTip("Hitung matriks jarak terlebih dahulu untuk mengaktifkan tombol ini.")
            log_activity("Cache tidak ditemukan. Tombol analisis dinonaktifkan.")

    def calculate_matrix_action(self):
        """Memulai proses untuk menghitung matriks jarak saja."""
        if self.processing_thread and self.processing_thread.isRunning():
            QMessageBox.warning(self, "Proses Berjalan", "Proses lain sedang berjalan. Harap tunggu.")
            return

        spbu_data = self.spbu_tab.get_spbu_data()
        if not spbu_data:
            QMessageBox.warning(self, "Data Tidak Lengkap", "Harap masukkan data SPBU.")
            return
            
        if not self.road_graph:
            reply = QMessageBox.question(self, "Tidak Ada Data Jalan", 
                                         "Data jalan belum dimuat. Proses akan menggunakan jarak garis lurus (Haversine). Lanjutkan?",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.No:
                return

        self.calc_matrix_button.setEnabled(False)
        self.run_analysis_button.setEnabled(False)
        
        self.progress_dialog = QProgressDialog("Menghitung matriks jarak...", "Batalkan", 0, 100, self)
        self.progress_dialog.canceled.connect(self._cancel_processing)
        self.progress_dialog.setWindowModality(Qt.WindowModal)
        self.progress_dialog.show()

        self.processing_thread = QThread()
        self.process_worker = ProcessWorker(
            tbbm_data={}, # Tidak perlu untuk tahap ini
            spbu_data=spbu_data,
            road_graph=self.road_graph,
            mode='calculate_matrix', # Mode baru
            force_recalc=self.force_recalc_checkbox.isChecked()
        )
        self.process_worker.moveToThread(self.processing_thread)

        self.processing_thread.started.connect(self.process_worker.run)
        self.process_worker.progress_updated.connect(self.progress_dialog.setValue)
        self.process_worker.progress_text_updated.connect(self.progress_dialog.setLabelText)
        self.process_worker.processing_finished.connect(self.handle_matrix_calculation_finished)
        
        self.process_worker.processing_finished.connect(self.processing_thread.quit)
        self.processing_thread.finished.connect(self.process_worker.deleteLater)
        self.processing_thread.finished.connect(self.processing_thread.deleteLater)
        self.processing_thread.finished.connect(self._on_processing_thread_finished)

        self.processing_thread.start()

    def handle_matrix_calculation_finished(self, summary_results, _, __):
        """Menangani selesainya perhitungan matriks."""
        if self.progress_dialog:
            self.progress_dialog.close()
        
        if summary_results.get("success", False):
            QMessageBox.information(self, "Berhasil", "Perhitungan matriks jarak selesai dan cache telah disimpan.")
            self._update_analysis_button_state()
        else:
            QMessageBox.warning(self, "Proses Gagal", "Perhitungan matriks jarak gagal atau dibatalkan. Silakan periksa file log untuk detail.")
            self._update_analysis_button_state()

    def run_analysis_action(self):
        """Memulai proses analisis dari cache."""
        if self.processing_thread and self.processing_thread.isRunning():
            QMessageBox.warning(self, "Proses Berjalan", "Proses lain sedang berjalan. Harap tunggu.")
            return

        selected_tbbm_id = self.tbbm_selection_combo.currentData()
        if not selected_tbbm_id:
            QMessageBox.warning(self, "Data Tidak Lengkap", "Harap pilih TBBM untuk dianalisis dari dropdown.")
            return

        cache_path = self._get_cache_path()
        if not cache_path or not os.path.exists(cache_path):
            QMessageBox.critical(self, "Cache Tidak Ditemukan", "File cache matriks jarak tidak ditemukan. Harap hitung matriks terlebih dahulu.")
            return

        all_tbbm_data = self.tbbm_tab.get_tbbm_data()
        selected_tbbm_data = {selected_tbbm_id: all_tbbm_data[selected_tbbm_id]}
        spbu_data = self.spbu_tab.get_spbu_data()

        self.calc_matrix_button.setEnabled(False)
        self.run_analysis_button.setEnabled(False)

        self.progress_dialog = QProgressDialog("Menjalankan analisis...", "Batalkan", 0, 100, self)
        self.progress_dialog.canceled.connect(self._cancel_processing)
        self.progress_dialog.setWindowModality(Qt.WindowModal)
        self.progress_dialog.show()

        self.processing_thread = QThread()
        self.process_worker = ProcessWorker(
            tbbm_data=selected_tbbm_data,
            spbu_data=spbu_data,
            road_graph=self.road_graph,
            mode='run_analysis' # Mode baru
        )
        self.process_worker.moveToThread(self.processing_thread)

        self.processing_thread.started.connect(self.process_worker.run)
        self.process_worker.progress_updated.connect(self.progress_dialog.setValue)
        self.process_worker.progress_text_updated.connect(self.progress_dialog.setLabelText)
        self.process_worker.processing_finished.connect(self.handle_processing_finished)

        self.processing_thread.finished.connect(self.processing_thread.quit)
        self.processing_thread.finished.connect(self.process_worker.deleteLater)
        self.processing_thread.finished.connect(self.processing_thread.deleteLater)
        self.processing_thread.finished.connect(self._on_processing_thread_finished)
        
        self.processing_thread.start()
        
    # --- Akhir Logika Baru ---

    def handle_processing_finished(self, summary_results, cluster_assignments, generated_routes):
        if self.progress_dialog:
            self.progress_dialog.close()
        
        if not summary_results or not summary_results.get("success", False):
            QMessageBox.warning(self, "Proses Gagal", "Proses perhitungan rute gagal atau dibatalkan. Silakan periksa file log untuk detail.")
            log_activity("Proses selesai dengan kegagalan. Peta tidak diperbarui.")
            return
            
        output_text = "Pemrosesan selesai. Berikut adalah ringkasan hasilnya:\n\n"
        for key, value in summary_results.items():
            if key != "success": # Jangan tampilkan flag 'success' ke user
                output_text += f"- {key}: {value}\n"
        
        self.output_tab.set_output_text(output_text)
        self.output_tab.update_plot(summary_results)
        
        self.update_map_tab_with_current_data(cluster_assignments, generated_routes)
        
        self.tab_widget.setCurrentWidget(self.map_tab)

    def _on_processing_thread_finished(self):
        log_activity("Thread pemrosesan selesai. Membersihkan referensi dan mengaktifkan tombol.")
        self.processing_thread = None
        self.process_worker = None
        self.calc_matrix_button.setEnabled(True)
        self._update_analysis_button_state()

    def _cancel_processing(self):
        if self.process_worker:
            self.process_worker.request_interruption()
            
    def save_project_action(self):
        if self.current_project_file:
            self.save_data_to_file(self.current_project_file)
        else:
            self.save_as_project_action()

    def save_as_project_action(self):
        os.makedirs(SIMULATION_DIR, exist_ok=True)
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getSaveFileName(self, "Simpan Proyek Sebagai", SIMULATION_DIR, "File Proyek (*.json)", options=options)
        if file_name:
            self.save_data_to_file(file_name)

    def open_project_action(self):
        if self.data_modified and not self._confirm_discard_changes():
            return
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getOpenFileName(self, "Buka Proyek", SIMULATION_DIR, "File Proyek (*.json);;Semua File (*)", options=options)
        if file_name:
            self.load_data_from_file(file_name)

    def load_road_data_action(self):
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getOpenFileName(self, "Pilih File Data Jalan", "", "GeoJSON Files (*.geojson *.json);;All Files (*)", options=options)
        if file_name:
            self._load_and_process_road_data(file_name)
            self.mark_as_modified()
            self._update_analysis_button_state() # Periksa ulang status cache setelah data jalan berubah

    def collect_app_data(self) -> Dict[str, Any]:
        return {
            "tbbm_data": self.tbbm_tab.get_tbbm_data(),
            "spbu_data": self.spbu_tab.get_spbu_data(),
            "road_data_path": self.road_data_path
        }

    def load_app_data(self, data: Dict[str, Any]):
        self.tbbm_tab.set_tbbm_data(data.get("tbbm_data", DEFAULT_TBBM_DATA))
        self.spbu_tab.set_spbu_data(data.get("spbu_data", {}))
        road_path = data.get("road_data_path")
        if road_path and os.path.exists(road_path):
            self._load_and_process_road_data(road_path)
        else:
            self.road_data_path = None
        self.data_modified = False
        self.setWindowTitle(APP_NAME)
        self.update_tbbm_selection_combo()
        self._update_analysis_button_state() # Periksa status cache setelah memuat proyek

    def save_data_to_file(self, file_path: str):
        data = self.collect_app_data()
        try:
            with open(TEMP_DATA_FILE, 'w', encoding='utf-8') as f_temp:
                json.dump(data, f_temp, indent=4)
            with open(file_path, 'w', encoding='utf-8') as f_proj:
                json.dump(data, f_proj, indent=4)
                
            self.current_project_file = file_path
            self.data_modified = False
            self.setWindowTitle(APP_NAME)
            QMessageBox.information(self, "Penyimpanan Berhasil", f"Proyek berhasil disimpan ke:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Gagal menyimpan proyek: {e}")

    def load_data_from_file(self, file_path: str):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.load_app_data(data)
            self.current_project_file = file_path
            self.update_all_tabs_except_map()
            self.save_app_state() 
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Gagal membuka proyek: {e}")

    def _load_and_process_road_data(self, path: str):
        progress = QProgressDialog("Memuat data jalan...", "Batalkan", 0, 100, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.show()
        QCoreApplication.processEvents()
        if not os.path.exists(path):
            QMessageBox.warning(self, "File Tidak Ditemukan", f"File data jalan tidak ditemukan di:\n{path}")
            self.road_data = None
        else:
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    self.road_data = json.load(f)
            except Exception as e:
                self.road_data = None
                QMessageBox.warning(self, "Error", f"Gagal memuat file jalan: {e}")
        self.road_data_path = path
        if self.road_data:
            self.road_graph = build_road_graph(self.road_data, progress, QCoreApplication.instance())
        else:
            self.road_graph = None
        progress.close()
        self.update_all_tabs_except_map()

    def save_app_state(self):
        os.makedirs(TMP_DIR, exist_ok=True)
        try:
            with open(TEMP_DATA_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.collect_app_data(), f, indent=4)
        except Exception as e:
            log_activity(f"Gagal menyimpan state aplikasi: {e}")

    def load_app_state(self):
        if os.path.exists(TEMP_DATA_FILE):
            try:
                with open(TEMP_DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.load_app_data(data)
            except Exception as e:
                log_activity(f"Gagal memuat state aplikasi: {e}. Menggunakan data default.")
                self.load_app_data(DEFAULT_APP_DATA)
        else:
            self.load_app_data(DEFAULT_APP_DATA)

    def reset_application_data(self):
        reply = QMessageBox.question(self, "Reset Data",
                                     "Anda yakin ingin mereset semua data TBBM, SPBU, dan peta jalan ke default?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.load_app_data(DEFAULT_APP_DATA) 
            self.road_data = None
            self.road_graph = None
            self.road_data_path = None
            self.current_project_file = None
            self.data_modified = False
            self.setWindowTitle(APP_NAME)
            self.update_all_tabs_except_map()
            self.map_tab.clear_map() 
            self._update_analysis_button_state()
            log_activity("Semua data aplikasi telah di-reset ke default.")

    def _confirm_discard_changes(self) -> bool:
        reply = QMessageBox.question(self, 'Simpan Perubahan',
                                     "Ada perubahan yang belum disimpan. Apakah Anda ingin menyimpannya?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                                     QMessageBox.Cancel)
        if reply == QMessageBox.Save:
            self.save_project_action()
            return not self.data_modified
        elif reply == QMessageBox.Discard:
            return True
        return False

    def closeEvent(self, event):
        if self.data_modified and not self._confirm_discard_changes():
            event.ignore()
            return
        
        if self.processing_thread and self.processing_thread.isRunning():
            log_activity("Menunggu proses thread utama selesai sebelum menutup...")
            self._cancel_processing()
            self.processing_thread.quit()
            if not self.processing_thread.wait(3000):
                log_activity("Peringatan: Thread proses utama tidak berhenti dengan baik.")

        if self.map_tab.map_generator_worker and self.map_tab.map_generator_worker.isRunning():
            log_activity("Menunggu thread peta selesai sebelum menutup...")
            self.map_tab.cancel_map_generation()
            self.map_tab.map_generator_worker.quit()
            if not self.map_tab.map_generator_worker.wait(3000):
                log_activity("Peringatan: Thread peta tidak berhenti dengan baik.")

        try:
            if os.path.exists(TEMP_DATA_FILE):
                os.remove(TEMP_DATA_FILE)
                log_activity(f"File state sementara '{TEMP_DATA_FILE}' telah dihapus.")
        except Exception as e:
            log_activity(f"Gagal menghapus file state sementara: {e}")
        
        log_activity("Aplikasi ditutup.")
        event.accept()

if __name__ == "__main__":
    os.makedirs(TMP_DIR, exist_ok=True)
    os.makedirs(SIMULATION_DIR, exist_ok=True)
    os.makedirs(ROAD_DATA_DIR, exist_ok=True)
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
