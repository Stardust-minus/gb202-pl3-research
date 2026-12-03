// fsplog.c - send the 615 FSP DMEM-log download command (MCTP IANA 0x06)
// directly over the FSP EMEM channel 0, and dump the response.
// Guest userspace, resource0 mmap. Pre-driver or post-driver (FSP must be up).
// Usage: fsplog [max_packets]
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>

#define EMEMC 0x8F2AC0u
#define EMEMD 0x8F2AC4u
#define CMD_HEAD 0x8F2C00u
#define CMD_TAIL 0x8F2C04u
#define MSG_HEAD 0x8F2C80u
#define MSG_TAIL 0x8F2C84u

static volatile uint32_t *m;
static uint32_t rd(uint32_t off){ return m[off>>2]; }
static void wr(uint32_t off,uint32_t v){ m[off>>2]=v; __sync_synchronize(); }

static void emem_wr(int i,uint32_t v){ wr(EMEMC,((uint32_t)(i+1)<<2)|(1u<<24)); wr(EMEMD,v); }
static uint32_t emem_rd(int i){ wr(EMEMC,((uint32_t)i<<2)|(1u<<25)); return rd(EMEMD); }

static void send_pkt(const uint32_t *p,int n){
    for(int i=0;i<n;i++) emem_wr(i,p[i]);
    wr(CMD_HEAD,4); wr(CMD_TAIL,(uint32_t)(n*4-4)); wr(CMD_HEAD,0);
}

static int wait_resp(int ms){
    for(int i=0;i<ms;i++){
        uint32_t h=rd(MSG_HEAD),t=rd(MSG_TAIL);
        if(t!=h && t!=0) return 1;
        usleep(1000);
    }
    return 0;
}

static int read_resp(uint32_t *buf,int max){
    uint32_t h=rd(MSG_HEAD),t=rd(MSG_TAIL);
    if(h==t||t==0) return 0;
    int n=(int)(t/4)+1;
    if(n>max) n=max;
    for(int i=0;i<n;i++) buf[i]=emem_rd(i);
    wr(MSG_HEAD,t);
    return n;
}

int main(int argc,char**argv){
    setvbuf(stdout,NULL,_IONBF,0);
    int maxpkt=(argc>1)?atoi(argv[1]):80;
    int fd=open("/sys/bus/pci/devices/0000:00:02.0/resource0",O_RDWR|O_SYNC);
    if(fd<0){perror("open resource0");return 1;}
    m=mmap(NULL,0x4000000,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(m==MAP_FAILED){perror("mmap");return 1;}
    close(fd);

    uint8_t sid=0xFF;
    unsigned total=0;
    uint8_t out[4096];
    for(int pkt=0;pkt<maxpkt;pkt++){
        uint32_t req[4];
        req[0]=0xC1000000u;              // SOM|EOM|TAG=1
        req[1]=0x0016477Fu;              // messageType=0x7f, IANA=0x1647
        req[2]=0x06018000u;              // rq=1, vendorMsgType=1, cmd=0x06
        req[3]=((uint32_t)sid<<8)|0x01u; // messageVersion=1 | sessionId
        printf("REQ sid=%02x:",sid);
        for(int i=0;i<4;i++) printf(" %08x",req[i]);
        printf("\n");
        send_pkt(req,4);
        if(!wait_resp(2000)){
            printf("NO RESPONSE at packet %d\n",pkt);
            printf("CMDQ h=%08x t=%08x MSGQ h=%08x t=%08x EMEMC=%08x\n",
                   rd(CMD_HEAD),rd(CMD_TAIL),rd(MSG_HEAD),rd(MSG_TAIL),rd(EMEMC));
            break;
        }
        uint32_t buf[512]; int n=read_resp(buf,512);
        uint8_t *b=(uint8_t*)buf;
        printf("RSP n=%d raw:",n);
        for(int i=0;i<n;i++) printf(" %08x",buf[i]);
        printf("\n");
        if(n<4){ printf("short response\n"); break; }
        uint8_t completion=b[13];
        uint8_t rsid=b[14], len=b[15];
        printf("completion=%02x sid=%02x len=%u\n",completion,rsid,len);
        if(len>52){ printf("len>52, stop\n"); break; }
        if(len==0){ printf("END\n"); break; }
        if(total+len>sizeof(out)) len=(uint8_t)(sizeof(out)-total);
        memcpy(out+total,b+16,len); total+=len;
        if(pkt==0) sid=rsid;
        if(rsid!=sid){ printf("session changed %02x->%02x\n",sid,rsid); sid=rsid; }
    }
    printf("TOTAL=%u bytes\n",total);
    for(unsigned i=0;i<total;i+=16){
        printf("%04x:",i);
        for(unsigned j=0;j<16 && i+j<total;j++) printf(" %02x",out[i+j]);
        printf("  |");
        for(unsigned j=0;j<16 && i+j<total;j++){ unsigned char c=out[i+j]; putchar(c>=32&&c<127?c:'.'); }
        printf("|\n");
    }
    return 0;
}
