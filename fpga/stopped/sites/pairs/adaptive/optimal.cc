// SPDX-License-Identifier: Apache-2.0
// Exact total cost of a deterministic interrogation with two depth caps.
// Column numbers are canonical responses across BOTH images at one input.
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <stdexcept>
#include <vector>
namespace {
using namespace std;
using Index=uint16_t;
using State=vector<Index>;
constexpr unsigned n=912, split=486, queries=781;
constexpr int impossible=1000000;
struct Choice { int cost, address; };
const Choice fail{impossible,-1};
using Memo=map<State,Choice>;
struct Test { unsigned address; array<Index,n> id; };
vector<Test> probes;
array<array<Memo,6>,6> memo{};
map<State,int> once;
void need(bool ok){ if(!ok) throw runtime_error("adaptive cost input or certificate"); }
unsigned get16(){
    int a=cin.get(), b=cin.get(); need(a>=0 && b>=0);
    return unsigned(a+b*256);
}
void read_probes(){
    need(get16()==queries);
    for(unsigned i=0;i<queries;++i){
        Test test{};test.address=get16();
        need(i==0?test.address==0:test.address>probes.back().address);
        for(unsigned j=0;j<n;++j){
            unsigned id=get16();
            need(id<=j && (id==j || test.id[id]==id));
            test.id[j]=Index(id);
        }
        probes.push_back(test);
    }
    need(cin.get()==char_traits<char>::eof());
}
bool complete(const State& s){
    return s.size()<=1 || (s.size()==2 && s.front()<split && s.back()>=split);
}
bool healthy(const State& s){
    return s.front()==0 || binary_search(s.begin(),s.end(),split);
}
int separating(const State& s) {
    auto it=once.find(s);
    if(it!=once.end()) return it->second;
    array<array<unsigned,2>,n> stamp{};
    int ans=-1;unsigned gen=0;
    for(const auto& x:probes){
        ++gen;bool ok=true;
        for(auto i:s) {
            auto& tag=stamp[x.id[i]][i>=split];
            if(tag==gen) {ok=false;break;}
            tag=gen;
        }
        if(ok){ans=int(x.address);break;}
    }
    return once.emplace(s,ans).first->second;
}
// A terminal branch costs nothing further. If the other image still has
// multiple candidates we must keep even a singleton in this image.
vector<State> partition(const State& s,const Test& x){
    array<short,n> table{};
    vector<State> result;
    for(auto i:s){
        auto& a=table[x.id[i]];
        if(!a) {result.emplace_back();a=short(result.size());}
        result[a-1].push_back(i);
    }
    result.erase(remove_if(result.begin(),result.end(),complete),result.end());
    sort(result.begin(),result.end(),[](const State& a,const State& b){return a.size()>b.size();});
    return result;
}
Choice solve(const State& s,int left,int allowance){
    if(complete(s)) return {0,-1};
    if(left==0) return fail;
    if(!healthy(s)) allowance=left;
    if(!allowance) return fail;
    auto& saved=memo[left][allowance];
    auto got=saved.find(s);
    if(got!=saved.end()) return got->second;
    int size=int(s.size());
    int simple=separating(s);
    if(simple>=0) return {size,simple};
    if(left==1) return fail;
    Choice best=fail;
    for(const auto& x:probes){
        auto groups=partition(s,x);
        if(groups.empty() || groups.front().size()==s.size()) continue;
        int cost=size;
        for(auto& g:groups) cost+=int(g.size());
        if(cost>=best.cost) continue;
        for(const auto& g:groups){
            int d=solve(g,left-1,allowance-1).cost;
            cost+=d-int(g.size());
            if(cost>=best.cost) break;
        }
        if(cost<best.cost) best={cost,int(x.address)};
    }
    return saved.emplace(s,best).first->second;
}
int emit(const State& s,int left,int allowance){
    if(complete(s)) return 0;
    if(!healthy(s)) allowance=left;
    auto choice=solve(s,left,allowance);
    need(choice.cost<impossible);
    cout<<choice.address;
    for(auto c:s)cout<<' '<<c;
    cout<<'\n';
    const auto& test=*find_if(probes.begin(),probes.end(),[&](const Test& q){return q.address==unsigned(choice.address);});
    int count=int(s.size());
    for(auto& g:partition(s,test)) count+=emit(g,left-1,allowance-1);
    need(count==choice.cost);
    return count;
}
void run(const string& label,unsigned begin,unsigned end,int cap,int health){
    State s;
    for(unsigned i=begin;i<end;++i)s.push_back(Index(i));
    auto result=solve(s,cap,health);
    cout<<"POLICY "<<label<<' '<<result.cost<<' '<<result.address<<'\n';
    if(result.cost<impossible) emit(s,cap,health);
    cout<<"END"<<endl;
    size_t total=0;
    for(const auto& a:memo)for(const auto& b:a)total+=b.size();
    cerr<<label<<": "<<result.cost<<" initial "<<result.address<<" memo "<<total<<" examined "<<once.size()<<endl;
}
}
int main(){
    ios::sync_with_stdio(false);
    try {
        read_probes();
        run("joint",0,n,5,5);
        run("healthy",0,n,5,3);
        run("original",0,split,5,5);
        run("exchange",split,n,4,4);
    } catch(const exception& e){cerr<<e.what()<<'\n';return 1;}
    return 0;
}
