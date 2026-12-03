#include <fcntl.h>
#include <unistd.h>
int main(){int f=open("/dev/nvidia0",O_RDWR); if(f<0) return 1; sleep(600); return 0;}
