// SPDX-License-Identifier: Apache-2.0
// Standalone C++17 reader. Input is the two original row-major captures.
// No simulation, optimizer, stored class labels, mask arithmetic or solver.
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <tuple>
#include <utility>
#include <vector>
using namespace std;

constexpr unsigned domain = 65536, row_bytes = 10 * domain;
using Word = uint64_t;
using Code = array<unsigned,8>;
using Probe = array<Word,3>;
using Class = pair<unsigned,unsigned>; // known controller, case number
using Group = vector<Class>;

static void require(bool value, const string& text) {
    if (!value) throw runtime_error(text);
}

static Word word(const unsigned char* p) {
    Word v=0;
    for (int j=7;j>=0;--j) v = (v<<8) | p[j];
    return v;
}

static Word reference(unsigned i) {
    return Word((21*(i%256)+25*(i/256))%256)*UINT64_C(0x0101010101010101);
}

struct Image {
    vector<Code> recipes;
    vector<string> cols;
    vector<unsigned> distinct;

    Word get(unsigned k, unsigned i) const {
        Word data=0;
        for (auto t:recipes[k]) data=(data<<8)|static_cast<unsigned char>(cols[t][i]);
        return data; // reversed lane order. Equality is unchanged.
    }

    void read(istream& input, const string& mode, ostream& challenges) {
        ofstream table(mode+".csv");
        table<<"left,right,case,response,kind,detected,alias,alias_case,wrong,unanimous,direct_miss,both_miss,cancel\n";
        map<string,unsigned> names;
        map<Code,unsigned> classes;
        map<Probe,unsigned> old;
        vector<unsigned char> line(row_bytes);
        vector<vector<bool>> changed(42,vector<bool>(domain));
        vector<pair<unsigned,unsigned>> labels;
        for(unsigned left=0;left<=42;++left) labels.emplace_back(left,0);
        for(unsigned left=1;left<=41;++left)
            for(unsigned right=left+1;right<=41;++right) labels.emplace_back(left,right);
        for(unsigned k=0;k<labels.size();++k){
            input.read(reinterpret_cast<char*>(line.data()),row_bytes);
            require(input.gcount()==row_bytes,"truncated stream");
            const auto [left,right]=labels[k];
            Code code;
            for(unsigned j=0;j<8;++j){
                string col(domain,0);
                for(unsigned t=0;t<domain;++t) col[t]=char(line[10*t+j]);
                auto edge=names.emplace(col,unsigned(names.size()));
                if(edge.second) cols.push_back(col);
                code[j]=edge.first->second;
            }
            recipes.push_back(code);
            if(k==42) continue; // isolated control is outside this class family
            const auto entry=classes.emplace(code,k);
            if(entry.second) distinct.push_back(k);
            const unsigned rep=entry.first->second;
            Probe test={word(&line[190]),word(&line[300]),word(&line[470])};
            if(k<=41) require(old.emplace(test,rep).first->second==rep,"original aliases");

            unsigned wrong=0,unanimous=0,direct=0,both=0,cancel=0;
            for(unsigned i=0;i<domain;++i) {
                const auto* p=&line[10*i];
                const bool mismatch=word(p)!=reference(i);
                if(!k) require(!mismatch && p[8]==i%256 && p[9]==255-i%256,"healthy image");
                if(k<=41){changed[k][i]=mismatch; continue;}
                if(!mismatch) {
                    if(changed[left][i] && changed[right][i]) ++cancel;
                    continue;
                }
                ++wrong;
                if(!all_of(p+1,p+8,[&](unsigned char v){return v==p[0];})) continue;
                ++unanimous;
                if(p[8]!=i%256) continue;
                ++direct;
                if(p[9]!=255-i%256) continue;
                ++both;
                challenges<<mode<<' '<<left<<' '<<right<<' '<<i;
                for(unsigned h=0;h<10;++h) challenges<<' '<<unsigned(p[h]);
                challenges<<'\n';
            }
            if(k<=41) continue;
            const bool seen=word(&line[60])!=reference(6);
            const string kind=rep==0?"healthy":rep<=41?"single":"new";
            const auto prior=old.find(test);
            const bool alias=kind=="new" && prior!=old.end();
            table<<left<<','<<right<<','<<k<<','<<rep<<','<<kind<<','<<seen<<','
                 <<(alias?(prior->second?"single":"healthy"):"none")<<',';
            if(alias) table<<prior->second;
            table<<','<<wrong<<','<<unanimous<<','<<direct<<','<<both<<','<<cancel<<'\n';
        }
        require(table.good() && recipes.size()==863,"case table");
        cout<<mode<<" classes "<<distinct.size()<<'\n';
    }
};

static array<Image,2> images;
static Word value(Class s, unsigned i) { return images[s.first].get(s.second,i); }

static void greedy(bool detect) {
    vector<Group> remaining;
    for(unsigned mode=0;mode<2;++mode){
        Group group;
        for(unsigned k:images[mode].distinct) group.emplace_back(mode,k);
        remaining.push_back(group);
    }
    // Minimize the count of still-indistinguishable pairs by brute force.
    vector<Word> buf;
    while(!remaining.empty()){
        unsigned best=domain,smallest=UINT32_MAX;
        for(unsigned i=0;i<domain;++i){
            unsigned score=0;
            for(const auto& group:remaining){
                if(detect) {
                    Word baseline=value(group.front(),i);
                    for(size_t k=1;k<group.size();++k)
                        if(value(group[k],i)==baseline) ++score;
                } else {
                    buf.resize(group.size());
                    for(size_t k=0;k<group.size();++k) buf[k]=value(group[k],i);
                    sort(buf.begin(),buf.end());
                    unsigned run=0;
                    for(size_t k=1;k<buf.size();++k) {
                        run=buf[k]==buf[k-1]?run+1:0;
                        score+=run;
                    }
                }
                if(score>=smallest) break; // ascending addresses implement ties
            }
            if(score<smallest){smallest=score;best=i;}
        }
        cout<<(detect?"detect":"diagnose")<<' '<<best<<' '<<smallest<<'\n';
        vector<Group> next;
        for(const auto& group:remaining){
            map<Word,Group> split;
            for(Class k:group) split[value(k,best)].push_back(k);
            for(auto& item:split){
                auto& part=item.second;
                if(part.size()>1 && (!detect || !part.front().second)) next.push_back(part);
            }
        }
        require(best<domain && next.empty()==(smallest==0),"greedy count");
        remaining.swap(next);
    }
}

int main(int argc, char** argv) {
    try {
        ios::sync_with_stdio(false);
        require(argc==1 || argc==3,"zero or two input paths required");
        ofstream raw("misses.txt");
        for(unsigned j=0;j<2;++j){
            string mode=j?"exchange4":"four";
            if(argc==3) {
                ifstream f(argv[1+j],ios::binary);
                images[j].read(f,mode,raw);
                require(f.peek()==EOF && f.eof() && !f.bad(),"trailing capture bytes");
            } else images[j].read(cin,mode,raw);
        }
        if(argc==1) require(cin.peek()==EOF && cin.eof() && !cin.bad(),"trailing input");
        raw.close();
        require(raw.good(),"challenge recording");
        greedy(true); greedy(false);
        return 0;
    } catch(const exception& ex) {
        cerr<<ex.what()<<'\n';
        return 2;
    }
}
