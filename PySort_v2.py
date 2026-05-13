# main.py (замена)
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import psutil
import os
import threading
import sys
import ctypes
import time
from collections import deque
from multiprocessing import Process, Queue

# Импорт наших модулей
sys.path.append('.')
from generator import generate_data
from PySort import split_file, merge_files

class ProcessMonitor:
    def __init__(self, parent):
        self.parent = parent
        self.process = psutil.Process(os.getpid())
        
        monitor_frame = ttk.LabelFrame(parent, text="📊 Мониторинг процесса сортировки", padding=10)
        monitor_frame.pack(fill=tk.X, pady=5)
        
        self.cpu_label = ttk.Label(monitor_frame, text="CPU: ---% ")
        self.cpu_label.grid(row=0, column=0, padx=10, pady=2, sticky='w')
        
        self.ram_label = ttk.Label(monitor_frame, text="Память: --- MB ")
        self.ram_label.grid(row=0, column=1, padx=10, pady=2, sticky='w')
        
        self.disk_label = ttk.Label(monitor_frame, text="Диск (чтение): --- MB/s ")
        self.disk_label.grid(row=1, column=0, padx=10, pady=2, sticky='w')
        
        self.threads_label = ttk.Label(monitor_frame, text="Потоков: ---")
        self.threads_label.grid(row=1, column=1, padx=10, pady=2, sticky='w')
        
        self.running = True
        self.monitor_thread = threading.Thread(target=self._update_monitor, daemon=True)
        self.monitor_thread.start()

    def set_target_pid(self, pid):
        """Устанавливает, за каким процессом следить"""
        try:
            self.target_process = psutil.Process(pid)
            self.target_pid = pid
        except:
            self.target_pid = None

    def _update_monitor(self):
        while self.running:
            try:
                if self.target_pid and psutil.pid_exists(self.target_pid):
                    # Мониторим воркер
                    p = self.target_process
                    cpu = p.cpu_percent(interval=0.5) / psutil.cpu_count()
                    mem = p.memory_full_info().private / 1024 / 1024
                    
                    # Если у воркера есть свои дети (например, C++ вызвал что-то)
                    for child in p.children(recursive=True):
                        mem += child.memory_full_info().private / 1024 / 1024
                else:
                    # Если воркер не запущен, показываем нули или GUI
                    cpu, mem = 0, 0
                
                self.parent.after(0, lambda c=cpu, r=mem: self._update_labels(c, r, 0, 0))
                time.sleep(0.5)
            except:
                self.target_pid = None
                time.sleep(1)

    def _update_labels(self, cpu, ram, disk_speed, threads):
        self.cpu_label.config(text=f"CPU: {cpu:.1f}% ")
        self.ram_label.config(text=f"Память: {ram:.1f} MB ")
        self.disk_label.config(text=f"Диск (чтение): {disk_speed:.2f} MB/s ")
        self.threads_label.config(text=f"Потоков: {threads} ")
        
        self.ram_label.config(foreground='red' if ram > 115 else 'black')

    def stop(self):
        self.running = False



def run_sort_worker(lang, current_file, key_idx, log_queue):
    """
    current_file - передаем как строку
    log_queue - очередь для отправки сообщений в GUI
    """
    try:
        if lang == "py":
            out_file = "sorted_py.txt"
            # Используем функции из PySort
            temp_files, split_time = split_file(current_file, key_idx, 45, "temp_")
            merge_time = merge_files(temp_files, out_file, key_idx)
            
            # Вместо self.log_msg используем log_queue.put
            log_queue.put(f"⏱️ Split: {split_time:.2f}с | Merge: {merge_time:.2f}с")
            return (True, split_time, merge_time)
            
        else:
            out_file = "sorted_cpp.txt"
            dll_path = os.path.abspath("Project1.dll")
            if not os.path.exists(dll_path):
                raise FileNotFoundError(f"DLL не найдена: {dll_path}")
                
            lib = ctypes.CDLL(dll_path)
            lib.external_sort_csv.argtypes = [
                ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
                ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double)
            ]
            lib.external_sort_csv.restype = ctypes.c_int
            lib.external_sort_get_last_error.restype = ctypes.c_char_p
            
            split_t = ctypes.c_double()
            merge_t = ctypes.c_double()
            total_t = ctypes.c_double()
            
            # ЗАМЕНА: self.current_file -> current_file (аргумент функции)
            ret = lib.external_sort_csv(
                current_file.encode('utf-8'),
                out_file.encode('utf-8'),
                key_idx,
                ctypes.byref(split_t),
                ctypes.byref(merge_t),
                ctypes.byref(total_t)
            )
            
            if ret != 0:
                err = lib.external_sort_get_last_error().decode('utf-8', errors='ignore')
                raise RuntimeError(f"C++ DLL error {ret}: {err}")
                
            # Вместо self.log_msg отправляем данные в очередь
            log_queue.put(f"⏱️ Split: {split_t.value:.2f}с | Merge: {merge_t.value:.2f}с | Total: {total_t.value:.2f}с")
            
            return (True, split_t.value, merge_t.value)

    except Exception as e:
        log_queue.put(f"❌ Ошибка: {str(e)}")
        return (False, str(e))



class SortApp:
    
    def __init__(self, root):
        self.root = root
        self.root.title("Лабораторная 5.1: Внешняя сортировка больших файлов")
        self.root.geometry("800x700")
        self.current_file = "data.csv"
        self.last_output = None
        self.is_sorted = False
        self.setup_ui()
        self.monitor = ProcessMonitor(root)
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

    def _on_closing(self):
        if hasattr(self, 'monitor'):
            self.monitor.stop()
        self.root.destroy()

    def setup_ui(self):
        frm = ttk.Frame(self.root, padding=10)
        frm.pack(fill=tk.BOTH, expand=True)

        ctrl = ttk.LabelFrame(frm, text="Управление")
        ctrl.pack(fill=tk.X, pady=5)

        ttk.Button(ctrl, text="📊 Сгенерировать data.csv", command=self.generate).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(ctrl, text="📂 Выбрать файл", command=self.select_file).pack(side=tk.LEFT, padx=5, pady=5)
        
        ttk.Label(ctrl, text="Ключ сортировки: ").pack(side=tk.LEFT, padx=(20, 5))
        self.key_var = tk.StringVar(value="0")
        key_cb = ttk.Combobox(ctrl, textvariable=self.key_var, 
                              values=["0: Порода", "1: Кличка", "2: Возраст", "3: Вес"], 
                              width=12, state="readonly")
        key_cb.pack(side=tk.LEFT, padx=5)

        ttk.Button(ctrl, text="🐍 Сортировать (Python)", command=lambda: self.run_sort("py")).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(ctrl, text="⚡ Сортировать (C++)", command=lambda: self.run_sort("cpp")).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Button(ctrl, text="✅ Проверить сортировку", command=self.verify_sort).pack(side=tk.LEFT, padx=5, pady=5)

        # Разделим вывод на два фрейма: лог и просмотр файла
        log_frm = ttk.LabelFrame(frm, text="Лог работы")
        log_frm.pack(fill=tk.BOTH, expand=True, pady=5)
        self.log = scrolledtext.ScrolledText(log_frm, wrap=tk.WORD, height=10)
        self.log.pack(fill=tk.BOTH, expand=True)

        view_frm = ttk.LabelFrame(frm, text="Просмотр файла (первые/последние 20 строк)")
        view_frm.pack(fill=tk.BOTH, expand=True, pady=5)
        self.view_text = scrolledtext.ScrolledText(view_frm, wrap=tk.WORD, height=8)
        self.view_text.pack(fill=tk.BOTH, expand=True)
        
        btn_frm = ttk.Frame(view_frm)
        btn_frm.pack(fill=tk.X, pady=2)
        ttk.Button(btn_frm, text="🔍 Показать начало", command=lambda: self.show_lines("head")).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frm, text="🔍 Показать конец", command=lambda: self.show_lines("tail")).pack(side=tk.LEFT, padx=5)

    def log_msg(self, msg):
        # Потокобезопасный вывод в лог через after
        self.root.after(0, lambda m=msg: self._do_log(m))

    def _do_log(self, msg):
        self.log.insert(tk.END, msg + "\n")
        self.log.see(tk.END)

    def run_in_thread(self, func):
        threading.Thread(target=func, daemon=True).start()

    def generate(self):
        self.log_msg("⏳ Генерация данных...")
        self.run_in_thread(self._gen_task)

    def _gen_task(self):
        try:
            # generate_data теперь принимает только csv_path (bin генерируется автоматически рядом)
            generate_data(self.current_file)
            self.log_msg(f"✅ Файлы {self.current_file} и data.bin готовы.")
        except Exception as e:
            self.log_msg(f"❌ Ошибка генерации: {e}")

    def select_file(self):
        f = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if f:
            self.current_file = f
            self.log_msg(f"📂 Выбран файл: {f}")

    def run_sort(self, lang):
        self.is_sorted = False
        key_idx = int(self.key_var.get().split(':')[0])
        input_file = self.current_file
        
        # 1. Создаем очередь для логов
        self.log_queue = Queue()
        self.log_msg(f"⏳ Запуск {lang.upper()}...")

        # 2. Передаем очередь в процесс
        p = Process(target=run_sort_worker, args=(lang, input_file, key_idx, self.log_queue))
        p.start()
        
        self.monitor.set_target_pid(p.pid)
        # 3. Запускаем поток, который будет следить и за процессом, и за очередью
        threading.Thread(target=self._monitor_worker, args=(p, lang), daemon=True).start()

    def _monitor_worker(self, process, lang):
        """Следит за очередью логов и завершением процесса"""
        while process.is_alive():
            # Проверяем, пришло ли что-то в очередь
            while not self.log_queue.empty():
                msg = self.log_queue.get()
                self.log_msg(f"[{lang.upper()}] {msg}")
            time.sleep(0.1) # Чтобы не нагружать CPU бесконечным циклом
        
        # Последняя проверка очереди после завершения процесса
        while not self.log_queue.empty():
            msg = self.log_queue.get()
            self.log_msg(f"[{lang.upper()}] {msg}")

        if process.exitcode == 0:
            self.is_sorted = True
            self.last_output = "sorted_py.txt" if lang == "py" else "sorted_cpp.txt"
            self.log_msg(f"✅ {lang.upper()} завершен. Актуальный файл: {self.last_output}")
        else:
            self.log_msg(f"❌ {lang.upper()} завершен с кодом ошибки {process.exitcode}.")

    def verify_sort(self):
        if not self.is_sorted:
            self.log_msg("⚠️ Сначала выполните сортировку!")
            return
        self.log_msg("🔍 Проверка порядка...")
        self.run_in_thread(self._verify_task)

    def _verify_task(self):
        try:
            if not self.last_output or not os.path.exists(self.last_output):
                self.log_msg("⚠️ Нет актуального отсортированного файла для проверки.")
                return

            key_idx = int(self.key_var.get().split(':')[0])
            self.log_msg(f"🔍 Проверка файла: {self.last_output}")
            
            with open(self.last_output, 'r', encoding='utf-8') as f:
                prev_key = None
                valid = True
                for i, line in enumerate(f):
                    parts = line.strip().split(',')
                    if len(parts) <= key_idx: continue
                    
                    curr = parts[key_idx]
                    if key_idx in (2, 3): 
                        curr = float(curr)
                    
                    if prev_key is not None and prev_key > curr:
                        valid = False
                        self.log_msg(f"❌ Нарушение порядка на строке {i+1}")
                        break
                    prev_key = curr
                if valid:
                    self.log_msg("✅ Файл отсортирован корректно!")
        except Exception as e:
            self.log_msg(f"❌ Ошибка проверки: {e}")

    def show_lines(self, mode):
        
        target = self.last_output if self.last_output and os.path.exists(self.last_output) else self.current_file
        if not os.path.exists(target):
            self.log_msg("⚠️ Файл результата не найден.")
            return
        
        self.view_text.delete('1.0', tk.END)
        self.view_text.insert(tk.END, f"--- Просмотр файла: {target} ---\n")
        try:
            with open(target, 'r', encoding='utf-8') as f:
                if mode == "head":
                    lines = [f.readline() for _ in range(20)]
                else:
                    # Эффективный tail без загрузки всего файла в память
                    lines = deque(maxlen=20)
                    for line in f:
                        lines.append(line)
                    
            self.view_text.insert(tk.END, "".join(lines))
        except Exception as e:
            self.log_msg(f"Ошибка чтения: {e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = SortApp(root)
    root.mainloop()