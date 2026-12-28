// Direct enumeration on the original H-curve presentation. All indices of meridians start at one.
#include <algorithm>
#include <iostream>
#include <map>
#include <array>
#include <vector>
#include <cassert>
using namespace std;
using P=array<int,6>;
using Word=vector<int>;
constexpr int N=720;
int M[N][N],I[N],C[N][N],full[N][N],type[N];
vector<int> six,mixed;
struct Pair{int p,q,weight;};
vector<Pair> normalized;
int generates_many(const vector<int>& gens){
 bool seen[N]={true};int buf[N]={0},size=1;
 for(int i=0;i<size;i++)for(int j:gens){
    int v=M[buf[i]][j];if(!seen[v]){seen[v]=true;buf[size++]=v;}
 }
 return size;
}
int generates(int a,int b){
 if(full[a][b])return full[a][b];
 int size=generates_many({a,b});return full[a][b]=full[b][a]=size;
}
void setup(){
 P v{0,1,2,3,4,5};vector<P> G;map<P,int> idx;
 do{
    int i=G.size();G.push_back(v);idx[v]=i;int hist[7]={};bool used[6]={};
    for(int a=0;a<6;a++)if(!used[a]){
        int k=0,b=a;do{used[b]=true;b=v[b];k++;}while(b!=a);
        hist[k]++;
    }
    if(hist[6])six.push_back(i);
    if(hist[3]&&hist[2]&&hist[1])mixed.push_back(i);
 }while(next_permutation(v.begin(),v.end()));
 assert(G.size()==N&&six.size()==120&&mixed.size()==120);
 for(int a=0;a<N;a++)for(int b=0;b<N;b++){
    for(int i=0;i<6;i++)v[i]=G[a][G[b][i]];
    int x=idx.at(v);M[a][b]=x;if(!x)I[a]=b;
 }
 for(int a=0;a<N;a++)for(int b=0;b<N;b++)C[a][b]=M[M[a][b]][I[a]];
 // Fix the plus-tail image. Group plus-head choices under its centralizer.
 int p=mixed.front(),total=0;
 for(int q:six){
    int least=q,st=0;
    for(int j=0;j<N;j++)if(C[j][p]==p){least=min(least,C[j][q]);st+=C[j][q]==q;}
    if(least==q){assert(st>0&&N%st==0);normalized.push_back({p,q,N/st});total+=N/st;}
 }
 assert(total==120*120);
}
int get(){int x;cin>>x;assert(cin);return x;}
struct Step{int kind,over,from,to;};
struct Diagram{
 int n,z,pt,ph,mt,mh,k,seed[3],a[64]={},ns;
 Step steps[32];
 vector<Word> rels;
 int signedval(int g)const{return g>0?a[g]:I[a[-g]];}
 int eval(const Word& w)const{int x=0;for(int j:w)x=M[x][signedval(j)];return x;}
 bool complete(){
    // Solve each remaining vertex or crossing relation with one unknown occurrence.
    for(int i=mt;i<=n;i++)a[i]=-1;
    int missing=n-mt+1;
    while(missing){
        int before=missing;
        for(auto& w:rels){
            int pos=-1;
            for(int j=0;j<int(w.size());j++)if(a[abs(w[j])]<0){
                if(pos>=0){pos=-2;break;}pos=j;
            }
            if(pos<0)continue;
            int v=0;
            for(int j=1;j<int(w.size());j++)v=M[v][signedval(w[(pos+j)%w.size()])];
            a[abs(w[pos])]=w[pos]>0?I[v]:v;missing--;
        }
        assert(missing<before);
    }
    for(auto& w:rels)if(eval(w)!=0)return false;
    return true;
 }
 long long count(int input){
    n=input;z=get();assert(get()==1&&get()==1);
    int l=get(),h=get();pt=z+1;ph=z+2;mt=z+3;mh=mt+l;
    assert(n==z+2+l+h&&n<64);k=get();assert(k>=1&&k<=3);
    for(int i=0;i<k;i++)seed[i]=get();
    ns=z-1;assert(ns<32);
    for(int i=0;i<ns;i++)steps[i]={get(),get(),get(),get()};
    for(int i=0;i<3;i++){
        Word w(get());for(int &s:w)s=get();rels.push_back(w);
    }
    for(int i=0;i<n-5;i++){
        Word w(4);for(int &s:w)s=get();rels.push_back(w);
    }
    assert(cin);long long strict=0;
    for(auto [p,q,weight]:normalized){
        a[pt]=p;a[ph]=q;
        int limit=k==1?120:(k==2?14400:1728000);
        for(int code=0;code<limit;code++){
            a[seed[0]]=six[code%120];
            if(k>=2)a[seed[1]]=six[code/120%120];
            if(k==3)a[seed[2]]=six[code/14400];
            bool ok=true;
            for(int j=0;j<ns;j++){
                const auto& u=steps[j];int b=signedval(u.over);
                if(u.kind==3)a[u.to]=C[b][a[u.from]];
                else if(u.kind==1)a[u.from]=C[I[b]][a[u.to]];
                else if(a[u.to]!=C[b][a[u.from]]){ok=false;break;}
            }
            if(ok&&generates(a[1],p)==N&&generates(a[z],q)==N&&complete()){
                assert(rels[2].size()==4);
                if(generates_many({signedval(rels[2][0]),signedval(rels[2][1]),signedval(rels[2][2]),signedval(rels[2][3])})==N)strict+=weight;
            }
        }
    }
    return strict;
 }
};
int main(){
 ios::sync_with_stdio(false);cin.tie(nullptr);setup();
 int n;while(cin>>n){Diagram d;cout<<d.count(n)<<'\n';}
}
