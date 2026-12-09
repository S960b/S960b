#include <stdio.h>
#include <string.h>
#include <stdlib.h>
extern long chronos_run_vm(const unsigned char*, const unsigned char*, const unsigned char*, unsigned long, unsigned char*, unsigned long);
static unsigned char* rd(const char*p, long*n){ FILE*f=fopen(p,"rb"); if(!f){perror(p);exit(1);} fseek(f,0,SEEK_END); *n=ftell(f); fseek(f,0,SEEK_SET); unsigned char*b=malloc(*n+16); memset(b,0,*n+16); fread(b,1,*n,f); fclose(f); return b; }
int main(int argc,char**argv){
  long pl, el; unsigned char*prog=rd(argv[1],&pl); unsigned char*ess=rd(argv[2],&el);
  unsigned char sd[4]={0xe2,0xd8,0x64,0xe7};
  unsigned char m[16]={0x89,0x01,0x52,0x10,0xf0,0x16,0xb8,0xc9,0x70,0x67,0xde,0xf1,0x8d,0x89,0xaf,0x3c};
  unsigned char out[512]; memset(out,0xAA,sizeof(out));
  memcpy(out, ess, el);
  long r=chronos_run_vm(sd,m,prog,pl,out,192);
  printf("ret=%ld\n", r);
  for(int i=0;i<192;i++){ printf("%02x",out[i]); if(i%32==31) printf("\n"); }
  return 0;
}

