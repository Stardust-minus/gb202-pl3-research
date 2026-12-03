#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <sys/mman.h>
#include <unistd.h>
int main(void)
{
    static const uint64_t offs[] = {
        0x7dd580000ULL, 0x7a8e20000ULL, 0x7a9120000ULL, 0x7b5dab000ULL, 0x7b5e00000ULL
    };
    int fd = open("/sys/bus/pci/devices/0000:00:02.0/resource1", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open"); return 1; }
    for (unsigned i = 0; i < sizeof(offs)/sizeof(offs[0]); i++) {
        uint64_t pg = offs[i] & ~0xfffULL;
        void *m = mmap(NULL, 0x1000, PROT_READ, MAP_SHARED, fd, (off_t)pg);
        if (m == MAP_FAILED) { printf("%llx mmap failed\n", (unsigned long long)offs[i]); continue; }
        volatile uint32_t *p = (volatile uint32_t *)m;
        int nz = 0;
        for (int j = 0; j < 1024; j++) if (p[j]) nz++;
        printf("%llx nz=%d w0=%08x w1=%08x\n", (unsigned long long)offs[i], nz, p[0], p[1]);
        munmap(m, 0x1000);
    }
    return 0;
}
