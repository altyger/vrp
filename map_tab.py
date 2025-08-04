# map_tab.py
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QPushButton, QMessageBox, 
                             QCheckBox, QHBoxLayout, QProgressDialog)
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtCore import QUrl, QThread, pyqtSignal, QTimer, Qt
import folium
import os
import json
from logger import log_activity
from typing import Dict, Any, Optional
import matplotlib.pyplot as plt # [DITAMBAHKAN] Impor yang hilang untuk mengatasi error

class MapGeneratorWorker(QThread):
    """
    [DIUBAH] Worker untuk menghasilkan peta Folium. Kini mendukung visualisasi rute utama dan cabang.
    """
    map_generated = pyqtSignal(str)

    def __init__(self, tbbm_data, spbu_data, road_data, cluster_assignments, generated_routes, show_road_data, center, zoom, active_tbbm_id):
        super().__init__()
        self.tbbm_data = tbbm_data
        self.spbu_data = spbu_data
        self.road_data = road_data
        self.cluster_assignments = cluster_assignments if cluster_assignments is not None else {}
        self.generated_routes = generated_routes if generated_routes is not None else {}
        self.show_road_data = show_road_data
        self.center = center
        self.zoom = zoom
        self.active_tbbm_id = active_tbbm_id # [BARU] ID TBBM yang sedang dianalisis
        self._is_interruption_requested = False

    def run(self):
        try:
            log_activity("Memulai pembuatan peta Folium di thread worker.")
            m = folium.Map(location=self.center, zoom_start=self.zoom)
            
            if self._is_interruption_requested: return
            self._add_markers(m)

            if self._is_interruption_requested: return
            if self.show_road_data:
                self._add_road_data(m)

            if self._is_interruption_requested: return
            self._add_routes(m) # [DIUBAH] Logika penggambaran rute diperbarui
            
            temp_map_path = os.path.join("tmp", "map_temp.html")
            os.makedirs(os.path.dirname(temp_map_path), exist_ok=True)
            m.save(temp_map_path)
            
            if not self._is_interruption_requested:
                self.map_generated.emit(temp_map_path)
                log_activity("Pembuatan peta Folium selesai.")
        except Exception as e:
            log_activity(f"Error saat membuat peta: {e}")
            self.map_generated.emit("")

    def request_interruption(self):
        self._is_interruption_requested = True
        log_activity("Permintaan pembatalan diterima oleh map worker.")

    def _add_markers(self, m: folium.Map):
        cluster_colors = plt.cm.get_cmap('nipy_spectral', 256)

        if self.tbbm_data:
            for tbbm_id, info in self.tbbm_data.items():
                lat, lon = info["koordinat"]["latitude"], info["koordinat"]["longitude"]
                popup = f"<b>TBBM:</b> {info['nama']}<br><b>ID:</b> {tbbm_id}"
                # [DIUBAH] Tandai TBBM aktif secara berbeda
                icon_color = 'red' if tbbm_id == self.active_tbbm_id else 'blue'
                icon_symbol = 'star' if tbbm_id == self.active_tbbm_id else 'industry'
                folium.Marker([lat, lon], popup=popup, icon=folium.Icon(color=icon_color, icon=icon_symbol, prefix='fa')).add_to(m)

        if self.spbu_data:
            num_clusters = max(self.cluster_assignments.values()) + 1 if self.cluster_assignments else 1
            for spbu_id, info in self.spbu_data.items():
                lat, lon = info["koordinat"]["latitude"], info["koordinat"]["longitude"]
                cluster_label = self.cluster_assignments.get(spbu_id, -1)
                
                if cluster_label == -1:
                    marker_color_hex, cluster_info = '#808080', "Noise" # Abu-abu untuk noise
                else:
                    color_rgba = cluster_colors(cluster_label / max(1, num_clusters - 1))
                    marker_color_hex = '#%02x%02x%02x' % (int(color_rgba[0]*255), int(color_rgba[1]*255), int(color_rgba[2]*255))
                    cluster_info = f"Kluster {cluster_label}"

                popup_text = (f"<b>SPBU:</b> {info['nama']}<br><b>ID:</b> {spbu_id}<br>"
                              f"<b>Demand:</b> {info['demand_per_day']} kL<br><b>Status:</b> {cluster_info}")
                folium.CircleMarker(
                    location=[lat, lon], radius=5, color=marker_color_hex,
                    fill=True, fill_color=marker_color_hex, fill_opacity=0.8,
                    popup=popup_text
                ).add_to(m)

    def _add_road_data(self, m: folium.Map):
        if self.road_data:
            folium.GeoJson(
                self.road_data, name='Jaringan Jalan',
                style_function=lambda x: {'color': 'gray', 'weight': 2, 'opacity': 0.7}
            ).add_to(m)

    def _add_routes(self, m: folium.Map):
        # [DIUBAH] Logika baru untuk menggambar rute utama dan cabang
        if not self.generated_routes:
            return

        # Gambar Rute Utama
        main_route_coords = self.generated_routes.get('main_route')
        if main_route_coords:
            folium.PolyLine(
                locations=main_route_coords, color='black', weight=5, opacity=0.8,
                tooltip='Rute Utama (TBBM -> Gerbang)'
            ).add_to(m)

        # Gambar Rute Cabang
        branch_routes_coords = self.generated_routes.get('branch_routes', [])
        cluster_colors = plt.cm.get_cmap('nipy_spectral', 256)
        num_clusters = len(branch_routes_coords)

        for i, route_coords in enumerate(branch_routes_coords):
            if route_coords:
                color_rgba = cluster_colors(i / max(1, num_clusters - 1))
                route_color_hex = '#%02x%02x%02x' % (int(color_rgba[0]*255), int(color_rgba[1]*255), int(color_rgba[2]*255))
                folium.PolyLine(
                    locations=route_coords, color=route_color_hex, weight=2.5, opacity=1,
                    dash_array='5, 5', tooltip=f'Rute Cabang Kluster {i}'
                ).add_to(m)


class MapTab(QWidget):
    DEFAULT_CENTER = [-2.5489, 118.0149]
    DEFAULT_ZOOM = 5
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.tbbm_data, self.spbu_data, self.road_data = {}, {}, None
        self.cluster_assignments, self.generated_routes = {}, {}
        self.active_tbbm_id = None
        self.last_map_center = self.DEFAULT_CENTER
        self.last_map_zoom = self.DEFAULT_ZOOM
        self.show_road_data = False
        self.map_generator_worker: Optional[MapGeneratorWorker] = None
        self.progress_dialog: Optional[QProgressDialog] = None
        self.init_ui()
        log_activity("Tab 'Peta' diinisialisasi.")

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        self.web_view = QWebEngineView()
        self.clear_map()
        main_layout.addWidget(self.web_view)
        
        control_layout = QHBoxLayout()
        self.show_road_data_checkbox = QCheckBox("Tampilkan Jaringan Jalan")
        self.show_road_data_checkbox.setChecked(self.show_road_data)
        control_layout.addWidget(self.show_road_data_checkbox)
        control_layout.addStretch()
        main_layout.addLayout(control_layout)
        
        self.show_road_data_checkbox.stateChanged.connect(self._toggle_road_data_visibility)

    def _toggle_road_data_visibility(self, state):
        self.show_road_data = (state == Qt.Checked)
        self._trigger_map_generation()

    def set_data(self, tbbm_data, spbu_data, road_data=None, cluster_assignments=None, generated_routes=None, active_tbbm_id=None):
        self.tbbm_data = tbbm_data
        self.spbu_data = spbu_data
        self.road_data = road_data
        self.cluster_assignments = cluster_assignments if cluster_assignments is not None else {}
        self.generated_routes = generated_routes if generated_routes is not None else {}
        self.active_tbbm_id = active_tbbm_id
        self._trigger_map_generation()

    def _trigger_map_generation(self):
        if self.map_generator_worker and self.map_generator_worker.isRunning():
            log_activity("Pembaruan peta sedang berlangsung. Permintaan baru diabaikan.")
            return

        log_activity("Memulai pembuatan peta dan menampilkan dialog loading.")
        self.set_controls_enabled(False)

        self.progress_dialog = QProgressDialog("Membuat peta, harap tunggu...", "Batalkan", 0, 0, self)
        self.progress_dialog.setWindowModality(Qt.WindowModal)
        self.progress_dialog.canceled.connect(self.cancel_map_generation)
        
        self.map_generator_worker = MapGeneratorWorker(
            self.tbbm_data, self.spbu_data, self.road_data,
            self.cluster_assignments, self.generated_routes,
            self.show_road_data, self.last_map_center, self.last_map_zoom, self.active_tbbm_id
        )
        self.map_generator_worker.map_generated.connect(self._load_map_into_view)
        self.map_generator_worker.finished.connect(self._on_worker_finished)
        self.map_generator_worker.start()
        self.progress_dialog.show()

    def cancel_map_generation(self):
        if self.map_generator_worker and self.map_generator_worker.isRunning():
            self.map_generator_worker.request_interruption()
            log_activity("Pembatalan pembuatan peta diminta oleh pengguna.")

    def _on_worker_finished(self):
        log_activity("Map generator worker telah selesai.")
        if self.progress_dialog:
            self.progress_dialog.close()
            self.progress_dialog = None
        self.set_controls_enabled(True)
        if self.map_generator_worker:
            self.map_generator_worker.deleteLater()
            self.map_generator_worker = None

    def _load_map_into_view(self, map_file_path: str):
        if self.progress_dialog:
            self.progress_dialog.close()
        if map_file_path and os.path.exists(map_file_path):
            self.web_view.setUrl(QUrl.fromLocalFile(os.path.abspath(map_file_path)))
        else:
            self.web_view.setHtml("<html><body><center><h3>Gagal memuat peta atau proses dibatalkan.</h3></center></body></html>")

    def save_map_view_state(self): pass
    def clear_map(self):
        self.web_view.setHtml("<html><body><center><h3>Peta akan ditampilkan di sini.</h3><p>Pilih TBBM dan klik 'Mulai Proses' untuk melihat hasil analisis.</p></center></body></html>")
    def set_controls_enabled(self, enabled: bool):
        self.show_road_data_checkbox.setEnabled(enabled)
