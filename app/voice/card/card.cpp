// The few calls of whisper.cpp that KOLONİ needs, with plain types: app/voice/worker.py loads them.
// From Kovan (voice/card/card.cpp, the same author).
#include "ggml-backend.h"
#include "whisper.h"

#include <cstdio>
#include <exception>
#include <string>

#ifdef _WIN32
#define SEEN extern "C" __declspec(dllexport)
using path_char = wchar_t;
static FILE *open_file(const path_char *path) { return _wfopen(path, L"rb"); }
#else
#define SEEN extern "C" __attribute__((visibility("default")))
using path_char = char; // UTF-8
static FILE *open_file(const path_char *path) { return fopen(path, "rb"); }
#endif

static void put(char *to, int size, const std::string &from) { snprintf(to, size, "%s", from.c_str()); }

// Opens the model on the best card and writes the card's name; null if that is not possible, with the reason.
SEEN void *koloni_open(const path_char *model, char *name, int size) try {
    whisper_log_set([](ggml_log_level level, const char *text, void *) {
        if (level == GGML_LOG_LEVEL_ERROR) fputs(text, stderr);
    }, nullptr);
    // A card of its own before one inside the processor, NVIDIA's before others. (A Mac has one: its own.)
    int best = -1, points = 0, at = 0;
    for (size_t i = 0; i < ggml_backend_dev_count(); ++i) {
        ggml_backend_dev_t card = ggml_backend_dev_get(i);
        const auto type = ggml_backend_dev_type(card);
        if (type != GGML_BACKEND_DEVICE_TYPE_GPU && type != GGML_BACKEND_DEVICE_TYPE_IGPU) continue;
        const std::string what = ggml_backend_dev_description(card);
        const int worth = type == GGML_BACKEND_DEVICE_TYPE_IGPU ? 1 : what.find("NVIDIA") == std::string::npos ? 2 : 3;
        if (worth > points) {
            points = worth;
            best = at;
            put(name, size, what);
        }
        ++at; // whisper.cpp counts the same two types
    }
    if (best < 0) {
        put(name, size, "no graphics card it can use");
        return nullptr;
    }
    FILE *file = open_file(model);
    if (!file) {
        put(name, size, "the model cannot be opened");
        return nullptr;
    }
    whisper_model_loader loader = {
        file,
        [](void *from, void *to, size_t count) { return fread(to, 1, count, static_cast<FILE *>(from)); },
        [](void *from) { return feof(static_cast<FILE *>(from)) != 0; },
        [](void *from) { fclose(static_cast<FILE *>(from)); },
    };
    whisper_context_params how = whisper_context_default_params();
    how.use_gpu = true;
    how.gpu_device = best;
    void *ear = whisper_init_with_params(&loader, how);
    if (!ear) put(name, size, "the model could not be loaded on " + std::string(name));
    return ear;
} catch (const std::exception &why) {
    put(name, size, why.what());
    return nullptr;
}

// Writes down 16 kHz sound. `language` is "tr", "en"... or empty to tell it by itself; `found` is the one it was.
// `prompt`: words it may meet (names), or empty. 0 if it went well.
SEEN int koloni_hear(void *ear, const float *sound, int count, const char *language, const char *prompt, char *found,
                     int found_size, char *text, int text_size) try {
    auto *whisper = static_cast<whisper_context *>(ear);
    whisper_full_params how = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    how.n_threads = 4;
    how.language = *language ? language : "auto";
    how.initial_prompt = *prompt ? prompt : nullptr;
    how.no_context = true; // nothing of the speech before; the prompt stays
    how.no_timestamps = true;
    how.greedy.best_of = 1;
    how.temperature_inc = 0; // no second try with chance in it
    how.print_progress = how.print_realtime = how.print_timestamps = how.print_special = false;
    if (whisper_full(whisper, how, sound, count) != 0) {
        put(text, text_size, "whisper.cpp could not write it down");
        return 1;
    }
    std::string all;
    for (int i = 0; i < whisper_full_n_segments(whisper); ++i) all += whisper_full_get_segment_text(whisper, i);
    const char *which = whisper_lang_str(whisper_full_lang_id(whisper));
    put(found, found_size, which ? which : "");
    put(text, text_size, all);
    return 0;
} catch (const std::exception &why) {
    put(text, text_size, why.what());
    return 2;
}
