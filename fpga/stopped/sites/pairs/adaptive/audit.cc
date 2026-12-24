// SPDX-License-Identifier: Apache-2.0
// Independent check. Build joint partitions by sorting the raw observations.
// Visit address choices in order of the most classes allowed to stop next.
// The output lists every selected query for comparison to the submitted tree.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <numeric>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace {
using std::array;
using std::pair;
using std::vector;
using Id = std::uint16_t;
using Group = vector<Id>;
constexpr int SIZE = 912, CUT = 486, INPUT_COUNT = 65536, NEVER = 2000000;
using Partition = array<Id, SIZE>;
vector<Partition> words;
vector<int> inputs;

void check(bool yes) {
    if (!yes) throw std::runtime_error("malformed independent cost calculation");
}
int take() {
    // Nonnegative two-byte values, high byte first.
    int a = std::cin.get(), b = std::cin.get();
    check(a >= 0 && b >= 0);
    return 256 * a + b;
}
void send(int i) {
    check(i >= 0 && i < INPUT_COUNT);
    std::cout.put(char(i >> 8));
    std::cout.put(char(i & 255));
}

void inventory() {
    const int c = take();
    check(c >= 1 && c <= 4096);
    vector<vector<unsigned char>> raw(c, vector<unsigned char>(INPUT_COUNT));
    for (auto& col : raw) {
        std::cin.read(reinterpret_cast<char*>(col.data()), INPUT_COUNT);
        check(std::cin.gcount() == INPUT_COUNT);
    }
    array<array<int, 8>, SIZE> rows;
    for (auto& row : rows) for (int& k : row) {
        k = take();
        check(k < c);
    }
    check(std::cin.get() == std::char_traits<char>::eof());

    std::map<Partition, int> first;
    array<pair<std::uint64_t, Id>, SIZE> order;
    for (int x = 0; x < INPUT_COUNT; ++x) {
        for (int j = 0; j < SIZE; ++j) {
            std::uint64_t r = 0;
            for (int k = 0; k < 8; ++k)
                r |= std::uint64_t(raw[rows[j][k]][x]) << (8 * k);
            order[j] = {r, Id(j)};
        }
        std::sort(order.begin(), order.end());
        Partition p;
        int begin = 0;
        for (int i = 0; i < SIZE; ++i) {
            if (order[i].first != order[begin].first) begin = i;
            p[order[i].second] = order[begin].second;
        }
        auto item = first.emplace(p, x);
        send(item.first->second);
        if (item.second) {
            inputs.push_back(x);
            words.push_back(p);
        }
    }
    check(inputs.size() < INPUT_COUNT);
    send(int(inputs.size()));
    for (const auto& row : words) for (Id k : row) send(k);
    std::cout.flush();
    check(bool(std::cout));
    std::cerr << "sorted digit vectors, distinct partitions " << inputs.size() << std::endl;
}

// A mask 1, 2 or 3 means exactly one survivor in each represented image.
// Mask 4 means at least one image still has two or more survivors.
struct Action {
    int total;
    int index;
};
using Key = std::tuple<int, int, Group>;
std::map<Key, Action> done;

bool decided(const Group& g) {
    const auto count = std::count_if(g.begin(), g.end(), [](Id i) { return i < CUT; });
    return count <= 1 && int(g.size()) - count <= 1;
}

vector<Group> branches(const Group& g, int q) {
    std::map<Id, Group> children;
    for (Id i : g) children[words[q][i]].push_back(i);
    vector<Group> more;
    for (const auto& t : children) if (!decided(t.second)) more.push_back(t.second);
    return more;
}

// At least these many survivors pay for a further probe. A state is
// feasible only if each healthy response can also stop within its allowance.
int pending(const Group& g, const Partition& p, int lastHealthy) {
    array<unsigned char, SIZE> mask{};
    int open = int(g.size());
    for (Id id : g) {
        unsigned char bit = (id < CUT) ? 1 : 2;
        auto& code = mask[p[id]];
        if (code == 4) continue;
        if (code & bit) {
            open += (code == 3) ? 2 : 1;
            code = 4;
        } else {
            code |= bit;
            --open;
        }
    }
    if (lastHealthy >= 0 && mask[p[lastHealthy]] == 4) return NEVER;
    return open;
}

Action evaluate(const Group& g, int budget, int h) {
    check(!decided(g));
    int good = -1;
    for (int id : {0, CUT})
        if (std::find(g.begin(), g.end(), id) != g.end()) good = id;
    if (good == -1) h = budget;
    if (h <= 0 || budget <= 0) return {NEVER, -1};
    auto memo = done.emplace(Key{budget, h, g}, Action{NEVER, -1});
    Action& best = memo.first->second;
    if (!memo.second) return best;

    int m = int(g.size());
    vector<pair<int, int>> options;
    for (int j = 0; j < int(words.size()); ++j) {
        int count = pending(g, words[j], h == 1 ? good : -1);
        if (count == 0) return best = {m, j};
        if (budget > 1 && count < NEVER) options.emplace_back(count, j);
    }
    std::sort(options.begin(), options.end());
    for (const auto& candidate : options) {
        int q = candidate.second;
        if (candidate.first + m > best.total) break;
        if (candidate.first + m == best.total && q >= best.index) continue;
        auto rest = branches(g, q);
        // A constant query is dominated by deleting that step.
        if (rest.size() == 1 && rest[0] == g) continue;
        int total = m, open = candidate.first;
        for (const auto& child : rest) {
            open -= int(child.size());
            total += evaluate(child, budget - 1, h - 1).total;
            if (total + open > best.total) break;
        }
        if (total + open <= best.total && total < NEVER) {
            check(open == 0);
            if (total < best.total || q < best.index) best = {total, q};
        }
    }
    return best;
}

void inspect(const Group& g, int budget, int h) {
    int q = evaluate(g, budget, h).index;
    check(q >= 0);
    std::cout << inputs[q];
    for (Id id : g) std::cout << ' ' << id;
    std::cout << '\n';
    for (const auto& b : branches(g, q)) inspect(b, budget - 1, h - 1);
}

void run(const std::string& label, int start, int stop, int cap, int h) {
    Group g(stop - start);
    std::iota(g.begin(), g.end(), start);
    Action solution = evaluate(g, cap, h);
    std::cerr << label << " minimum " << solution.total << " states " << done.size() << std::endl;
    check(solution.index >= 0);
    std::cout << "POLICY " << label << ' ' << solution.total << ' ' << inputs[solution.index] << '\n';
    inspect(g, cap, h);
    std::cout << "END" << std::endl;
}
}

int main() {
    std::ios::sync_with_stdio(false);
    try {
        inventory();
        for (const auto& r : words) check(r[0] == r[CUT]);
        run("joint", 0, SIZE, 5, 5);
        run("healthy", 0, SIZE, 5, 3);
        run("original", 0, CUT, 5, 5);
        run("exchange", CUT, SIZE, 4, 4);
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
    return 0;
}
