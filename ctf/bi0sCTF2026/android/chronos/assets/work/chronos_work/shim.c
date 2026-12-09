#include <stddef.h>
#include <stdarg.h>
void *memcpy(void *d, const void *s, size_t n){ unsigned char*a=(unsigned char*)d; const unsigned char*b=(const unsigned char*)s; while(n--)*a++=*b++; return d; }
void *__memcpy_chk(void *d,const void *s,size_t n,size_t dl){ return memcpy(d,s,n); }
void __stack_chk_fail(void){ __builtin_trap(); }
void _exit(int c){ __builtin_trap(); }
int __cxa_atexit(void(*f)(void*),void*a,void*d){return 0;}
void __cxa_finalize(void*d){}
int __register_atfork(void*a,void*b,void*c,void*d){return 0;}
void *opendir(const char*p){return 0;}
void *readdir(void*d){return 0;}
int closedir(void*d){return 0;}
void *fopen(const char*p,const char*m){return 0;}
int fclose(void*f){return 0;}
char *fgets(char*s,int n,void*f){return 0;}
int getpid(void){return 1;}
int kill(int p,int s){return 0;}
int pthread_create(unsigned long*t,const void*a,void*(*f)(void*),void*x){return -1;}
int pthread_detach(unsigned long t){return 0;}
unsigned int sleep(unsigned int s){return 0;}
char *strstr(const char*h,const char*n){return 0;}
int vsnprintf(char*s,size_t n,const char*f,va_list a){return 0;}
