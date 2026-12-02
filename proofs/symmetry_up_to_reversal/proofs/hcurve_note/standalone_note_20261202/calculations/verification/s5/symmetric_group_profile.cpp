#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <numeric>
#include <queue>
#include <sstream>
#include <string>
#include <sys/resource.h>
#include <vector>

using Perm = std::array<uint8_t,5>;
using Profile = std::array<uint16_t,7>;
using Clock = std::chrono::steady_clock;

struct CaseData {
  std::string id, source;
  int original_n=0, free_n=0, original_rel_n=0, reduced_rel_n=0;
  std::vector<int> original_ids, free_ids, edge_start;
  std::vector<std::vector<int>> original_rels, reduced_rels, images;
  std::array<std::vector<int>,3> tail, head;
};

static std::vector<int> read_word(std::istringstream& in, int n) {
  std::vector<int> out; for (int i=0;i<n;i++) { int x; if(!(in>>x)) throw std::runtime_error("bad word"); out.push_back(x); } return out;
}
static CaseData read_case(const std::string& path) {
  std::ifstream f(path); if(!f) throw std::runtime_error("cannot open input");
  CaseData c; std::string line, tag;
  if(!std::getline(f,line)) throw std::runtime_error("empty input");
  { std::istringstream in(line); in>>tag>>c.id; if(tag!="CASE") throw std::runtime_error("bad CASE header"); }
  if(!std::getline(f,line)) throw std::runtime_error("missing META");
  { std::istringstream in(line); in>>tag>>c.original_n>>c.free_n>>c.original_rel_n>>c.reduced_rel_n; if(tag!="META") throw std::runtime_error("bad META"); }
  if(!std::getline(f,line) || line.rfind("SOURCE\t",0)!=0) throw std::runtime_error("missing SOURCE"); c.source=line.substr(7);
  auto get_ids=[&](const char* expected){ if(!std::getline(f,line)) throw std::runtime_error("missing ID line"); std::istringstream in(line); in>>tag; if(tag!=expected) throw std::runtime_error("bad ID line"); std::vector<int> v; int x; while(in>>x)v.push_back(x); return v; };
  c.original_ids=get_ids("ORIG_IDS"); c.free_ids=get_ids("FREE_IDS"); c.edge_start=get_ids("EDGE_START");
  if((int)c.original_ids.size()!=c.original_n || (int)c.free_ids.size()!=c.free_n || c.edge_start.size()!=5) throw std::runtime_error("input dimensions mismatch");
  for(int i=0;i<c.original_rel_n;i++) { if(!std::getline(f,line))throw std::runtime_error("truncated OR"); std::istringstream in(line); int n; in>>tag>>n; if(tag!="OR")throw std::runtime_error("expected OR"); c.original_rels.push_back(read_word(in,n)); }
  for(int i=0;i<c.reduced_rel_n;i++) { if(!std::getline(f,line))throw std::runtime_error("truncated RR"); std::istringstream in(line); int n; in>>tag>>n; if(tag!="RR")throw std::runtime_error("expected RR"); c.reduced_rels.push_back(read_word(in,n)); }
  c.images.resize(c.original_n);
  for(int i=0;i<c.original_n;i++) { if(!std::getline(f,line))throw std::runtime_error("truncated IM"); std::istringstream in(line); int ix,n; in>>tag>>ix>>n; if(tag!="IM" || ix<0 || ix>=c.original_n)throw std::runtime_error("bad IM"); c.images[ix]=read_word(in,n); }
  for(int i=0;i<3;i++) { if(!std::getline(f,line))throw std::runtime_error("truncated PT"); std::istringstream in(line); int ix,n; in>>tag>>ix>>n; if(tag!="PTAIL"||ix!=i)throw std::runtime_error("bad PTAIL"); c.tail[i]=read_word(in,n); }
  for(int i=0;i<3;i++) { if(!std::getline(f,line))throw std::runtime_error("truncated PH"); std::istringstream in(line); int ix,n; in>>tag>>ix>>n; if(tag!="PHEAD"||ix!=i)throw std::runtime_error("bad PHEAD"); c.head[i]=read_word(in,n); }
  return c;
}

struct Group {
  int degree, n;
  std::vector<Perm> p;
  std::map<Perm,int> idx;
  std::vector<uint8_t> mul, inv;
  std::vector<std::string> ctype;
  std::vector<std::pair<int,int>> representatives;
  int identity=0;
  explicit Group(int d):degree(d),n(1) {
    for(int i=2;i<=degree;i++)n*=i;
    std::array<uint8_t,5> v{0,1,2,3,4};
    do { p.push_back(v); } while(std::next_permutation(v.begin(),v.begin()+degree));
    if((int)p.size()!=n)throw std::runtime_error("permutation generation error");
    for(int i=0;i<n;i++)idx[p[i]]=i;
    mul.resize(n*n); inv.resize(n); ctype.resize(n);
    for(int i=0;i<n;i++) {
      Perm q{0,1,2,3,4};
      for(int j=0;j<degree;j++)q[p[i][j]]=j;
      inv[i]=idx.at(q);
      std::vector<int> lens; std::array<bool,5> seen{};
      for(int j=0;j<degree;j++)if(!seen[j]){int k=j,len=0;while(!seen[k]){seen[k]=true;len++;k=p[i][k];}lens.push_back(len);}
      std::sort(lens.begin(),lens.end(),std::greater<int>());
      std::ostringstream os;for(size_t k=0;k<lens.size();k++){if(k)os<<',';os<<lens[k];}ctype[i]=os.str();
    }
    for(int a=0;a<n;a++)for(int b=0;b<n;b++){
      Perm q{0,1,2,3,4}; for(int j=0;j<degree;j++)q[j]=p[a][p[b][j]];
      mul[a*n+b]=idx.at(q);
    }
    std::map<std::string,std::vector<int>> cls;
    for(int i=0;i<n;i++)cls[ctype[i]].push_back(i);
    for(const auto& kv:cls)representatives.push_back({kv.second.front(),(int)kv.second.size()});
  }
  inline int product(int a,int b)const{return mul[a*n+b];}
  int eval(const std::vector<int>& w,const std::vector<int>& assignment)const {
    int acc=identity;
    for(int t:w){int v=assignment[std::abs(t)-1];if(t<0)v=inv[v];acc=product(acc,v);}
    return acc;
  }
};

struct Enumerator {
  const Group& g;
  std::vector<int16_t> subgroup_cache;
  std::map<Profile,uint64_t> profile;
  uint64_t enumerated=0, accepted_unweighted=0, hom_weighted=0, verified_original=0;
  bool invariant_profile=true;
  int subgroup_order(int a,int b) {
    if(a>b)std::swap(a,b); size_t key=(size_t)a*g.n+b;
    if(subgroup_cache[key])return subgroup_cache[key];
    std::vector<uint8_t> seen(g.n,0); std::vector<int> stack{g.identity}; seen[g.identity]=1;
    int gens[4]={a,b,g.inv[a],g.inv[b]};
    while(!stack.empty()) {int x=stack.back();stack.pop_back();for(int y:gens){int z=g.product(x,y);if(!seen[z]){seen[z]=1;stack.push_back(z);}}}
    int count=0;for(uint8_t x:seen)count+=x;
    subgroup_cache[key]=count;return count;
  }
  explicit Enumerator(const Group& gg):g(gg),subgroup_cache(gg.n*gg.n,0){}
};

static bool passes(const std::vector<std::vector<int>>& rels,const Group& g,const std::vector<int>& a) {
  for(const auto& r:rels)if(g.eval(r,a)!=g.identity)return false;return true;
}

static int run(const CaseData& c,int degree,double sec,uint64_t assignment_cap,const std::string& output) {
  Group g(degree); Enumerator e(g); auto start=Clock::now(); auto deadline=start+std::chrono::milliseconds((int64_t)(sec*1000));
  uint64_t raw_assignments=1;for(int i=0;i<c.free_n;i++)raw_assignments*=g.n;
  uint64_t normalized=0;for(size_t k=0;k<g.representatives.size();k++){uint64_t x=1;for(int i=1;i<c.free_n;i++)x*=g.n;normalized+=x;}
  uint64_t total=std::min(normalized,assignment_cap); bool complete=(total==normalized);
  uint64_t taken=0; std::vector<int> assignment(c.free_n);
  const auto& reps=g.representatives;
  bool timeout=false;
  for(size_t ri=0;ri<reps.size() && taken<total && !timeout;ri++) {
    int rep=reps[ri].first, weight=reps[ri].second; assignment[0]=rep;
    uint64_t suffix=1;for(int i=1;i<c.free_n;i++)suffix*=g.n;
    for(uint64_t code=0;code<suffix && taken<total;code++) {
      if((taken&0x3ffff)==0 && Clock::now()>deadline){timeout=true;break;}
      uint64_t x=code;for(int pos=1;pos<c.free_n;pos++){assignment[pos]=x%g.n;x/=g.n;}
      ++taken;++e.enumerated;
      if(!passes(c.reduced_rels,g,assignment))continue;
      ++e.accepted_unweighted;
      std::vector<int> original(c.original_n);
      for(int i=0;i<c.original_n;i++)original[i]=g.eval(c.images[i],assignment);
      if(!passes(c.original_rels,g,original))throw std::runtime_error("reconstructed original relator failed: "+c.id);
      ++e.verified_original; e.hom_weighted+=weight;
      int edge[5];for(int i=0;i<5;i++)edge[i]=original[c.edge_start[i]];
      int tail[3],head[3];for(int i=0;i<3;i++){tail[i]=g.eval(c.tail[i],assignment);head[i]=g.eval(c.head[i],assignment);}
      // The two H-vertex relations are checked among original relators; hence the
      // third local meridian is a word in the first two, so pair-cache is exact.
      Profile k{};for(int i=0;i<5;i++){
        auto it=std::find_if(reps.begin(),reps.end(),[&](auto q){return g.ctype[edge[i]]==g.ctype[q.first];});
        k[i]=(uint16_t)(it-reps.begin());
      }
      k[5]=(uint16_t)e.subgroup_order(tail[0],tail[1]);
      k[6]=(uint16_t)e.subgroup_order(head[0],head[1]);
      e.profile[k]+=weight;
    }
  }
  if(taken<normalized)complete=false;
  uint64_t mismatches=0;
  for(const auto& kv:e.profile){Profile t=kv.first;std::swap(t[1],t[4]);std::swap(t[2],t[3]);std::swap(t[5],t[6]);auto it=e.profile.find(t);uint64_t other=it==e.profile.end()?0:it->second;if(other!=kv.second)mismatches++;}
  e.invariant_profile=complete && mismatches==0;
  const double elapsed=std::chrono::duration<double>(Clock::now()-start).count();
  struct rusage usage{}; getrusage(RUSAGE_SELF,&usage);
#if defined(__APPLE__)
  const uint64_t max_rss_bytes=(uint64_t)usage.ru_maxrss;
#else
  const uint64_t max_rss_bytes=(uint64_t)usage.ru_maxrss*1024ULL;
#endif
  std::ofstream out(output);if(!out)throw std::runtime_error("cannot write output");
  out<<"schema\thgraph-symmetric-group-profile-v1\n";
  out<<"id\t"<<c.id<<"\n"<<"group\tS"<<degree<<"\n";
  out<<"status\t"<<(complete?"complete":"partial")<<"\n";
  out<<"degree\t"<<degree<<"\n"<<"free_generators\t"<<c.free_n<<"\n";
  out<<"raw_assignments\t"<<raw_assignments<<"\n"<<"normalized_assignments\t"<<normalized<<"\n";
  out<<"assignment_cap\t"<<assignment_cap<<"\n"<<"assignments_examined\t"<<taken<<"\n";
  out<<"accepted_reduced_assignments_unweighted\t"<<e.accepted_unweighted<<"\n";
  out<<"original_relators_reconstructed_and_verified\t"<<e.verified_original<<"\n";
  out<<"weighted_homomorphism_count\t"<<e.hom_weighted<<"\n";
  out<<"profile_entries\t"<<e.profile.size()<<"\n";
  out<<"revrot_profile_mismatched_keys\t"<<(complete?std::to_string(mismatches):std::string("unknown"))<<"\n";
  out<<"full_profile_revrot_symmetric\t"<<(complete?(mismatches==0?"true":"false"):"unknown")<<"\n";
  out<<"elapsed_seconds\t"<<elapsed<<"\n";
  out<<"max_rss_bytes\t"<<max_rss_bytes<<"\n";
  out<<"subgroup_pair_cache_entries\t"<<std::count_if(e.subgroup_cache.begin(),e.subgroup_cache.end(),[](int16_t x){return x!=0;})<<"\n";
  for(const auto& kv:e.profile){out<<"P";for(int i=0;i<7;i++){out<<'\t';if(i<5)out<<g.ctype[reps[kv.first[i]].first];else out<<kv.first[i];}out<<'\t'<<kv.second<<"\n";}
  out.close();
  std::cout<<c.id<<"\tS"<<degree<<"\t"<<(complete?"complete":"partial")<<"\t"<<taken<<"/"<<normalized<<"\tweighted="<<e.hom_weighted<<"\tprofiles="<<e.profile.size()<<"\tmismatch="<<(complete?std::to_string(mismatches):"unknown")<<"\telapsed="<<elapsed<<"\tmaxrss="<<max_rss_bytes<<"\n";
  return complete?0:2;
}

int main(int argc,char**argv) {
  if(argc!=6){std::cerr<<"usage: helper DEGREE INPUT OUTPUT SECONDS ASSIGNMENT_CAP\n";return 64;}
  try {int d=std::stoi(argv[1]);if(d<3||d>5)throw std::runtime_error("degree must be 3, 4, or 5");auto c=read_case(argv[2]);double sec=std::stod(argv[4]);uint64_t cap=std::stoull(argv[5]);return run(c,d,sec,cap,argv[3]);}
  catch(const std::exception& e){std::cerr<<"ERROR: "<<e.what()<<"\n";return 1;}
}
