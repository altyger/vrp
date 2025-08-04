# output_tab.py
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QLabel, QTextBrowser, 
                             QPushButton, QFileDialog, QSplitter, QMessageBox)
from PyQt5.QtCore import Qt
from logger import log_activity
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from typing import Dict, Any

class OutputTab(QWidget):
    """
    Tab untuk menampilkan output dari pemrosesan, termasuk ringkasan teks,
    data input, dan visualisasi plot.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()
        log_activity("Tab 'Output' diinisialisasi.")

    def init_ui(self):
        """Menginisialisasi UI tab output."""
        layout = QVBoxLayout(self)
        
        # Splitter untuk membagi area teks dan plot
        splitter = QSplitter(Qt.Vertical)

        # Widget untuk area teks (input dan output)
        text_widget = QWidget()
        text_layout = QVBoxLayout(text_widget)
        
        # Area untuk menampilkan data input
        input_group_label = QLabel("Data Input Sistem:")
        self.input_data_display = QTextBrowser()
        self.input_data_display.setPlaceholderText("Data input akan muncul di sini...")
        text_layout.addWidget(input_group_label)
        text_layout.addWidget(self.input_data_display)

        # Area untuk menampilkan hasil teks pemrosesan
        output_group_label = QLabel("Hasil Pemrosesan:")
        self.output_display = QTextBrowser()
        self.output_display.setPlaceholderText("Hasil akan muncul di sini...")
        text_layout.addWidget(output_group_label)
        text_layout.addWidget(self.output_display)

        splitter.addWidget(text_widget)

        # Widget untuk plot Matplotlib
        plot_widget = QWidget()
        plot_layout = QVBoxLayout(plot_widget)
        self.figure = Figure(figsize=(5, 3))
        self.canvas = FigureCanvas(self.figure)
        plot_layout.addWidget(self.canvas)
        splitter.addWidget(plot_widget)

        # Atur ukuran awal splitter
        splitter.setSizes([200, 200])
        layout.addWidget(splitter)

        # Tombol simpan
        self.save_button = QPushButton("Simpan Hasil ke File Teks")
        self.save_button.clicked.connect(self.save_results)
        layout.addWidget(self.save_button, 0, Qt.AlignRight)

        self.setLayout(layout)

    def set_output_text(self, text: str):
        """Mengatur teks di area output pemrosesan."""
        self.output_display.setText(text)
        log_activity("Hasil pemrosesan ditampilkan di tab Output.")

    def set_input_data_text(self, tbbm_data: Dict, spbu_data: Dict, road_data_path: str):
        """Mengatur dan menampilkan seluruh data input."""
        input_text = "--- Data Input Sistem ---\n\n"
        input_text += "Data TBBM:\n"
        if tbbm_data:
            for tbbm_id, info in tbbm_data.items():
                input_text += f"  ID: {tbbm_id}, Nama: {info['nama']}, Koordinat: ({info['koordinat']['latitude']},{info['koordinat']['longitude']})\n"
                input_text += f"    Total Armada: {len(info['armada'])}\n"
        else:
            input_text += "  (Tidak ada data TBBM)\n"
        input_text += "\n"

        input_text += "Data SPBU:\n"
        if spbu_data:
            for spbu_id, info in spbu_data.items():
                input_text += f"  ID: {spbu_id}, Nama: {info['nama']}, Koordinat: ({info['koordinat']['latitude']},{info['koordinat']['longitude']}), Demand: {info['demand_per_day']} kL/hari\n"
        else:
            input_text += "  (Tidak ada data SPBU)\n"
        input_text += "\n"

        input_text += "Data Jalan:\n"
        input_text += f"  {road_data_path or '(Tidak ada data jalan yang dimuat)'}\n"

        self.input_data_display.setText(input_text)
        log_activity("Data input sistem ditampilkan di tab Output.")

    def update_plot(self, data: Dict[str, Any]):
        """
        [DIPERBAIKI] Memperbarui plot Matplotlib, hanya memvisualisasikan data numerik.
        """
        self.figure.clear()
        ax = self.figure.add_subplot(111)

        plot_data = {}
        if data:
            for key, value in data.items():
                try:
                    # Coba konversi nilai ke float. Ini akan berhasil untuk int, float, dan string angka.
                    numeric_value = float(value)
                    plot_data[key] = numeric_value
                except (ValueError, TypeError):
                    # Abaikan nilai yang tidak bisa dikonversi (misalnya, nama TBBM atau metode)
                    continue
        
        if plot_data:
            categories = list(plot_data.keys())
            values = list(plot_data.values())
            
            bars = ax.bar(categories, values, color='skyblue')
            ax.set_title('Ringkasan Hasil Pemrosesan')
            ax.set_ylabel('Nilai')
            
            # [DIPERBAIKI] Atur properti label sumbu x dengan benar
            # Gunakan plt.setp untuk mengatur rotasi dan perataan label
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right", rotation_mode="anchor")
            # Atur ukuran font label secara terpisah
            ax.tick_params(axis='x', labelsize=8)

            ax.bar_label(bars, fmt='%.2f')
            log_activity(f"Plot Matplotlib diperbarui dengan data: {plot_data}")
        else:
            ax.text(0.5, 0.5, "Tidak ada data numerik untuk diplot.", ha='center', va='center', transform=ax.transAxes)
            log_activity("Tidak ada data numerik untuk memperbarui plot Matplotlib.")

        self.figure.tight_layout()
        self.canvas.draw()

    def save_results(self):
        """Menyimpan konten teks dari tab output ke sebuah file."""
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getSaveFileName(self, "Simpan Hasil", "hasil_simulasi.txt", "File Teks (*.txt);;Semua File (*)", options=options)
        if file_name:
            try:
                with open(file_name, 'w', encoding='utf-8') as f:
                    f.write("===== HASIL PEMROSESAN =====\n")
                    f.write(self.output_display.toPlainText())
                    f.write("\n\n===== DATA INPUT YANG DIGUNAKAN =====\n")
                    f.write(self.input_data_display.toPlainText())
                log_activity(f"Hasil dan data input disimpan ke file: {file_name}")
                QMessageBox.information(self, "Berhasil", f"Hasil telah disimpan ke:\n{file_name}")
            except Exception as e:
                log_activity(f"Error menyimpan file: {e}")
                QMessageBox.critical(self, "Error", f"Gagal menyimpan file: {e}")
