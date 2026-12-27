/* Simulovaná Vita ve složce na PC. ROOT/vs0, ROOT/ux0, ROOT/ur0. Běžící vshPatch napodobuje
 * tak, že čtení z vs0: dostane přednostně soubor z ux0:vshPatch. Zápis do vs0: je chyba testu. */
#include "../src/io.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#define mkdir(p, m) _mkdir(p)
#define rmdir _rmdir
#endif

const char *host_root;
int host_overlay;   /* 1 = plugin běží */
int host_fail_after = -1; /* po kolika zápisech začnou zápisy selhávat */
int host_die_after = -1;  /* po kolika zápisech „vypadne proud“ uprostřed zápisu */

static void map(const char *path, char *out, int reading) {
	const char *rest = strchr(path, ':') + 1;
	while (*rest == '/') rest++;
	if (!strncmp(path, "vs0:", 4)) {
		if (!reading) { fprintf(stderr, "ZÁPIS DO VS0: %s\n", path); exit(99); }
		if (host_overlay) {
			struct stat st;
			sprintf(out, "%s/ux0/vshPatch/%s", host_root, rest);
			if (!stat(out, &st)) return;
		}
	}
	sprintf(out, "%s/%.3s/%s", host_root, path, rest);
}
int io_exists(const char *path) { char p[1024]; struct stat st; map(path, p, 1); return !stat(p, &st); }
int io_read(const char *path, Buf *out) {
	char p[1024];
	map(path, p, 1);
	FILE *f = fopen(p, "rb");
	if (!f) return -1;
	fseek(f, 0, SEEK_END);
	out->n = ftell(f);
	rewind(f);
	out->p = malloc(out->n + 1);
	size_t got = fread(out->p, 1, out->n, f);
	fclose(f);
	return got == out->n ? 0 : -1;
}
int io_write(const char *path, const void *data, size_t n) {
	char p[1024];
	map(path, p, 0);
	for (char *s = p + strlen(host_root) + 5; (s = strchr(s, '/')); s++) { *s = 0; mkdir(p, 0777); *s = '/'; }
	if (host_fail_after == 0) n /= 2; else if (host_fail_after > 0) host_fail_after--;
	int die = host_die_after == 0;
	if (host_die_after > 0) host_die_after--;
	FILE *f = fopen(p, "wb");
	if (!f) return -1;
	fwrite(data, 1, die ? n / 2 : n, f);
	fclose(f);
	if (die) exit(42);
	return 0;
}
int io_remove(const char *path) { char p[1024]; map(path, p, 0); return remove(p); }
int io_rename(const char *a, const char *b) { char p[1024], q[1024]; map(a, p, 0); map(b, q, 0); return rename(p, q); }
int io_rmdir(const char *path) { char p[1024]; map(path, p, 0); return rmdir(p); }
