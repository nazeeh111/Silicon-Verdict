// Independent full enumeration of all four edge movements at every power pad.
// Coordinates and areas use nanometres and square nanometres throughout.
#include <algorithm>
#include <array>
#include <iostream>
#include <stdexcept>
#include <vector>

using Box = std::array<int, 4>;
using namespace std;

static void check(bool ok) {
    if (!ok) throw runtime_error("unexpected power-array geometry");
}

static long long dist2(const Box& a, const Box& b) {
    long long x = max({0, a[0]-b[2], b[0]-a[2]});
    long long y = max({0, a[1]-b[3], b[1]-a[3]});
    return x*x + y*y;
}

struct Optimum {
    int gain;
    Box box;
    void improve(const Optimum& q) {
        if (q.gain > gain || (q.gain == gain && q.box < box)) *this = q;
    }
};

static void scan(int x, int y, const vector<Box>& all, int wires) {
    const Box old = {x-920, y-145, x+920, y+145};
    vector<pair<Box,int>> local;
    int copies = 0;
    // The farthest possible new point lies less than 90 nm from the old pad.
    // Test a strictly larger neighborhood without using any face bounds.
    for (int i = 0; i < int(all.size()); ++i) {
        const Box& obj = all[i];
        if (i < wires && obj == old) {
            ++copies;
        } else if (dist2(old, obj) <= 520LL * 520) {
            local.emplace_back(obj, i < wires ? 240*240 : 420*420);
        }
    }
    check(copies == 2);
    vector<Optimum> best(16, {0, old});
    for (int b=0; b<=75; b+=5)
    for (int t=0; t<=75; t+=5)
    for (int l=0; l<=45; l+=5)
    for (int r=0; r<=45; r+=5) {
        Box trial = {old[0]-l, old[1]-b, old[2]+r, old[3]+t};
        int width = trial[2]-trial[0], height = trial[3]-trial[1];
        if (height > 390 || width > 1930) continue;
        if (min({trial[0], trial[1], 202080-trial[2],154980-trial[3]}) < 420) continue;
        bool legal = true;
        for (const auto& rule : local) {
            if (dist2(trial, rule.first) < rule.second) {
                legal = false;
                break;
            }
        }
        if (!legal) continue;
        int cost = max({b,t,l,r}) / 5;
        best[cost].improve({width * height - 1840*290, trial});
    }
    for (int k=0; k<16; ++k) {
        if (k) best[k].improve(best[k-1]);
        cout << x << ' ' << y << ' ' << k*5 << ' ' << best[k].gain;
        for (auto z : best[k].box) cout << ' ' << z;
        cout << '\n';
    }
}

int main() {
    int w,h,n,m;
    check(bool(cin >> w >> h >> n >> m));
    check(w==202080 && h==154980 && n==21573 && m==1109);
    vector<Box> all(n+m);
    for (auto& box : all) {
        for (int& v : box) check(bool(cin >> v) && v >= 0 && v%5 == 0);
        check(box[0]<box[2] && box[1]<box[3] && box[2]<=w && box[3]<=h);
    }
    char extra;
    check(!(cin >> extra));
    for (int row=0; row<40; ++row)
    for (int col=0; col<4; ++col)
        scan((row%2 ? 12880 : 16980) + col*50000, (row+1)*3780, all, n);
}
