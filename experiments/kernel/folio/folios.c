/* Count LRU folios by order from /proc/kpageflags (root). One line: "RES mode=folios folios=N pages=N oK=folios_of_order_K ..." */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
#define LRU 5
#define HEAD 15
#define TAIL 16
static uint64_t b[65536], n[20], cur_len, pages, folios;
static int cur_lru;
static void flush(void) {
    if (cur_lru && cur_len) { int o = 0; while ((1ull << o) < cur_len) o++; n[o < 20 ? o : 19]++; folios++; pages += cur_len; }
    cur_len = 0; cur_lru = 0;
}
int main(void) {
    int fd = open("/proc/kpageflags", O_RDONLY);
    ssize_t r;
    if (fd < 0) { perror("kpageflags"); return 1; }
    while ((r = read(fd, b, sizeof b)) > 0)
        for (ssize_t i = 0; i < r / 8; i++) {
            if (b[i] >> TAIL & 1) { cur_len++; continue; }
            flush();
            cur_len = 1; cur_lru = b[i] >> LRU & 1;
        }
    flush();
    printf("RES mode=folios folios=%lu pages=%lu", folios, pages);
    for (int o = 0; o < 20; o++) if (n[o]) printf(" o%d=%lu", o, n[o]);
    puts("");
    return 0;
}
