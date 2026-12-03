// fspch.c - read-only probe of all eight PFSP EMEM channels and queues (GB202).
// Guest userspace, resource0 mmap. Writes only EMEMC read pointers (AINCR), then restores.
// Usage:
//   fspch scan              all channels: queue regs + EMEM window fingerprints
//   fspch dump <ch> <blk>   dump 256 dwords of a channel window from block <blk>
//   fspch q                queue regs only
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>

#define EMEMC(i)      (0x8F2AC0u + 8u*(i))
#define EMEMD(i)      (0x8F2AC4u + 8u*(i))
#define QUEUE_HEAD(i) (0x8F2C00u + 8u*(i))
#define QUEUE_TAIL(i) (0x8F2C04u + 8u*(i))
#define MSGQ_HEAD(i)  (0x8F2C80u + 8u*(i))
#define MSGQ_TAIL(i)  (0x8F2C84u + 8u*(i))

#define NCH 8
#define NDW 256              /* 1 KiB per channel */

static volatile uint32_t *m;

static uint32_t rd(uint32_t off) { return m[off >> 2]; }
static void wr(uint32_t off, uint32_t v) { m[off >> 2] = v; __sync_synchronize(); }

static uint32_t fnv1a(const uint32_t *p, int n)
{
    uint32_t h = 2166136261u;
    for (int i = 0; i < n; i++) {
        h ^= p[i] & 0xff; h *= 16777619u;
        h ^= (p[i] >> 8) & 0xff; h *= 16777619u;
        h ^= (p[i] >> 16) & 0xff; h *= 16777619u;
        h ^= (p[i] >> 24) & 0xff; h *= 16777619u;
    }
    return h;
}

// arm AINCR at block blk, dword off, then stream n dwords out of EMEMD.
static void stream_read(int ch, uint32_t blk, uint32_t off, uint32_t *buf, int n)
{
    wr(EMEMC(ch), (blk << 8) | ((off & 0x3f) << 2) | (1u << 25));
    for (int i = 0; i < n; i++)
        buf[i] = rd(EMEMD(ch));
}

static void window_report(int ch, uint32_t blk, const char *tag)
{
    uint32_t buf[NDW];
    stream_read(ch, blk, 0, buf, NDW);
    unsigned nz = 0;
    for (int i = 0; i < NDW; i++) if (buf[i]) nz++;
    printf("   %s blk=%u fnv=%08x nz=%u/%d first16:", tag, blk, fnv1a(buf, NDW), nz, NDW);
    for (int i = 0; i < 16; i++) printf(" %08x", buf[i]);
    printf("\n");
    if (nz) {
        unsigned shown = 0;
        printf("   %s nonzero:", tag);
        for (int i = 0; i < NDW && shown < 96; i++)
            if (buf[i]) { printf(" [%d]=%08x", i, buf[i]); shown++; }
        printf("\n");
    }
}

static void queues(void)
{
    for (int i = 0; i < NCH; i++) {
        printf("ch%d QH=%08x QT=%08x MH=%08x MT=%08x EMEMC=%08x EMEMD=%08x\n",
               i, rd(QUEUE_HEAD(i)), rd(QUEUE_TAIL(i)),
               rd(MSGQ_HEAD(i)), rd(MSGQ_TAIL(i)),
               rd(EMEMC(i)), rd(EMEMD(i)));
    }
    printf("scratch AD00BC=%08x  FSPcore PLM 8F0A90=%08x  PFALCON PLM 1FA7CC=%08x  WPR2 %08x/%08x\n",
           rd(0xAD00BCu), rd(0x8F0A90u), rd(0x1FA7CCu), rd(0x1FA824u), rd(0x1FA828u));
}

static void scan(void)
{
    uint32_t orig[NCH];
    queues();
    for (int i = 0; i < NCH; i++) orig[i] = rd(EMEMC(i));
    for (int i = 0; i < NCH; i++) {
        printf("== ch%d (orig EMEMC=%08x)\n", i, orig[i]);
        window_report(i, 0, "rel");
    }
    // Cross-check the documented PMU/SOE window: channel 4 at EMEM byte offset 4096
    // = block 16 of 256 B; also test channel 0 with that absolute block.
    printf("== absolute-offset cross-check (block 16 = byte 4096)\n");
    window_report(4, 16, "ch4-abs");
    window_report(0, 16, "ch0-abs");
    for (int i = 0; i < NCH; i++) wr(EMEMC(i), orig[i]);
    printf("restored EMEMC:");
    for (int i = 0; i < NCH; i++) printf(" %d=%08x", i, rd(EMEMC(i)));
    printf("\n");
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    int fd = open("/sys/bus/pci/devices/0000:00:02.0/resource0", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open resource0"); return 1; }
    m = mmap(NULL, 0x4000000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m == MAP_FAILED) { perror("mmap"); return 1; }
    close(fd);

    if (argc < 2) { fprintf(stderr, "usage: %s scan|q|dump <ch> <blk>\n", argv[0]); return 2; }
    if (!strcmp(argv[1], "q")) { queues(); return 0; }
    if (!strcmp(argv[1], "scan")) { scan(); return 0; }
    if (!strcmp(argv[1], "dump") && argc >= 4) {
        int ch = atoi(argv[2]); uint32_t blk = (uint32_t)strtoul(argv[3], NULL, 0);
        uint32_t buf[NDW];
        stream_read(ch, blk, 0, buf, NDW);
        for (int i = 0; i < NDW; i++) printf("%d %d %08x\n", ch, i, buf[i]);
        return 0;
    }
    fprintf(stderr, "bad mode\n");
    return 2;
}
