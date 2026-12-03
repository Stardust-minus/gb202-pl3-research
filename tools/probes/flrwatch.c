// Guest-side FLR residue watcher for GB202.
// Maps BAR0, records WPR2_ADDR_LO/HI/PLM and PRAMIN samples at the pre-FLR WPR2 range,
// forks a poller, triggers an FLR via the PCIe Device Control FLR bit, and logs changes.
// Build: gcc -O2 -o /root/flrwatch /root/flrwatch.c
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>

#define CFG "/sys/bus/pci/devices/0000:00:02.0/config"

static volatile uint32_t *bar, *preg;
static volatile unsigned char *win;
static uint64_t g_base, g_end;

static uint32_t rdbar(uint32_t off) { return bar[off / 4]; }
static void setpa(uint64_t pa) { preg[0x350] = (uint32_t)(pa >> 16); __sync_synchronize(); }
static uint32_t rdpa32(uint64_t pa) { setpa(pa & ~0xfffULL); return *(volatile uint32_t *)(win + (uint32_t)(pa & 0xffff)); }
static void dump_pa(const char *tag, uint64_t pa)
{
    setpa(pa & ~0xfffULL);
    volatile unsigned char *p = win + (uint32_t)(pa & 0xffff);
    unsigned nz = 0;
    for (int i = 0; i < 256; i++) if (p[i]) nz++;
    printf("%s PA %010llx nz256=%u :", tag, (unsigned long long)pa, nz);
    for (int i = 0; i < 32; i++) printf(" %02x", p[i]);
    printf("\n");
    fflush(stdout);
}
static double now_s(void)
{
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}
static void sample(const char *tag)
{
    uint32_t lo = rdbar(0x1FA824), hi = rdbar(0x1FA828), sz = rdbar(0x1FA82C), plm = rdbar(0x1FA7CC);
    printf("[%8.6f] %s lo=%08x hi=%08x sz=%08x plm=%08x\n", now_s(), tag, lo, hi, sz, plm);
    fflush(stdout);
    if (g_base) {
        dump_pa(" base", g_base);
        dump_pa(" +0x1000", g_base + 0x1000);
        dump_pa(" +0x100000", g_base + 0x100000);
        dump_pa(" mid", (g_base + g_end) / 2);
        if (g_end > 0x1000) dump_pa(" end-0x1000", g_end - 0x1000);
    }
}
static int trigger_flr(void)
{
    int fd = open(CFG, O_RDWR);
    if (fd < 0) { perror("open config"); return -1; }
    uint8_t hdr[64];
    if (pread(fd, hdr, 64, 0) != 64) { perror("pread hdr"); close(fd); return -1; }
    int cap = hdr[0x34] & 0xfc, guard = 0, pcie = -1;
    while (cap && guard++ < 48) {
        uint8_t c[4];
        if (pread(fd, c, 4, cap) != 4) break;
        if (c[0] == 0x10) { pcie = cap; break; }
        cap = c[1] & 0xfc;
    }
    if (pcie < 0) {
        for (int off = 0x40; off <= 0xfc; off += 4) {
            uint8_t c[4];
            if (pread(fd, c, 4, off) != 4) continue;
            uint16_t capreg = c[2] | (c[3] << 8);
            if (c[0] == 0x10 && (capreg & 0xf) == 2) { pcie = off; printf("fallback PCIe cap at %02x\n", off); break; }
        }
    }
    if (pcie < 0) { printf("no PCIe cap\n"); close(fd); return -1; }
    uint16_t dc = 0;
    if (pread(fd, &dc, 2, pcie + 8) != 2) { perror("pread dc"); close(fd); return -1; }
    printf("PCIe cap=%02x devctl=%04x -> FLR\n", pcie, dc);
    fflush(stdout);
    dc |= 0x8000;
    if (pwrite(fd, &dc, 2, pcie + 8) != 2) { perror("pwrite dc"); close(fd); return -1; }
    close(fd);
    return 0;
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    int fd = open("/sys/bus/pci/devices/0000:00:02.0/resource0", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open resource0"); return 1; }
    bar = mmap(NULL, 0x4000000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (bar == MAP_FAILED) { perror("mmap bar"); return 1; }
    preg = mmap(NULL, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0x10f000);
    if (preg == MAP_FAILED) { perror("mmap preg"); return 1; }
    win = mmap(NULL, 0x100000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0x700000);
    if (win == MAP_FAILED) { perror("mmap win"); return 1; }

    uint32_t lo = rdbar(0x1FA824), hi = rdbar(0x1FA828);
    g_base = ((uint64_t)(lo >> 4)) << 12;
    g_end = ((uint64_t)(hi >> 4)) << 12;
    printf("WPR2 base=%010llx end=%010llx size=%llx\n",
           (unsigned long long)g_base, (unsigned long long)g_end,
           (unsigned long long)(g_end - g_base));
    sample("pre");

    pid_t pid = fork();
    if (pid == 0) {
        uint32_t plo = lo, phi = hi, psz = rdbar(0x1FA82C), pplm = rdbar(0x1FA7CC);
        for (;;) {
            uint32_t l = rdbar(0x1FA824), h = rdbar(0x1FA828), s = rdbar(0x1FA82C), p = rdbar(0x1FA7CC);
            if (l != plo || h != phi || s != psz || p != pplm) {
                printf("[%8.6f] CHANGE lo=%08x hi=%08x sz=%08x plm=%08x\n", now_s(), l, h, s, p);
                fflush(stdout);
                sample("post");
                plo = l; phi = h; psz = s; pplm = p;
            }
        }
        _exit(0);
    }
    usleep(200000);
    printf("[%8.6f] trigger\n", now_s());
    if (trigger_flr() != 0) { kill(pid, SIGKILL); return 1; }
    printf("[%8.6f] FLR write returned\n", now_s());
    sleep(4);
    kill(pid, SIGKILL);
    waitpid(pid, NULL, 0);
    sample("final");
    return 0;
}
