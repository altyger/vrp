# logger.py
import os
import datetime
import logging

# --- Constants ---
LOG_DIRECTORY = "log"
LOG_FILE_PREFIX = "activity_log"

def setup_logging():
    """
    Mengatur konfigurasi logging untuk menyimpan log ke file harian.
    Menggunakan modul logging bawaan Python untuk fleksibilitas.
    """
    # Pastikan direktori log ada
    os.makedirs(LOG_DIRECTORY, exist_ok=True)
    
    # Dapatkan tanggal hari ini untuk nama file log
    today_date = datetime.datetime.now().strftime("%Y-%m-%d")
    log_file_name = f"{LOG_FILE_PREFIX}_{today_date}.txt"
    log_file_path = os.path.join(LOG_DIRECTORY, log_file_name)

    # Konfigurasi logger
    # Hapus handler yang ada untuk menghindari duplikasi log
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)
        
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[
            logging.FileHandler(log_file_path, encoding='utf-8'),
            # logging.StreamHandler() # Uncomment untuk melihat log di konsol juga
        ]
    )

def log_activity(message: str):
    """
    Mencatat pesan aktivitas menggunakan logger yang telah dikonfigurasi.

    Args:
        message (str): Pesan yang akan dicatat.
    """
    try:
        logging.info(message)
    except Exception as e:
        # Menangani kasus langka di mana logging gagal
        print(f"Gagal mencatat log: {e}")

# Panggil setup_logging saat modul diimpor untuk pertama kali
setup_logging()

# Contoh penggunaan
if __name__ == "__main__":
    log_activity("Aplikasi dimulai.")
    log_activity("Pengguna melakukan input data TBBM.")
    log_activity("Proses perhitungan rute dimulai.")
    log_activity("Proses perhitungan rute selesai dengan hasil optimal.")
    log_activity("Pengguna menyimpan hasil ke file.")
    log_activity("Aplikasi ditutup.")

    print(f"\nLog telah dicatat di folder '{LOG_DIRECTORY}'.")
