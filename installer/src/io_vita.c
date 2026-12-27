#include "io.h"
#include <psp2/io/dirent.h>
#include <psp2/io/fcntl.h>
#include <psp2/io/stat.h>
#include <stdlib.h>
#include <string.h>

int io_exists(const char *path) {
	SceIoStat st;
	return sceIoGetstat(path, &st) >= 0;
}

int io_read(const char *path, Buf *out) {
	out->p = NULL;
	out->n = 0;
	SceUID fd = sceIoOpen(path, SCE_O_RDONLY, 0);
	if (fd < 0) return -1;
	SceOff size = sceIoLseek(fd, 0, SCE_SEEK_END);
	sceIoLseek(fd, 0, SCE_SEEK_SET);
	int ok = size >= 0 && size < (64 << 20) && (out->p = malloc(size + 1));
	while (ok && out->n < (size_t)size) {
		int n = sceIoRead(fd, out->p + out->n, size - out->n);
		if (n <= 0) ok = 0; else out->n += n;
	}
	sceIoClose(fd);
	if (ok) return 0;
	buf_free(out);
	return -1;
}

static void make_dirs(const char *path) {
	char dir[384];
	if (strlen(path) >= sizeof(dir)) return;
	strcpy(dir, path);
	for (char *s = strchr(dir, ':') + 1; (s = strchr(s, '/')); s++) {
		*s = 0;
		if (s[-1] != ':') sceIoMkdir(dir, 0777);
		*s = '/';
	}
}

int io_write(const char *path, const void *data, size_t n) {
	SceUID fd = sceIoOpen(path, SCE_O_WRONLY | SCE_O_CREAT | SCE_O_TRUNC, 0777);
	if (fd < 0) {
		make_dirs(path);
		fd = sceIoOpen(path, SCE_O_WRONLY | SCE_O_CREAT | SCE_O_TRUNC, 0777);
	}
	if (fd < 0) return -1;
	const uint8_t *p = data;
	int ret = 0;
	while (n) {
		int w = sceIoWrite(fd, p, n);
		if (w <= 0) { ret = -1; break; }
		p += w;
		n -= w;
	}
	if (sceIoSyncByFd(fd, 0) < 0) ret = -1;
	if (sceIoClose(fd) < 0) ret = -1;
	return ret;
}

int io_remove(const char *path) { return sceIoRemove(path) < 0 ? -1 : 0; }
int io_rename(const char *from, const char *to) { return sceIoRename(from, to) < 0 ? -1 : 0; }
int io_rmdir(const char *path) { return sceIoRmdir(path) < 0 ? -1 : 0; }
