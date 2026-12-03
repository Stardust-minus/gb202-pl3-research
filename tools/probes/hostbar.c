// Host-side BAR0/PRAMIN probe + FLR residue reader.
// Run on the bench host after stopping qemu and unbinding vfio-pci from 0000:01:00.0.
// usage:
//   hostbar r <off>...        read BAR0 dwords
//   hostbar p <pa>...         PRAMIN read (pa>>16 -> 0x10FD40, data at BAR0 0x700000 + pa&0xffff)
//   hostbar flr <pa>...       read WPR2 regs, trigger FLR via sysfs, re-read regs + PRAMIN samples
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/mman.h>
#include <time.h>

#define DEV "/sys/bus/pci/devices/0000:01:00.0"

static volatile uint32_t *bar;
static volatile uint32_t *preg;
static volatile unsigned char *win;

static uint32_t rdbar(uint32_t off) { return bar[off / 4]; }
static void setpa(uint64_t pa)
{
    preg[0x350] = (uint32_t)(pa >> 16);
    __sync_synchronize();
}
static uint32_t rdpa32(uint64_t pa)
{
    setpa(pa & ~0xfffULL);
    volatile uint32_t *p = (volatile uint32_t *)(win + (uint32_t)(pa & 0xffff));
    return *p;
}
static void show_pa(uint64_t pa)
{
    setpa(pa & ~0xfffULL);
    volatile unsigned char *p = win + (uint32_t)(pa & 0xffff);
    unsigned nz = 0;
    for (int i = 0; i < 256; i++) if (p[i]) nz++;
    printf("PA %010llx nz256=%u :", (unsigned long long)pa, nz);
    for (int i = 0; i < 32; i++) printf(" %02x", p[i]);
    printf("\n");
}
static void regs(const char *tag)
{
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    printf("[%ld.%06ld] %s WPR2 lo=%08x hi=%08x sz=%08x plm=%08x\n",
           ts.tv_sec, ts.tv_nsec / 1000, tag,
           rdbar(0x1FA824), rdbar(0x1FA828), rdbar(0x1FA82C), rdbar(0x1FA7CC));
}

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "usage: hostbar r|p|flr args...\n"); return 2; }
    int fd = open(DEV "/resource0", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open resource0"); return 1; }
    bar = mmap(NULL, 0x4000000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (bar == MAP_FAILED) { perror("mmap bar"); return 1; }
    preg = mmap(NULL, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0x10f000);
    if (preg == MAP_FAILED) { perror("mmap preg"); return 1; }
    win = mmap(NULL, 0x100000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0x700000);
    if (win == MAP_FAILED) { perror("mmap win"); return 1; }

    if (!strcmp(argv[1], "r")) {
        for (int i = 2; i < argc; i++)
            printf("BAR0 %06x = %08x\n", (unsigned)strtoul(argv[i], NULL, 0), rdbar((uint32_t)strtoul(argv[i], NULL, 0)));
        return 0;
    }
    if (!strcmp(argv[1], "p")) {
        for (int i = 2; i < argc; i++) show_pa(strtoull(argv[i], NULL, 0));
        return 0;
    }
    if (!strcmp(argv[1], "flr")) {
        regs("pre");
        for (int i = 2; i < argc; i++) show_pa(strtoull(argv[i], NULL, 0));
        int rf = open(DEV "/reset", O_WRONLY);
        if (rf < 0) { perror("open reset"); return 1; }
        if (write(rf, "1", 1) != 1) { perror("write reset"); return 1; }
        close(rf);
        regs("post-reset");
        for (int i = 2; i < argc; i++) show_pa(strtoull(argv[i], NULL, 0));
        for (int t = 0; t < 5; t++) {
            usleep(20000);
            regs("+20ms");
            for (int i = 2; i < argc; i++) show_pa(strtoull(argv[i], NULL, 0));
        }
        return 0;
    }
    fprintf(stderr, "bad mode\n");
    return 2;
}
