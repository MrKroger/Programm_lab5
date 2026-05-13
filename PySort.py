import os
import time
import heapq
import struct
import gc

def get_key_bytes(line: bytes, key_index: int):
    """Быстрое извлечение ключа без декодирования всей строки."""
    parts = line.split(b',')
    if key_index >= len(parts): return b''
    key = parts[key_index]
    # Если сортируем по числам, приводим к числу для правильного порядка
    if key_index in (2, 3):
        try: return float(key)
        except: return 0.0
    return key

def split_file(input_file: str, key_index: int, chunk_mb: int = 40, tmp_prefix: str = "tmp_"):
    t0 = time.time()
    # 40MB сырых данных превратятся примерно в 90-100MB в RAM с учетом объектов Python
    chunk_limit = chunk_mb * 1024 * 1024 
    temp_files = []
    chunk = []
    current_size = 0
    file_count = 0

    with open(input_file, "rb") as f: # Читаем как бинарный файл!
        for line in f:
            if not line: break
            key = get_key_bytes(line.strip(), key_index)
            chunk.append((key, line))
            current_size += len(line) + 64 # 64 байта - примерный оверхед на tuple/float

            if current_size >= chunk_limit:
                file_count += 1
                temp_name = f"{tmp_prefix}{file_count:05d}.tmp"
                # Сортируем и сразу пишем
                chunk.sort(key=lambda x: x[0])
                with open(temp_name, "wb") as tmp:
                    for _, l_bytes in chunk:
                        tmp.write(l_bytes)
                temp_files.append(temp_name)
                chunk.clear()
                current_size = 0

    if chunk:
        chunk.sort(key=lambda x: x[0])
        temp_name = f"{tmp_prefix}{file_count+1:05d}.tmp"
        with open(temp_name, "wb") as tmp:
            for _, l_bytes in chunk: tmp.write(l_bytes)
        temp_files.append(temp_name)

    return temp_files, time.time() - t0

def merge_files(temp_files, output_file: str, key_index: int):
    t0 = time.time()
    heap = []
    handles = []

    gc.collect()

    try:
        for i, fname in enumerate(temp_files):
            h = open(fname, "rb", buffering=64*1024) # Маленький буфер на чтение
            handles.append(h)
            line = h.readline()
            if line:
                key = get_key_bytes(line.strip(), key_index)
                heapq.heappush(heap, (key, i, line))

        with open(output_file, "wb", buffering=1*1024*1024) as out:
            while heap:
                key, idx, line = heapq.heappop(heap)
                out.write(line)
            
                next_line = handles[idx].readline()
                if next_line:
                    n_key = get_key_bytes(next_line.strip(), key_index)
                    heapq.heappush(heap, (n_key, idx, next_line))
                else: handles[idx].close()

    finally:
        for h in handles: 
            if not h.closed: h.close()
        for f in temp_files: 
            try: os.remove(f)
            except: pass
    return time.time() - t0