#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc < 2) { fprintf(stderr, "usage: %s <bar0_off_hex>...\n", argv[0]); return 2; }
    int fd = open("/sys/bus/pci/devices/0000:00:02.0/resource0", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open resource0"); return 1; }
    volatile unsigned char *m = mmap(NULL, 0x200000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m == MAP_FAILED) { perror("mmap"); return 1; }
    for (int i = 1; i < argc; i++) {
        unsigned long off = strtoul(argv[i], NULL, 0);
        volatile uint32_t *p = (volatile uint32_t *)(m + off);
        printf("BAR0 %06lx = %08x\n", off, *p);
    }
    return 0;
}
