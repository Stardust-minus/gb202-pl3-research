#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <sys/mman.h>
int main(void){
    int fd=open("/sys/bus/pci/devices/0000:00:02.0/resource0",O_RDWR|O_SYNC);
    if(fd<0){perror("open");return 1;}
    volatile uint32_t *r=mmap(NULL,0x1000000,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(r==MAP_FAILED){perror("mmap");return 1;}
    unsigned o[]={0x110040,0x110100,0x110110,0x110114,0x110118,0x11011c,0x110128,0x110600};
    for(unsigned i=0;i<8;i++) printf("%06x = %08x\n",o[i],r[o[i]>>2]);
    uint32_t o0=r[0x110110>>2];
    r[0x110110>>2]=0xdead0001; __sync_synchronize();
    printf("base w -> %08x (orig %08x)\n",r[0x110110>>2],o0);
    r[0x110110>>2]=o0;
    uint32_t t0=r[0x110600>>2];
    r[0x110600>>2]=t0|0x5; __sync_synchronize();
    printf("transcfg %08x -> %08x\n",t0,r[0x110600>>2]);
    r[0x110600>>2]=t0;
    return 0;
}
