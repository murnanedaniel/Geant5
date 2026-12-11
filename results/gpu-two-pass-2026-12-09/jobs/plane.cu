// Cost per plane of a slab walk on the device: 384 slices (48 layers of 8 materials), double precision, cross section
// table per material and energy, side planes, time limit. Walk lengths follow from sampled optical depth.
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <vector>
#include <chrono>
struct S { double *x,*y,*z,*u,*v,*w,*t,*mfp,*e; int* out; int* np; };
struct G { double const* zp; int const* mat; double const* xs; };  // 385 planes, 384 materials, xs[mat][3][64]
__global__ void walk(S s, G g, int n) {
  int i = blockIdx.x*blockDim.x + threadIdx.x; if (i >= n) return;
  double x=s.x[i],y=s.y[i],z=s.z[i],u=s.u[i],v=s.v[i],w=s.w[i],t=s.t[i],m=s.mfp[i];
  double le=log(s.e[i]/1e-3)*(63/log(1e6)); int b=(int)le; double f=le-b; if(b>62){b=62;f=1;}
  double mac[8][3]; for(int k=0;k<8;++k) for(int p=0;p<3;++p){double const*a=g.xs+(k*3+p)*64+b; mac[k][p]=a[0]+f*(a[1]-a[0]);}
  int lo=0,hi=384; while(hi-lo>1){int q=(lo+hi)/2; if(g.zp[q]<=z)lo=q; else hi=q;}
  int j=lo, c=0, st=0;
  while(true){
    double d=((w>0?g.zp[j+1]:g.zp[j])-z)/w; int k=g.mat[j];
    double tot=mac[k][0]+mac[k][1]+mac[k][2]; double l=m/tot;
    double xs=x+u*d, ys=y+v*d;
    if(l<d){x+=u*l;y+=v*l;z+=w*l;t+=l/299.792458;st=1;break;}
    if(fabs(xs)>600+0.1*z||fabs(ys)>1500){st=2;break;}
    x=xs;y=ys;z=(w>0?g.zp[j+1]:g.zp[j]);m-=d*tot;t+=d/299.792458;++c;
    if(t>25.5){st=3;break;}
    j+=(w>0?1:-1); if(j<0||j>383){st=4;break;}
  }
  s.x[i]=x;s.y[i]=y;s.z[i]=z;s.t[i]=t;s.mfp[i]=m;s.out[i]=st;s.np[i]=c;
}
template<class T> T* up(std::vector<T> const& h){T* d;cudaMalloc(&d,h.size()*sizeof(T));cudaMemcpy(d,h.data(),h.size()*sizeof(T),cudaMemcpyHostToDevice);return d;}
int main(){
  double th[8]={1.9,0.4,0.5,0.3,0.6,0.3,0.5,0.75}, lam[8]={10,150,60,120,60,100,150,30000};
  std::vector<double> zp(385); std::vector<int> mat(384); for(int i=0;i<384;++i){zp[i+1]=zp[i]+th[i%8];mat[i]=i%8;}
  std::vector<double> xs(8*3*64); for(int k=0;k<8;++k)for(int p=0;p<3;++p)for(int b=0;b<64;++b)xs[(k*3+p)*64+b]=(1./3)/lam[k];
  G g{up(zp),up(mat),up(xs)};
  for(int n: {8192,65536,131072,1048576}){
    auto r=[]{return (rand()+.5)/(RAND_MAX+1.);};
    std::vector<double> x(n),y(n),z(n),u(n),v(n),w(n),t(n),m(n),e(n);
    for(int i=0;i<n;++i){x[i]=600*(2*r()-1);y[i]=1400*(2*r()-1);z[i]=zp[384]*r();double c=2*r()-1,ph=6.283185*r(),q=sqrt(1-c*c);u[i]=q*cos(ph);v[i]=q*sin(ph);w[i]=c;m[i]=-log(r());t[i]=8;e[i]=pow(10,-1+2*r());}
    double best=1e9; long planes=0; double avg=0;
    for(int rep=0;rep<12;++rep){
      S s{up(x),up(y),up(z),up(u),up(v),up(w),up(t),up(m),up(e),up(std::vector<int>(n)),up(std::vector<int>(n))};
      cudaDeviceSynchronize(); auto a=std::chrono::steady_clock::now(); walk<<<(n+255)/256,256>>>(s,g,n); cudaDeviceSynchronize();
      best=std::min(best,std::chrono::duration<double>(std::chrono::steady_clock::now()-a).count());
      std::vector<int> c(n); cudaMemcpy(c.data(),s.np,n*4,cudaMemcpyDeviceToHost); planes=0; for(int q:c)planes+=q; avg=double(planes)/n;
      for(void* p:{(void*)s.x,(void*)s.y,(void*)s.z,(void*)s.u,(void*)s.v,(void*)s.w,(void*)s.t,(void*)s.mfp,(void*)s.e,(void*)s.out,(void*)s.np}) cudaFree(p);
    }
    printf("n %8d  planes/walk %.1f  time %.1f us  ns/walk %.2f  ns/plane %.3f\n",n,avg,best*1e6,best*1e9/n,best*1e9/planes);
  }
}
