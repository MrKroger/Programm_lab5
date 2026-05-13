#pragma once
#ifndef EXTERNAL_SORT_H
#define EXTERNAL_SORT_H

#ifdef _WIN32
#ifdef EXTERNAL_SORT_EXPORTS
#define EXTERNAL_SORT_API __declspec(dllexport)
#else
#define EXTERNAL_SORT_API __declspec(dllimport)
#endif
#else
#define EXTERNAL_SORT_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

    /**
     * @brief Внешняя сортировка CSV-файла
     * @param input_file        Путь к исходному файлу (UTF-8)
     * @param output_file       Путь к отсортированному файлу (UTF-8)
     * @param key_index         Индекс колонки (0:порода, 1:кличка, 2:возраст, 3:вес)
     * @param out_split_time    Время фазы разбиения (сек, может быть nullptr)
     * @param out_merge_time    Время фазы слияния (сек, может быть nullptr)
     * @param out_total_time    Общее время (сек, может быть nullptr)
     * @return 0 при успехе, отрицательное число при ошибке
     */
    EXTERNAL_SORT_API int external_sort_csv(
        const char* input_file,
        const char* output_file,
        int key_index,
        double* out_split_time,
        double* out_merge_time,
        double* out_total_time
    );

    /** @brief Получить текст последней ошибки */
    EXTERNAL_SORT_API const char* external_sort_get_last_error();

#ifdef __cplusplus
}
#endif

#endif // EXTERNAL_SORT_H