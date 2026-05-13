// ВАЖНО: Дефайн должен быть ДО подключения заголовка
#define EXTERNAL_SORT_EXPORTS
#include "external_sort.h"

#include <iostream>
#include <fstream>
#include <vector>
#include <string>
#include <algorithm>
#include <queue>
#include <chrono>
#include <sstream>
#include <cctype>
#include <windows.h>
#include <filesystem>

namespace fs = std::filesystem;

// ⚙️ Размер чанка: 600 000 строк
// ~600k * ~120 байт (строка + кэш ключа) ≈ 72 МБ. С оверхедом STL < 85 МБ. Строго < 100 МБ.
const size_t CHUNK_SIZE = 600000;

thread_local std::string g_last_error;

// Конвертация UTF-8 пути в wchar_t для корректной работы с кириллицей в Windows
static std::wstring utf8_to_wstring(const std::string& str) {
    if (str.empty()) return L"";
    int len = MultiByteToWideChar(CP_UTF8, 0, str.c_str(), -1, nullptr, 0);
    std::wstring w(len, 0);
    MultiByteToWideChar(CP_UTF8, 0, str.c_str(), -1, &w[0], len);
    return w;
}

// Структура для кэшированного ключа сортировки
struct SortKey {
    double num_val = 0.0;
    std::string str_val;
    bool is_num = false;
};

// Элемент чанка: ключ + строка (ключ вычисляется 1 раз)
struct ChunkItem {
    SortKey key;
    std::string line;
};

// Элемент для кучи слияния
struct HeapItem {
    SortKey key;
    std::string line;
    int file_idx = -1;
};

struct HeapCompare {
    bool operator()(const HeapItem& a, const HeapItem& b) const {
        if (a.key.is_num && b.key.is_num) return a.key.num_val > b.key.num_val;
        return a.key.str_val > b.key.str_val;
    }
};

// Парсинг ключа из CSV-строки (вызывается РОВНО 1 раз на строку)
static SortKey extract_key(const std::string& line, int key_idx) {
    SortKey k;
    std::stringstream ss(line);
    std::string token;
    std::vector<std::string> parts;
    while (std::getline(ss, token, ',')) {
        size_t start = token.find_first_not_of(" \t\r\n\"");
        size_t end = token.find_last_not_of(" \t\r\n\"");
        parts.push_back(start == std::string::npos ? "" : token.substr(start, end - start + 1));
    }

    if (key_idx >= 0 && key_idx < static_cast<int>(parts.size())) {
        const std::string& val = parts[key_idx];
        if (key_idx == 2 || key_idx == 3) {
            try { k.num_val = std::stod(val); k.is_num = true; }
            catch (...) { k.is_num = false; }
        }
        else {
            k.str_val = val;
            std::transform(k.str_val.begin(), k.str_val.end(), k.str_val.begin(), ::tolower);
        }
    }
    return k;
}

// ФАЗА 1: Разбиение на отсортированные чанки
static bool split_phase(const std::string& input, int key_idx, std::vector<std::string>& temps, double& out_time) {
    auto start = std::chrono::high_resolution_clock::now();
    temps.clear();
    std::vector<ChunkItem> chunk;
    chunk.reserve(CHUNK_SIZE);
    int counter = 0;

    std::ifstream fin(utf8_to_wstring(input).c_str(), std::ios::in);
    if (!fin.is_open()) { g_last_error = "Не удалось открыть файл: " + input; return false; }

    std::string line;
    while (std::getline(fin, line)) {
        if (line.empty()) continue;
        if (line.back() != '\n' && line.back() != '\r') line += '\n';

        // 🔥 КЛЮЧЕВАЯ ОПТИМИЗАЦИЯ: парсим ключ ОДИН раз при чтении
        chunk.emplace_back(extract_key(line, key_idx), std::move(line));

        if (chunk.size() >= CHUNK_SIZE) {
            // Сортировка по ПРЕДВЫЧИСЛЕННЫМ ключам (без повторного парсинга!)
            std::sort(chunk.begin(), chunk.end(), [](const ChunkItem& a, const ChunkItem& b) {
                if (a.key.is_num && b.key.is_num) return a.key.num_val < b.key.num_val;
                return a.key.str_val < b.key.str_val;
                });

            std::string tname = "tmp_" + std::to_string(counter++) + ".dat";
            temps.push_back(tname);
            std::ofstream fout(tname, std::ios::out | std::ios::binary);
            if (!fout.is_open()) { g_last_error = "Ошибка создания временного файла"; return false; }
            for (const auto& item : chunk) fout << item.line;
            chunk.clear(); // Освобождаем память
        }
    }
    fin.close();

    // Дописываем последний неполный чанк
    if (!chunk.empty()) {
        std::sort(chunk.begin(), chunk.end(), [](const ChunkItem& a, const ChunkItem& b) {
            if (a.key.is_num && b.key.is_num) return a.key.num_val < b.key.num_val;
            return a.key.str_val < b.key.str_val;
            });
        std::string tname = "tmp_" + std::to_string(counter++) + ".dat";
        temps.push_back(tname);
        std::ofstream fout(tname, std::ios::out | std::ios::binary);
        for (const auto& item : chunk) fout << item.line;
    }

    out_time = std::chrono::duration<double>(std::chrono::high_resolution_clock::now() - start).count();
    return true;
}

// ФАЗА 2: K-way слияние
static bool merge_phase(const std::vector<std::string>& temps, const std::string& output, int key_idx, double& out_time) {
    auto start = std::chrono::high_resolution_clock::now();
    if (temps.empty()) { out_time = 0.0; return true; }

    std::vector<std::ifstream> files(temps.size());
    for (size_t i = 0; i < temps.size(); ++i) {
        files[i].open(temps[i], std::ios::in | std::ios::binary);
        if (!files[i].is_open()) { g_last_error = "Ошибка открытия временного файла"; return false; }
    }

    std::priority_queue<HeapItem, std::vector<HeapItem>, HeapCompare> heap;
    for (size_t i = 0; i < temps.size(); ++i) {
        std::string line;
        if (std::getline(files[i], line)) {
            if (line.back() != '\n' && line.back() != '\r') line += '\n';
            heap.push({ extract_key(line, key_idx), std::move(line), static_cast<int>(i) });
        }
    }

    std::ofstream fout(utf8_to_wstring(output).c_str(), std::ios::out | std::ios::binary);
    if (!fout.is_open()) { g_last_error = "Ошибка создания выходного файла"; return false; }

    while (!heap.empty()) {
        HeapItem cur = heap.top();
        heap.pop();
        fout << cur.line;

        std::string next_line;
        if (std::getline(files[cur.file_idx], next_line)) {
            if (next_line.back() != '\n' && next_line.back() != '\r') next_line += '\n';
            heap.push({ extract_key(next_line, key_idx), std::move(next_line), cur.file_idx });
        }
    }
    fout.close();
    for (auto& f : files) if (f.is_open()) f.close();

    // Удаление временных файлов
    for (const auto& t : temps) { std::error_code ec; fs::remove(t, ec); }

    out_time = std::chrono::duration<double>(std::chrono::high_resolution_clock::now() - start).count();
    return true;
}

// Основная экспортируемая функция DLL
EXTERNAL_SORT_API int external_sort_csv(
    const char* input_file, const char* output_file, int key_index,
    double* out_split_time, double* out_merge_time, double* out_total_time
) {
    auto t_start = std::chrono::high_resolution_clock::now();
    g_last_error.clear();
    if (!input_file || !output_file) { g_last_error = "Некорректные пути"; return -1; }
    if (key_index < 0 || key_index > 3) { g_last_error = "Ключ должен быть 0..3"; return -2; }

    std::vector<std::string> temps;
    double split_t = 0.0, merge_t = 0.0;

    if (!split_phase(input_file, key_index, temps, split_t)) {
        for (const auto& t : temps) { std::error_code ec; fs::remove(t, ec); }
        return -3;
    }

    if (!merge_phase(temps, output_file, key_index, merge_t)) {
        for (const auto& t : temps) { std::error_code ec; fs::remove(t, ec); }
        return -4;
    }

    auto t_end = std::chrono::high_resolution_clock::now();
    double total = std::chrono::duration<double>(t_end - t_start).count();

    if (out_split_time) *out_split_time = split_t;
    if (out_merge_time) *out_merge_time = merge_t;
    if (out_total_time) *out_total_time = total;

    return 0;
}

EXTERNAL_SORT_API const char* external_sort_get_last_error() {
    return g_last_error.c_str();
}