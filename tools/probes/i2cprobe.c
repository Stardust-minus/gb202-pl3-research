// Minimal i2c-dev SMBus probe. Static build, run on the bench host.
// usage: i2cprobe <bus> rb <addr> | i2cprobe <bus> rbd <addr> <cmd> | i2cprobe <bus> rblk <addr> <cmd> | i2cprobe <bus> scan
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <linux/i2c.h>
#include <linux/i2c-dev.h>

static int xfer(int fd, char rw, uint8_t cmd, uint32_t size, union i2c_smbus_data *d)
{
    struct i2c_smbus_ioctl_data a = { .read_write = rw, .command = cmd, .size = size, .data = d };
    return ioctl(fd, I2C_SMBUS, &a);
}

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "usage: %s <bus> rb|rbd|rblk|scan ...\n", argv[0]); return 2; }
    char path[64];
    snprintf(path, sizeof path, "/dev/i2c-%s", argv[1]);
    int fd = open(path, O_RDWR);
    if (fd < 0) { perror(path); return 1; }
    union i2c_smbus_data d;

    if (!strcmp(argv[2], "scan")) {
        for (int a = 0x08; a <= 0x77; a++) {
            if (ioctl(fd, I2C_SLAVE, a) < 0) continue;
            memset(&d, 0, sizeof d);
            int r = xfer(fd, I2C_SMBUS_READ, 0, I2C_SMBUS_BYTE, &d);
            if (r >= 0) printf("ACK 0x%02x rb=0x%02x\n", a, d.byte);
            else printf("nak 0x%02x errno=%d(%s)\n", a, errno, strerror(errno));
        }
        return 0;
    }
    if (argc < 4) return 2;
    int addr = (int)strtol(argv[3], NULL, 0);
    if (ioctl(fd, I2C_SLAVE, addr) < 0) { perror("I2C_SLAVE"); return 1; }

    if (!strcmp(argv[2], "rb")) {
        memset(&d, 0, sizeof d);
        int r = xfer(fd, I2C_SMBUS_READ, 0, I2C_SMBUS_BYTE, &d);
        printf("rb addr=0x%02x r=%d data=0x%02x errno=%d(%s)\n", addr, r, d.byte, errno, strerror(errno));
    } else if (!strcmp(argv[2], "rbd") && argc > 4) {
        memset(&d, 0, sizeof d);
        int r = xfer(fd, I2C_SMBUS_READ, (uint8_t)strtol(argv[4], NULL, 0), I2C_SMBUS_BYTE_DATA, &d);
        printf("rbd addr=0x%02x cmd=0x%02x r=%d data=0x%02x errno=%d(%s)\n", addr, (uint8_t)strtol(argv[4], NULL, 0), r, d.byte, errno, strerror(errno));
    } else if (!strcmp(argv[2], "rblk") && argc > 4) {
        memset(&d, 0, sizeof d);
        int r = xfer(fd, I2C_SMBUS_READ, (uint8_t)strtol(argv[4], NULL, 0), I2C_SMBUS_BLOCK_DATA, &d);
        printf("rblk addr=0x%02x cmd=0x%02x r=%d len=%d errno=%d(%s) data:", addr, (uint8_t)strtol(argv[4], NULL, 0), r, d.block[0], errno, strerror(errno));
        for (int i = 1; i <= d.block[0] && i < 33; i++) printf(" %02x", d.block[i]);
        printf("\n");
    } else {
        fprintf(stderr, "bad mode\n"); return 2;
    }
    return 0;
}
