/* Souborová vrstva. Na Vitě io_vita.c, v testech test/io_host.c. Cesty jsou vždy ve tvaru Vity. */
#ifndef IO_H
#define IO_H
#include "core.h"
int io_exists(const char *path);
int io_read(const char *path, Buf *out);                   /* 0 = OK */
int io_write(const char *path, const void *data, size_t n); /* založí i složky, 0 = OK */
int io_remove(const char *path);
int io_rename(const char *from, const char *to);
int io_rmdir(const char *path);                            /* jen prázdná složka */
#endif
