#include <stdio.h>
#include <string.h>
#include <stdlib.h>
extern int chronos_derive_material(const unsigned char*, unsigned char*);
int main(int argc,char**argv){
  unsigned char st[4]; unsigned char out[64];
  for(int i=0;i<4;i++){ unsigned v; sscanf(argv[1]+2*i,"%2x",&v); st[i]=v; }
  memset(out,0,64);
  int r=chronos_derive_material(st,out);
  printf("ret=%d m=",r);
  for(int i=0;i<32;i++) printf("%02x",out[i]);
  printf("\n");
  return 0;
}
