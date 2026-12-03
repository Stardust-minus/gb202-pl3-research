#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include <errno.h>

int main(void)
{
    int fd = open("/dev/nvidia0", O_RDWR);
    printf("OPEN fd=%d errno=%d\n", fd, errno);
    fflush(stdout);
    if (fd < 0)
        return 1;
    sleep(150);
    close(fd);
    return 0;
}
