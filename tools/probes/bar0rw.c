// BAR0 read/write helper (guest 0000:00:02.0). Maps the full 64MB resource.
// usage: bar0rw r <off>...   |   bar0rw w <off> <val> [<off> <val> ...]
#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "usage: %s r off... | w off val...\n", argv[0]); return 2; }
    int fd = open("/sys/bus/pci/devices/0000:00:02.0/resource0", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open resource0"); return 1; }
    volatile unsigned char *m = mmap(NULL, 0x4000000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m == MAP_FAILED) { perror("mmap"); return 1; }
    if (argv[1][0] == 'r') {
        for (int i = 2; i < argc; i++) {
            unsigned long off = strtoul(argv[i], NULL, 0);
            volatile uint32_t *p = (volatile uint32_t *)(m + off);
            printf("BAR0 %06lx = %08x\n", off, *p);
        }
    } else if (argv[1][0] == 'w') {
        for (int i = 2; i + 1 < argc; i += 2) {
            unsigned long off = strtoul(argv[i], NULL, 0);
            uint32_t val = (uint32_t)strtoul(argv[i + 1], NULL, 0);
            volatile uint32_t *p = (volatile uint32_t *)(m + off);
            uint32_t old = *p;
            *p = val;
            __sync_synchronize();
            printf("BAR0 %06lx: %08x -> %08x (rd %08x)\n", off, old, val, *p);
        }
    } else {
        fprintf(stderr, "bad mode\n");
        return 2;
    }
    return 0;
}
