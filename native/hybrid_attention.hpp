// Experimental compact causal attention predictor; deterministic integer decoder.
// Q,K,V are learned byte lookup projections; attention + residual + FFN + output.
// Format BHT1: stride, confidence gate %, then signed int8 tensors in row-major order.
struct TinyAttention {
  static constexpr int D=16, W=8, V=257;
  static constexpr size_t N=3*V*D+2*D*D+256*D+256;
  static constexpr size_t Bytes=N+6;
  std::vector<uint8_t> blob;
  void load(const uint8_t* p,size_t n) {
    if(n!=Bytes || std::memcmp(p,"BHT1",4) || p[4]<1 || p[4]>64 || p[5]>100)
      throw ArchiveError("invalid BHT1 model");
    blob.assign(p,p+n);
  }
  int w(size_t i) const { int x=blob[6+i]; return x<128?x:x-256; }
  static int clip(int x) {return std::max(-127,std::min(127,x));}
  // Integer approximation of 2^(x/16), x <= 0; positive floor.
  static uint32_t expweight(int x) {
    unsigned t=unsigned(std::min(240,std::max(0,-x)));
    unsigned k=t/16,r=t%16;
    return std::max(1u, (65536u-r*2048u)>>k);
  }
  bool active(size_t pos,const std::array<uint32_t,256>& f) const {
    if(blob.empty() || pos%blob[4]) return false;
    uint32_t sum=0,m=0; for(auto x:f){sum+=x;m=std::max(m,x);}
    return uint64_t(m)*100 < uint64_t(sum)*blob[5];
  }
  void frequencies(const uint8_t* h,size_t pos,std::array<uint32_t,256>& f) const {
    int tokens[W]; for(int j=0;j<W;++j) tokens[j]=pos>=size_t(W-j)?h[pos-W+j]:256;
    int last=tokens[W-1], scores[W], mx=-1000000;
    for(int j=0;j<W;++j){int s=0;for(int d=0;d<D;++d)s+=w(last*D+d)*w(V*D+tokens[j]*D+d); scores[j]=s/256;mx=std::max(mx,scores[j]);}
    int64_t a[D]={}; uint32_t den=0;
    for(int j=0;j<W;++j){uint32_t z=expweight(scores[j]-mx);den+=z;for(int d=0;d<D;++d)a[d]+=int64_t(z)*w(2*V*D+tokens[j]*D+d);}
    int x[D], hidden[D], y[D]; size_t off=3*V*D;
    for(int d=0;d<D;++d)x[d]=clip(int(a[d]/den)+w(last*D+d));
    for(int d=0;d<D;++d){int s=0;for(int i=0;i<D;++i)s+=w(off+d*D+i)*x[i];hidden[d]=std::max(0,clip(s/32));}
    off+=D*D;
    for(int d=0;d<D;++d){int s=0;for(int i=0;i<D;++i)s+=w(off+d*D+i)*hidden[i];y[d]=clip(x[d]+s/32);}
    off+=D*D; int logits[256];mx=-1000000;
    for(int c=0;c<256;++c){int s=0;for(int d=0;d<D;++d)s+=w(off+c*D+d)*y[d];logits[c]=s/64+w(off+256*D+c)/2;mx=std::max(mx,logits[c]);}
    uint64_t total=0; for(int c=0;c<256;++c){f[c]=expweight(logits[c]-mx);total+=f[c];}
    for(auto& z:f)z=1+uint32_t(uint64_t(z)*16000/total);
  }
};
TinyAttention neural;
struct HybridMixer {
  uint32_t weight=16384;
  bool used=false;
  std::array<uint32_t,256> stat{},net{};
  void mix(const uint8_t* h,size_t pos,std::array<uint32_t,256>& f){
    used=neural.active(pos,f); if(!used)return;
    neural.frequencies(h,pos,net);stat=f;
    uint32_t a=0,b=0;for(int i=0;i<256;++i){a+=stat[i];b+=net[i];}
    for(int i=0;i<256;++i){stat[i]=1+uint32_t(uint64_t(stat[i])*16000/a);net[i]=1+uint32_t(uint64_t(net[i])*16000/b);f[i]=std::max(1u,uint32_t((uint64_t(stat[i])*(65536-weight)+uint64_t(net[i])*weight)>>16));}
  }
  void update(int s){if(!used)return;int64_t a=stat[s],b=net[s];int64_t d=(b-a)*512/(a+b);weight=uint32_t(std::clamp<int64_t>(int64_t(weight)+d,512,65024));used=false;}
  void reset(){weight=16384;used=false;}
};
