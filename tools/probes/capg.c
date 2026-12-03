// usage: capg out delay dur period nregs mode
// mode 0: SEC2 DMEM pair+scratch, 1: scratch only, 2: DMEM pair, 3: FSP ch0+scratch
#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
static const uint32_t tab[5][3] = {
    {0x8401c0, 0x8401c4, 0xad00bc},
    {0xad00bc, 0, 0},
    {0x8401c0, 0x8401c4, 0},
    {0x8f0ac0, 0x8f0ac4, 0xad00bc},
    {0x110ac0, 0x110ac4, 0xad00bc}
};
struct samp { uint64_t tsc; uint32_t v[3]; };
static double now_ms_(struct timespec *t0)
{
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return (t.tv_sec - t0->tv_sec) * 1000.0 + (t.tv_nsec - t0->tv_nsec) / 1e6;
}
int main(int argc, char **argv)
{
    if (argc < 7) return 2;
    long delay = atol(argv[2]), dur = atol(argv[3]);
    double period = atof(argv[4]);
    int nregs = atoi(argv[5]); if (nregs > 3) nregs = 3;
    int mode = atoi(argv[6]); if (mode < 0 || mode > 4) mode = 0;
    int fd = open("/sys/bus/pci/devices/0000:00:02.0/resource0", O_RDONLY | O_SYNC);
    if (fd < 0) { perror("open"); return 1; }
    volatile uint32_t *reg = mmap(NULL, 0x1000000, PROT_READ, MAP_SHARED, fd, 0);
    if (reg == MAP_FAILED) { perror("mmap"); return 1; }
    size_t max = (size_t)(dur * 1000.0 / period) + 64;
    struct samp *buf = malloc(max * sizeof(*buf));
    struct timespec t0; clock_gettime(CLOCK_MONOTONIC, &t0);
    size_t n = 0; double next = delay;
    while (now_ms_(&t0) < delay) { }
    while (now_ms_(&t0) < delay + dur) {
        struct samp *s = &buf[n]; int i; uint32_t lo, hi;
        __asm__ volatile("rdtscp" : "=a"(lo), "=d"(hi) :: "rcx");
        s->tsc = ((uint64_t)hi << 32) | lo;
        for (i = 0; i < nregs; i++) s->v[i] = reg[tab[mode][i] >> 2];
        n++; next += period / 1000.0;
        while (now_ms_(&t0) < next) { }
    }
    FILE *f = fopen(argv[1], "wb"); fwrite(&n, 8, 1, f); fwrite(buf, sizeof(*buf), n, f); fclose(f);
    fprintf(stderr, "CAPZ n=%zu\n", n); return 0;
}
