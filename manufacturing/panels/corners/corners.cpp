// Integer-grid local rectangle exchanges. Distances in units of 5 nm.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <set>
#include <stdexcept>
#include <string>
#include <tuple>
#include <utility>
#include <vector>
using namespace std;
namespace {
#ifdef TINY
constexpr int S = 3, M = 8, G = 5;
#else
constexpr int S = 200, M = 1000, G = 84;
#endif
struct R {
  int x = 0, y = 0, u = 0, v = 0;
};
using L = vector<R>;
using V = vector<int>;
int area(R b) { return (b.u - b.x) * (b.v - b.y); }
[[maybe_unused]] long long sum(const L &v) {
  long long s = 0;
  for (auto b : v)
    s += area(b);
  return s;
}
int dist(int x, int u, int y, int v) { return max({0, y - u, x - v}); }
long long d2(R a, R b) {
  long long x = dist(a.x, a.u, b.x, b.u), y = dist(a.y, a.v, b.y, b.v);
  return x * x + y * y;
}
[[maybe_unused]] bool lower(R a, R b) {
  return tie(a.x, a.y, a.u, a.v) < tie(b.x, b.y, b.u, b.v);
}
void insist(bool b) {
  if (!b)
    throw runtime_error("bad geometry");
}
int ceil_index(const V &v, int x) {
  return int(lower_bound(v.begin(), v.end(), x) - v.begin());
}
int floor_index(const V &v, int x) {
  return int(upper_bound(v.begin(), v.end(), x) - v.begin()) - 1;
}
array<int, G + 1> vert = []() {
  array<int, G + 1> a{};
  for (int i = 0, j = G; i <= G; i++) {
    while (j > 0 && i * i + (j - 1) * (j - 1) >= G * G)
      --j;
    a[i] = j;
  }
  return a;
}();
void check(const L &v, const L &metal, R boundary) {
  for (size_t j = 0; j < v.size(); ++j) {
    auto r = v[j];
    insist(boundary.x <= r.x && r.u <= boundary.u && boundary.y <= r.y &&
           r.v <= boundary.v);
    insist(r.u - r.x >= S && r.u - r.x <= M && r.v - r.y >= S &&
           r.v - r.y <= M);
    for (auto w : metal)
      insist(d2(r, w) >= G * G);
    for (size_t i = 0; i < j; i++)
      insist(d2(v[i], r) >= G * G);
  }
}
// Retain exact obstacle offsets and every original box edge. The search
// chooses only from this finite lattice and does not optimize over all grids.
void uniq(V &pos) {
  sort(pos.begin(), pos.end());
  pos.erase(unique(pos.begin(), pos.end()), pos.end());
}
[[maybe_unused]] V mesh(int a, int b, const L &obs, const L &old,
                        bool horizontal, int step) {
  V pos;
  auto add = [&](int x) {
    if (a <= x && x <= b)
      pos.push_back(x);
  };
  add(a);
  add(b);
  for (auto r : obs) {
    int q = horizontal ? r.x : r.y, p = horizontal ? r.u : r.v;
    add(q - G);
    add(p + G);
  }
  for (auto r : old) {
    for (int t : {horizontal ? r.x : r.y, horizontal ? r.u : r.v}) {
      add(t);
      add(t - G);
      add(t + G);
    }
  }
  uniq(pos);
  int k = pos.size();
  for (int i = 0; i < k; i++) {
    int x = pos[i];
    for (int d : {S, M, S + G, M + G}) {
      add(x - d);
      add(x + d);
    }
  }
  if (step)
    for (int x = a; x <= b; x += step)
      add(x);
  uniq(pos);
  return pos;
}
struct Answer {
  R a, b;
  int total = 0;
  void offer(R x, R y) {
    int v = area(x) + area(y);
    if (v > total) {
      a = x;
      b = y;
      total = v;
    }
  }
};
struct Solution {
  array<R, 4> boxes{};
  int total = 0;
  void offer(Answer x, Answer y) {
    if (x.total + y.total > total) {
      boxes = {x.a, x.b, y.a, y.b};
      total = x.total + y.total;
    }
  }
  void offer(R a, R b) {
    if (area(a) + area(b) > total) {
      boxes = {a, b, R(), R()};
      total = area(a) + area(b);
    }
  }
  L get() const {
    L v;
    for (auto b : boxes)
      if (area(b))
        v.push_back(b);
    return v;
  }
};
// Entries in corners[f] are best *single* rectangles in a prefix or a
// reflected prefix. A rectangle can use any number of elementary cells.
// A cell is blocked if its interior approaches a fixed shape too closely.
struct Grid {
  V X, Y;
  int w, h, stride;
  vector<unsigned char> free;
  array<L, 4> corners;
  Grid(V v, V u, const L &obs)
      : X(std::move(v)), Y(std::move(u)), w(int(X.size()) - 1),
        h(int(Y.size()) - 1), stride(w + 1), free(stride * (h + 1), 1) {
    insist(w > 0 && h > 0 && w < 10000 && h < 10000);
    for (auto b : obs) {
      int il = max(0, floor_index(X, b.x - G));
      int ir = min(w, ceil_index(X, b.u + G));
      // The forbidden set is open, so equality at a clearance is allowed.
      for (int i = il; i < ir; i++) {
        int dy = vert[min(G, dist(X[i], X[i + 1], b.x, b.u))];
        if (!dy)
          continue;
        int j0 = max(0, floor_index(Y, b.y - dy)),
            j1 = min(h, ceil_index(Y, b.v + dy));
        for (int j = j0; j < j1; j++)
          free[id(i, j)] = 0;
      }
    }
  }
  int id(int i, int j) const { return i + j * stride; }
  R best(int f, int i, int j) const { return corners[f][id(i, j)]; }
  void corner(int f) {
    // Reflect to lower left. The histogram remembers the first unblocked
    // row in each column. Earlier taller bars can be skipped as a group.
    bool rx = f & 1, ry = f & 2;
    V xs(w + 1), ys(h + 1), left(w + 1), bottom(h + 1), base(w + 1),
        jump(w + 1);
    for (int i = 0; i <= w; i++)
      xs[i] = rx ? -X[w - i] : X[i];
    for (int i = 0; i <= h; i++)
      ys[i] = ry ? -Y[h - i] : Y[i];
    for (int i = 0; i <= w; i++)
      left[i] = ceil_index(xs, xs[i] - M);
    for (int j = 0; j <= h; j++)
      bottom[j] = ceil_index(ys, ys[j] - M);
    auto offset = [&](int i, int j) {
      return id(rx ? w - i : i, ry ? h - j : j);
    };
    L &p = corners[f];
    p.assign(free.size(), {});
    for (int j = 1; j <= h; j++) {
      for (int i = 1; i <= w; i++) {
        R ans = p[offset(i - 1, j)], up = p[offset(i, j - 1)];
        if (area(up) > area(ans))
          ans = up;
        if (!free[id(rx ? w - i : i - 1, ry ? h - j : j - 1)]) {
          base[i] = j;
          jump[i] = 0;
        } else {
          int k = i - 1;
          while (k > 0 && base[k] <= base[i])
            k = jump[k];
          jump[i] = k;
          // For a fixed lower endpoint the longest permitted width weakly
          // dominates every shorter one. Move to the first bar with a strictly
          // higher base. It can only reduce the maximum permitted height.
          for (k = i; k > left[i]; k = jump[k]) {
            int low = max(bottom[j], base[k]);
            int height = ys[j] - ys[low];
            if (height < S || height * (xs[i] - xs[left[i]]) <= area(ans))
              break;
            int prior = max(left[i], jump[k]);
            int width = xs[i] - xs[prior];
            if (width >= S && height * width > area(ans)) {
              ans = {rx ? -xs[i] : xs[prior], ry ? -ys[j] : ys[low],
                     rx ? -xs[prior] : xs[i], ry ? -ys[low] : ys[j]};
            }
          }
        }
        p[offset(i, j)] = ans;
      }
    }
  }
  Solution solve() {
    for (int f = 0; f < 4; f++)
      corner(f);
    V right(w + 1), top(h + 1);
    for (int i = 0; i <= w; i++)
      right[i] = ceil_index(X, X[i] + G);
    for (int j = 0; j <= h; j++) {
      top[j] = ceil_index(Y, Y[j] + G);
    }
    // A straight cut separates two child regions. Each child may use
    // a single rectangle or another cut perpendicular to the first.
    vector<Answer> west(w + 1), east(w + 1), south(h + 1), north(h + 1);
    for (int i = 0; i <= w; i++) {
      west[i].offer(best(0, i, h), {});
      east[i].offer(best(1, i, h), {});
    }
    for (int j = 0; j <= h; j++) {
      south[j].offer(best(0, w, j), {});
      north[j].offer(best(2, w, j), {});
      for (int i = 0; i <= w; i++) {
        if (right[i] <= w) {
          south[j].offer(best(0, i, j), best(1, right[i], j));
          north[j].offer(best(2, i, j), best(3, right[i], j));
        }
        if (top[j] <= h) {
          west[i].offer(best(0, i, j), best(2, i, top[j]));
          east[i].offer(best(1, i, j), best(3, i, top[j]));
        }
      }
    }
    Solution ans;
    ans.offer(west[w], Answer{});
    ans.offer(south[h], Answer{});
    for (int i = 0; i <= w; i++)
      if (right[i] <= w)
        ans.offer(west[i], east[right[i]]);
    for (int j = 0; j <= h; j++)
      if (top[j] <= h)
        ans.offer(south[j], north[top[j]]);
    // Diagonal-only clearances. The x-ordered pair can be SW/NE or NW/SE.
    for (int j = 1; j < h; j++)
      for (int i = 1; i < w; i++)
        for (int code : {0, 2}) {
          R a = best(code, i, j);
          if (a.u != X[i] || (code ? a.y : a.v) != Y[j] ||
              area(a) + area(best(3 - code, i, j)) <= ans.total)
            continue;
          for (int t = i + 1; t < right[i] && t < w; t++) {
            if (area(a) + area(best(3 - code, t, j)) <= ans.total)
              break;
            int delta = vert[X[t] - X[i]];
            int k = code ? floor_index(Y, Y[j] - delta)
                         : ceil_index(Y, Y[j] + delta);
            if (k > 0 && k < h)
              ans.offer(a, best(3 - code, t, k));
          }
        }
    return ans;
  }
};

// Each pass visits deterministic small neighborhoods. A pass does not
// claim to optimize a full component or an arbitrary four-rectangle set.
struct Search {
  int w, h;
  int edge = G;
  bool perimeter = false;
  L traces, placed;
  long long initial;
  int trials = 0, improve = 0;
  long long cells = 0;
  int edits[6][6] = {};
  void parse() {
    int n, k;
    insist(bool(cin >> w >> h >> n >> k >> initial));
    insist(w == 202080 && h == 154980 && n > 0 && n < 50000 && k > 0 &&
           k < 3000 && initial > 0 && initial < 11000000000LL);
    w /= 5;
    h /= 5;
    for (int i = 0; i < n + k; i++) {
      int x, y, u, v;
      insist(bool(cin >> x >> y >> u >> v));
      insist(!(x % 5 || y % 5 || u % 5 || v % 5));
      insist(x >= 0 && y >= 0 && u > x && v > y && u <= 5 * w && v <= 5 * h);
      (i < n ? traces : placed).push_back({x / 5, y / 5, u / 5, v / 5});
    }
    string extra;
    insist(!(cin >> extra));
    insist(is_sorted(traces.begin(), traces.end(), lower));
    check(placed, traces, {edge, edge, w - edge, h - edge});
  }
  void visit(const V &trial, int pad, int step) {
    R bounds{w, h, 0, 0};
    L current;
    for (int i : trial) {
      R r = placed[i];
      if (!area(r))
        return;
      bounds = {min(bounds.x, r.x), min(bounds.y, r.y), max(bounds.u, r.u),
                max(bounds.v, r.v)};
      current.push_back(r);
    }
    R b = {max(edge, bounds.x - pad), max(edge, bounds.y - pad),
           min(w - edge, bounds.u + pad), min(h - edge, bounds.v + pad)};
    L fixed;
    for (auto r : traces) {
      if (r.x > b.u + G)
        break;
      if (r.u <= b.x - G || r.y >= b.v + G || r.v <= b.y - G)
        continue;
      if (d2(r, b) < G * G)
        fixed.push_back(r);
    }
    for (int i = 0; i < int(placed.size()); i++) {
      if (!area(placed[i]) || d2(placed[i], b) >= G * G ||
          find(trial.begin(), trial.end(), i) != trial.end())
        continue;
      fixed.push_back(placed[i]);
    }
    V x = mesh(b.x, b.u, fixed, current, true, step),
      y = mesh(b.y, b.v, fixed, current, false, step);
    Grid g(std::move(x), std::move(y), fixed);
    cells += g.w * g.h;
    Solution best = g.solve();
    ++trials;
    if (best.total <= sum(current))
      return;
    L v = best.get();
    check(v, fixed, b);
    ++edits[current.size()][v.size()];
    ++improve;
    for (int i : trial)
      placed[i] = R{};
    sort(v.begin(), v.end(), lower);
    for (size_t i = 0; i < v.size(); i++) {
      if (i < trial.size())
        placed[trial[i]] = v[i];
      else
        placed.push_back(v[i]);
    }
  }
  void cycle(int card, int pad, int step, int radius, bool back) {
    sort(placed.begin(), placed.end(), lower);
    set<V> seen;
    int n = placed.size();
    // Defer new shapes outside replacement slots until the next pass.
    if (back)
      reverse(placed.begin(), placed.end());
    for (int i = 0; i < n; i++)
      if (area(placed[i])) {
        auto b = placed[i];
        if (perimeter && min({b.x, b.y, w - b.u, h - b.v}) > edge + S)
          continue;
        vector<pair<long long, int>> neighbors;
        for (int j = 0; j < n; j++)
          if (j != i && area(placed[j])) {
            auto d = d2(placed[i], placed[j]);
            if (d <= 1LL * radius * radius)
              neighbors.push_back({d, j});
          }
        sort(neighbors.begin(), neighbors.end());
        int z = neighbors.size();
        V core{i};
        if (card == 1) {
          visit(core, pad, step);
          continue;
        }
        if (z < card - 1)
          continue;
        for (int j = 0; j < card - 2; j++)
          core.push_back(neighbors[j].second);
        for (int j = card - 2; j < min(z, card + 1); j++) {
          V trial = core;
          trial.push_back(neighbors[j].second);
          sort(trial.begin(), trial.end());
          if (seen.insert(trial).second)
            visit(trial, pad, step);
        }
      }
    placed.erase(remove_if(placed.begin(), placed.end(),
                           [](R r) { return area(r) == 0; }),
                 placed.end());
    sort(placed.begin(), placed.end(), lower);
    cerr << "Pass " << card << " " << pad << " " << step << " " << back << " "
         << trials << " " << cells << " " << improve << " " << placed.size()
         << " " << initial + 25 * sum(placed) << endl;
  }
  void report() {
    check(placed, traces, {edge, edge, w - edge, h - edge});
    for (int i = 1; i <= 4; i++)
      for (int j = 1; j <= 4; j++)
        if (edits[i][j])
          cerr << i << "->" << j << " " << edits[i][j] << "\n";
    for (auto r : placed)
      cout << r.x * 5 << " " << r.y * 5 << " " << r.u * 5 << " " << r.v * 5
           << "\n";
  }
};
} // namespace
#ifdef TINY
// Batch interface for the independent exhaustive oracle only.
int main() try {
  int nx, ny, count;
  while (cin >> nx >> ny >> count) {
    insist(2 <= nx && nx <= 40 && 2 <= ny && ny <= 40 && count >= 0 &&
           count <= 60);
    V x(nx), y(ny);
    L obs(count);
    for (auto &i : x)
      insist(bool(cin >> i) && i >= 0 && i <= 150);
    for (auto &j : y)
      insist(bool(cin >> j) && j >= 0 && j <= 150);
    insist(is_sorted(x.begin(), x.end()) &&
           adjacent_find(x.begin(), x.end()) == x.end());
    insist(is_sorted(y.begin(), y.end()) &&
           adjacent_find(y.begin(), y.end()) == y.end());
    for (auto &v : obs) {
      insist(bool(cin >> v.x >> v.y >> v.u >> v.v));
      insist(v.x >= -150 && v.y >= -150 && v.x < v.u && v.y < v.v &&
             v.u <= 300 && v.v <= 300);
    }
    Grid g(x, y, obs);
    auto a = g.solve();
    check(a.get(), obs, {x.front(), y.front(), x.back(), y.back()});
    cout << a.total;
    for (auto r : a.get())
      cout << " " << r.x << " " << r.y << " " << r.u << " " << r.v;
    cout << "\n";
  }
} catch (const exception &e) {
  cerr << e.what() << endl;
  return 2;
}
#else
int main(int argc, char **argv) try {
  Search f;
  insist(argc == 3 || argc == 4);
  if (argc == 4) {
    f.edge = stoi(argv[3]);
    insist(f.edge >= 42 && f.edge <= G);
    f.perimeter = true;
  }
  f.parse();
  int step = stoi(argv[1]), pad = stoi(argv[2]);
  insist(10 <= step && step <= 100 && 0 <= pad && pad <= 500);
  for (int card : {2, 3, 4, 1})
    f.cycle(card, pad, step, 245, card % 2);
  f.report();
} catch (const exception &e) {
  cerr << e.what() << endl;
  return 2;
}
#endif
