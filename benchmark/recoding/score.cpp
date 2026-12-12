// SPDX-License-Identifier: Apache-2.0
// Score four legal recodings. One next-token decision per prompt, local GGUF only.
#include "llama.h"
#include <array>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using std::string;
using std::vector;

static vector<llama_token> tokenize(const llama_vocab * vocab, const string & text) {
    vector<llama_token> tokens(text.size()+16);
    const auto n = llama_tokenize(vocab, text.c_str(), text.size(), tokens.data(),
                                  tokens.size(), false, true);
    if (n < 1) throw std::runtime_error("tokenization failed");
    tokens.resize(n);
    return tokens;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        std::cerr << "Usage: score MODEL.gguf CPU_BACKEND_OR_DASH PROMPT.txt ...\n";
        return 2;
    }
    if (string(argv[2]) != "-" && !ggml_backend_load(argv[2])) {
        std::cerr << "Cannot load the specified CPU backend\n";
        return 2;
    }
    llama_backend_init();
    auto mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    auto *model = llama_model_load_from_file(argv[1], mp);
    if (!model) return 2;
    const llama_vocab * vocab = llama_model_get_vocab(model);
    auto cp = llama_context_default_params();
    cp.n_ctx = 1024;
    cp.n_batch = 1024;
    cp.n_threads = cp.n_threads_batch = 2;
    auto *ctx = llama_init_from_model(model, cp);
    if (!ctx) return 2;
    std::array<llama_token, 4> options;
    for (int i = 0; i < 4; ++i) {
        const auto label = tokenize(vocab, string(1, 'A'+i));
        if (label.size() != 1) throw std::runtime_error("label is not a single token");
        options[i] = label.front();
    }
    for (int i = 3; i < argc; ++i) {
        std::ifstream f(argv[i]);
        if (!f) throw std::runtime_error("unreadable prompt");
        string prompt((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
        if (prompt.empty() || prompt.size() > 8192) return 2;
        string chat = "<|im_start|>user\n" + prompt +
                      "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n";
        auto tokens = tokenize(vocab, chat);
        if (tokens.size() > cp.n_ctx) throw std::runtime_error("over context");
        llama_memory_clear(llama_get_memory(ctx), true);
        auto batch = llama_batch_get_one(tokens.data(), tokens.size());
        if (llama_decode(ctx, batch) != 0) throw std::runtime_error("inference failed");
        const auto *logits = llama_get_logits_ith(ctx, -1);
        if (!logits) return 2;
        std::cout << tokens.size() << std::setprecision(9);
        for (const auto id: options) {
            if (!std::isfinite(logits[id])) throw std::runtime_error("invalid score");
            std::cout << ' ' << id << ' ' << logits[id];
        }
        std::cout << std::endl;
    }
    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
}
