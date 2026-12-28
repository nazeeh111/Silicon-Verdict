// Independent maximum-weight check. Input intervals are integral ps.
// Weights are exact multiples of 2^30, supplied in units of that amount.
// No hardware, simulator or acquisition interface.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <unordered_map>
#include <vector>

namespace {
using i64 = std::int64_t;
struct Span { int a, b; i64 weight; };
struct Choice { i64 mass; int next; };

void require(bool ok) {
    if (!ok) throw std::invalid_argument("invalid instance");
}

// Each row stores the weights of windows covering this coordinate,
// accumulated by left endpoint. The coordinates in a cell have identical
// memberships. Cell zero contains no window.
struct Problem {
    int low, step, needed, budget, extent;
    std::vector<Span> data;
    std::vector<int> left, part;
    std::vector<std::vector<i64>> prefix;
    std::array<std::unordered_map<i64, Choice>, 9> memo;

    Problem(int l, int s, int k, int n, const std::vector<Span>& rows)
        : low(l), step(s), needed(k), budget(n), extent(l) {
        require(l >= 1 && l <= 2000 && s > 0 && s <= 4000);
        require((k == 1 || k == 2) && 2 <= n && n <= 8);
        std::vector<int> cuts = {0};
        for (const auto& item: rows) {
            require(item.a >= low && item.a <= item.b && item.b <= 200000);
            require(item.weight > 0 && item.weight <= (i64{1} << 36));
            // Include even windows too short for two settings.
            data.push_back(item);
            cuts.push_back(item.a);
            cuts.push_back(item.b + 1);
            left.push_back(item.a);
            extent = std::max(extent, item.b);
        }
        for (auto* p: {&left, &cuts}) {
            std::sort(p->begin(), p->end());
            p->erase(std::unique(p->begin(), p->end()), p->end());
        }
        part.resize(extent + 1);
        int cell = 0;
        for (int x = 0; x <= extent; ++x) {
            while (cell + 1 < static_cast<int>(cuts.size()) && cuts[cell + 1] <= x) ++cell;
            part[x] = cell;
        }
        for (int x: cuts) {
            std::vector<i64> weights(cuts.size());
            for (auto w: data) if (w.a <= x && x <= w.b)
                weights[part[w.a]] += w.weight;
            for (std::size_t j = 1; j < weights.size(); ++j) weights[j] += weights[j-1];
            prefix.push_back(std::move(weights));
        }
    }
    int zone(int x) const {
        return x <= extent ? part[x] : static_cast<int>(prefix.size()) - 1;
    }

    // Recurse on the unchosen suffix. Earlier starts with no effect on any
    // remaining hit are merged. Keep the first maximizing choice, including
    // when extra levels are paid for but contribute no weight.
    Choice suffix(int remaining, int older, int last) {
        if (!remaining) return {0, 0};
        const int first = last ? last + step : low;
        if (needed == 1) older = 0;
        else {
            const auto& row = prefix[zone(first)];
            older = static_cast<int>(std::lower_bound(row.begin(), row.end(), row[older]) - row.begin());
        }
        auto& cache = memo[remaining];
        i64 key = static_cast<i64>(older) * 1000000 + last;
        auto iter = cache.find(key);
        if (iter != cache.end()) return iter->second;
        Choice best{-1, -1};
        const int after = zone(last);
        auto visit = [&](int pos) {
            const auto& weights = prefix[zone(pos)];
            // A hit completes the requirement exactly when the left end
            // follows the first boundary and precedes or equals the second.
            i64 earned = needed == 1 ? weights.back() - weights[after]
                                     : weights[after] - weights[older];
            i64 score = earned + suffix(remaining - 1, after, pos).mass;
            if (score > best.mass) best = {score, pos};
        };
        visit(first);
        for (auto it = std::upper_bound(left.begin(), left.end(), first);
             it != left.end(); ++it) visit(*it);
        cache.emplace(key, best);
        return best;
    }

    void free_solution() {
        int older = 0, last = 0;
        for (int j = budget; j > 0; --j) {
            auto answer = suffix(j, older, last);
            if (j == budget) std::cout << answer.mass;
            std::cout << ' ' << answer.next;
            older = zone(last);
            last = answer.next;
        }
        std::cout << '\n';
    }

    // Exhaust *all* potentially useful integer spacings. For each spacing
    // the first optimal start is low or a left end aligned with a probe.
    // With two hits a wider spacing than every window is useless. With one
    // hit a spacing larger than the union span can score only one point.
    void uniform_solution() const {
        require(budget == 4);
        int cap = step;
        for (auto row: data)
            cap = std::max(cap, row.b - (needed == 2 ? row.a : left.front()));
        i64 best = -1;
        int start = 0, spacing = 0;
        for (int d = step; d <= cap; ++d) {
            auto test = [&](int x) {
                if (x < low) return;
                i64 sum = 0;
                int old = 0, recent = 0;
                for (int j = 0, pos = x; j < 4 && pos <= extent; ++j, pos += d) {
                    int here = part[pos];
                    const auto& active = prefix[here];
                    if (needed == 1) sum += active.back() - active[recent];
                    else sum += active[recent] - active[old];
                    old = recent;
                    recent = here;
                }
                if (sum > best || (sum == best && d == spacing && x < start)) {
                    best = sum;
                    spacing = d;
                    start = x;
                }
            };
            test(low);
            for (int a: left)
                for (int j = 0; j <= 4 - needed && a - j * d >= low; ++j) test(a - j * d);
        }
        std::cout << best;
        for (int i = 0; i < 4; ++i) std::cout << ' ' << start + i * spacing;
        std::cout << '\n';
    }
};
} // namespace

int main() {
    int lower, step, hits, budget, count;
    try {
        while (std::cin >> lower >> step >> hits >> budget >> count) {
            require(0 <= count && count <= 396);
            std::vector<Span> spans(count);
            for (auto& r: spans) require(bool(std::cin >> r.a >> r.b >> r.weight));
            Problem problem(lower, step, hits, budget, spans);
            problem.free_solution();
            if (budget == 4) problem.uniform_solution();
            std::cout << std::flush;
        }
        require(std::cin.eof());
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 2;
    }
}
