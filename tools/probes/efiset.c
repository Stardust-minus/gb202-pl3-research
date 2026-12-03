#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
typedef uint16_t char16_t2;
typedef struct { uint32_t a; uint16_t b, c; uint8_t d[8]; } __attribute__((packed)) guid_t;
struct setvar { char16_t2 *name; guid_t *guid; uint32_t attrs; unsigned long size; void *data; uint64_t *status; } __attribute__((packed));
struct qvi { uint32_t attrs; uint64_t *storage, *remaining, *maxsize; uint64_t *status; } __attribute__((packed));
#define ESET _IOW('p', 0x02, struct setvar)
#define EQVI _IOR('p', 0x08, struct qvi)
int main(int argc, char **argv) {
    int attrs = argc > 1 ? strtol(argv[1], 0, 0) : 3;
    int val = argc > 2 ? strtol(argv[2], 0, 0) : 1;
    int fd = open("/dev/efi_test", O_RDWR);
    if (fd < 0) { perror("open"); return 1; }
    char16_t2 name[] = { 'M','o','k','S','B','S','t','a','t','e', 0 };
    guid_t g = { 0x605dab50, 0xe046, 0x4300, {0xab,0xb6,0x3d,0xd8,0x10,0xdd,0x8b,0x23} };
    uint64_t st = 0, a = 0, b = 0, c = 0;
    struct qvi q = { attrs, &a, &b, &c, &st };
    int r = ioctl(fd, EQVI, &q);
    printf("QVI attrs=%#x ioctl=%d status=%#llx\n", attrs, r, (unsigned long long)st);
    uint8_t data = val;
    st = 0;
    struct setvar s = { name, &g, attrs, 1, &data, &st };
    r = ioctl(fd, ESET, &s);
    printf("SET attrs=%#x val=%d ioctl=%d status=%#llx\n", attrs, val, r, (unsigned long long)st);
    close(fd);
    return 0;
}
