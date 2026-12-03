// FSP EMEM queue driver for GB202 (guest userspace, resource0 mmap).
// Replicates the protocol recovered in fsp-rpc-notes.md:
//   EMEMC 0x8F2AC0, EMEMD 0x8F2AC4, CMDQ HEAD/TAIL 0x8F2C00/04,
//   MSGQ HEAD/TAIL 0x8F2C80/84.
// Write dword i: EMEMC = ((i+1)<<2)|AINCW; write EMEMD (write lands at i).
// Read  dword i: EMEMC = (i<<2)|AINCR; read EMEMD.
// Send: fill, HEAD=4, TAIL=n*4-4, HEAD=0.
// Recv: MSGQ tail != head -> read dwords 0..tail/4, ack HEAD=tail.
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#include <time.h>

#define EMEMC 0x8F2AC0u
#define EMEMD 0x8F2AC4u
#define CMD_HEAD 0x8F2C00u
#define CMD_TAIL 0x8F2C04u
#define MSG_HEAD 0x8F2C80u
#define MSG_TAIL 0x8F2C84u

static volatile uint32_t *m;

static uint32_t rd(uint32_t off) { return m[off / 4]; }
static void wr(uint32_t off, uint32_t v) { m[off / 4] = v; __sync_synchronize(); }

static void emem_wr(int i, uint32_t v)
{
    wr(EMEMC, ((uint32_t)(i + 1) << 2) | (1u << 24));
    wr(EMEMD, v);
}
static uint32_t emem_rd(int i)
{
    wr(EMEMC, ((uint32_t)i << 2) | (1u << 25));
    return rd(EMEMD);
}

static void regs(void)
{
    printf("FSP scratch AD00BC=%08x  PLM 8F0A90=%08x\n", rd(0xAD00BCu), rd(0x8F0A90u));
    printf("EMEMC=%08x  CMDQ h=%08x t=%08x  MSGQ h=%08x t=%08x\n",
           rd(EMEMC), rd(CMD_HEAD), rd(CMD_TAIL), rd(MSG_HEAD), rd(MSG_TAIL));
}

static void ack_msgs(void)
{
    uint32_t h = rd(MSG_HEAD), t = rd(MSG_TAIL);
    if (t != h && t != 0) {
        printf("ACK stale MSGQ h=%x t=%x\n", h, t);
        wr(MSG_HEAD, t);
    }
}

static int show_resp(void)
{
    uint32_t h = rd(MSG_HEAD), t = rd(MSG_TAIL);
    if (h == t || t == 0) return 0;
    int n = (int)(t / 4) + 1;
    if (n > 256) n = 256;
    printf("RESP(%d dwords):", n);
    for (int i = 0; i < n; i++) printf(" %08x", emem_rd(i));
    printf("\n");
    wr(MSG_HEAD, t);
    return n;
}

static int wait_resp(int ms)
{
    for (int i = 0; i < ms; i++) {
        uint32_t h = rd(MSG_HEAD), t = rd(MSG_TAIL);
        if (t != h && t != 0) return 1;
        usleep(1000);
    }
    return 0;
}

static void send_pkt(const uint32_t *p, int n)
{
    printf("SEND(%d):", n);
    for (int i = 0; i < n; i++) printf(" %08x", p[i]);
    printf("\n");
    for (int i = 0; i < n; i++) emem_wr(i, p[i]);
    wr(CMD_HEAD, 4);
    wr(CMD_TAIL, (uint32_t)(n * 4 - 4));
    wr(CMD_HEAD, 0);
}

static uint32_t nvdm(uint32_t type)
{
    return (type << 24) | (0x10deu << 8) | 0x7eu;
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    int fd = open("/sys/bus/pci/devices/0000:00:02.0/resource0", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open resource0"); return 1; }
    m = mmap(NULL, 0x4000000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m == MAP_FAILED) { perror("mmap"); return 1; }

    if (argc < 2) {
        fprintf(stderr, "usage: %s caps|regs|drain|send <type> <dw...>|smb <variant> <cmd> [addr]\n", argv[0]);
        return 2;
    }
    ack_msgs();

    if (!strcmp(argv[1], "regs")) {
        regs();
        return 0;
    }
    if (!strcmp(argv[1], "drain")) {
        if (!wait_resp(50)) { printf("no resp\n"); return 0; }
        show_resp();
        return 0;
    }
    if (!strcmp(argv[1], "caps")) {
        uint32_t p[2] = { nvdm(0x16), 1 };
        send_pkt(p, 2);
        if (!wait_resp(2000)) { printf("NO RESPONSE\n"); regs(); return 3; }
        show_resp();
        return 0;
    }
    if (!strcmp(argv[1], "send")) {
        if (argc < 4) return 2;
        uint32_t p[64]; int n = 0;
        p[n++] = nvdm((uint32_t)strtoul(argv[2], NULL, 0));
        for (int i = 3; i < argc && n < 64; i++) p[n++] = (uint32_t)strtoul(argv[i], NULL, 0);
        send_pkt(p, n);
        if (!wait_resp(3000)) { printf("NO RESPONSE\n"); regs(); return 3; }
        show_resp();
        return 0;
    }
    if (!strcmp(argv[1], "smb")) {
        if (argc < 4) return 2;
        int variant = atoi(argv[2]);
        uint32_t cmd = (uint32_t)strtoul(argv[3], NULL, 0);
        uint32_t addr = (argc > 4) ? (uint32_t)strtoul(argv[4], NULL, 0) : 0;
        uint32_t p[64]; int n = 0;
        p[n++] = nvdm(0x18);
        if (variant == 0) { p[n++] = cmd; }
        else if (variant == 1) { p[n++] = 1; p[n++] = cmd; }
        else if (variant == 2) { p[n++] = 1; p[n++] = 0x18; p[n++] = cmd; }
        else if (variant == 3) { p[n++] = 1; p[n++] = 0x18; p[n++] = 0; p[n++] = cmd; }
        else if (variant == 4) { p[n++] = cmd; p[n++] = addr; }
        else if (variant == 5) { p[n++] = 1; p[n++] = 0x18; p[n++] = cmd; p[n++] = addr; }
        else if (variant == 6) { p[n++] = 0x18; p[n++] = cmd; p[n++] = addr; }
        send_pkt(p, n);
        if (!wait_resp(3000)) { printf("NO RESPONSE\n"); regs(); return 3; }
        show_resp();
        return 0;
    }
    fprintf(stderr, "bad mode\n");
    return 2;
}
