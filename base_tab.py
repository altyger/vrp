# base_tab.py
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QTableWidget,
    QTableWidgetItem, QMessageBox, QHeaderView, QGroupBox, QApplication
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QKeySequence
from logger import log_activity

class BaseDataTab(QWidget):
    """
    Kelas dasar untuk tab yang menampilkan dan mengelola data dalam QTableWidget.
    Menyediakan fungsionalitas umum untuk menambah, menghapus, menavigasi, dan copy-paste.
    """
    data_changed = pyqtSignal()

    def __init__(self, group_box_title: str, headers: list[str], parent: QWidget = None):
        """
        Inisialisasi BaseDataTab.

        Args:
            group_box_title (str): Judul untuk QGroupBox yang berisi tabel.
            headers (list[str]): Daftar header untuk kolom tabel.
            parent (QWidget, optional): Widget induk. Defaults to None.
        """
        super().__init__(parent)
        self.table_headers = headers
        self.group_box_title = group_box_title
        self._init_ui()
        self._connect_signals()

    def _init_ui(self):
        """Menginisialisasi antarmuka pengguna tab."""
        main_layout = QVBoxLayout(self)
        
        group_box = QGroupBox(self.group_box_title)
        layout = QVBoxLayout(group_box)

        self.table = QTableWidget()
        self.table.setColumnCount(len(self.table_headers))
        self.table.setHorizontalHeaderLabels(self.table_headers)
        self.table.setEditTriggers(QTableWidget.DoubleClicked | QTableWidget.AnyKeyPressed)
        self.table.setSelectionBehavior(QTableWidget.SelectItems)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.horizontalHeader().setSectionsMovable(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        
        layout.addWidget(self.table)

        button_layout = QHBoxLayout()
        item_name = self.group_box_title.split(' ')[1] if len(self.group_box_title.split(' ')) > 1 else "Item"
        self.add_button = QPushButton(f"Tambah {item_name}")
        self.delete_button = QPushButton(f"Hapus {item_name}")
        button_layout.addWidget(self.add_button)
        button_layout.addWidget(self.delete_button)
        layout.addLayout(button_layout)
        
        main_layout.addWidget(group_box)
        self.setLayout(main_layout)

    def _connect_signals(self):
        """Menghubungkan sinyal widget ke slot yang sesuai."""
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.keyPressEvent = self._custom_key_press_event
        self.add_button.clicked.connect(self.add_row)
        self.delete_button.clicked.connect(self.delete_row)

    def _on_item_changed(self, item: QTableWidgetItem):
        """
        Menangani sinyal itemChanged dari tabel.
        """
        log_activity(f"Item diubah di '{self.group_box_title}': baris {item.row()}, kolom {item.column()}")
        self.data_changed.emit()

    def add_row(self):
        """Menambahkan baris baru ke tabel. Harus diimplementasikan oleh subclass."""
        raise NotImplementedError("Subclass harus mengimplementasikan metode 'add_row'.")

    def delete_row(self):
        """Menghapus baris yang dipilih dari tabel."""
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, "Peringatan", "Pilih baris yang ingin dihapus terlebih dahulu.")
            log_activity(f"Upaya menghapus dari '{self.group_box_title}' tanpa pilihan.")
            return

        reply = QMessageBox.question(self, "Konfirmasi Hapus",
                                     f"Anda yakin ingin menghapus {len(selected_rows)} baris yang dipilih?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            for index in sorted(selected_rows, reverse=True):
                self._before_row_deleted(index.row())
                self.table.removeRow(index.row())
            log_activity(f"{len(selected_rows)} baris dihapus dari '{self.group_box_title}'.")
            self.data_changed.emit()

    def _before_row_deleted(self, row_index: int):
        """Hook untuk subclass melakukan tindakan sebelum baris dihapus."""
        pass

    def _custom_key_press_event(self, event):
        """Menangani penekanan tombol untuk navigasi dan copy-paste."""
        if event.matches(QKeySequence.Copy):
            self._copy_selection()
            event.accept()
        elif event.matches(QKeySequence.Paste):
            self._paste_selection()
            event.accept()
        elif Qt.Key_Up <= event.key() <= Qt.Key_Right:
            # Logika navigasi panah yang ada
            row_offset = 0
            col_offset = 0
            if event.key() == Qt.Key_Up: row_offset = -1
            elif event.key() == Qt.Key_Down: row_offset = 1
            elif event.key() == Qt.Key_Left: col_offset = -1
            elif event.key() == Qt.Key_Right: col_offset = 1
            self._move_selection(col_offset, row_offset)
            event.accept()
        else:
            super(QTableWidget, self.table).keyPressEvent(event)

    def _copy_selection(self):
        """Menyalin sel yang dipilih ke clipboard."""
        selection = self.table.selectedRanges()
        if not selection:
            return

        header_text = "\t".join([self.table.horizontalHeaderItem(c).text() for c in range(selection[0].leftColumn(), selection[0].rightColumn() + 1)])
        
        rows_data = []
        for r in range(selection[0].topRow(), selection[0].bottomRow() + 1):
            row_data = []
            for c in range(selection[0].leftColumn(), selection[0].rightColumn() + 1):
                item = self.table.item(r, c)
                row_data.append(item.text() if item else "")
            rows_data.append("\t".join(row_data))
        
        clipboard_text = "\n".join(rows_data)
        QApplication.clipboard().setText(clipboard_text)
        log_activity(f"{len(rows_data)} baris disalin dari '{self.group_box_title}'.")

    def _paste_selection(self):
        """Menempelkan data dari clipboard ke tabel."""
        selection = self.table.selectedIndexes()
        if not selection:
            return

        start_row = selection[0].row()
        start_col = selection[0].column()
        
        clipboard_text = QApplication.clipboard().text()
        pasted_rows = clipboard_text.strip('\n').split('\n')

        log_activity(f"Menempelkan {len(pasted_rows)} baris ke '{self.group_box_title}' mulai dari ({start_row}, {start_col}).")

        for i, row_text in enumerate(pasted_rows):
            current_row = start_row + i
            
            # Tambah baris baru jika data yang ditempel melebihi baris yang ada
            if current_row >= self.table.rowCount():
                self.add_row()

            pasted_cols = row_text.split('\t')
            for j, col_text in enumerate(pasted_cols):
                current_col = start_col + j
                if current_col < self.table.columnCount():
                    item = self.table.item(current_row, current_col)
                    # Hanya tempel ke sel yang dapat diedit
                    if item and (item.flags() & Qt.ItemIsEditable):
                        item.setText(col_text)
                    elif not item: # Jika sel kosong, buat item baru
                        # Periksa header untuk melihat apakah kolom ini seharusnya dapat diedit
                        # Ini adalah asumsi sederhana; kolom non-editable harus diatur secara eksplisit
                        if "ID" not in self.table.horizontalHeaderItem(current_col).text():
                           self.table.setItem(current_row, current_col, QTableWidgetItem(col_text))

        self.data_changed.emit()


    def _move_selection(self, col_offset: int, row_offset: int):
        """Memindahkan pilihan saat ini di tabel dengan offset yang diberikan."""
        current_item = self.table.currentItem()
        if not current_item:
            self.table.setCurrentCell(0, 0)
            return

        current_row, current_col = current_item.row(), current_item.column()
        new_row = max(0, min(current_row + row_offset, self.table.rowCount() - 1))
        new_col = max(0, min(current_col + col_offset, self.table.columnCount() - 1))

        if (new_row, new_col) != (current_row, current_col):
            self.table.setCurrentCell(new_row, new_col)

    @staticmethod
    def create_non_editable_item(text: str, background_color: str = "#e0e0e0") -> QTableWidgetItem:
        """Membuat QTableWidgetItem yang tidak dapat diedit dengan warna latar belakang tertentu."""
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        item.setBackground(QBrush(QColor(background_color)))
        return item
