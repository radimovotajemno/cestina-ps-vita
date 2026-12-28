/* host <kořen> <preklad.bin> <vshPatch.skprx> install|uninstall|count|version [overlay] [fail=N] [die=N] */
#include "../src/install.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
extern const char *host_root;
extern int host_overlay, host_fail_after, host_die_after;

static Buf slurp(const char *path) {
	Buf b = { 0 };
	FILE *f = fopen(path, "rb");
	if (!f) { fprintf(stderr, "nejde otevřít %s\n", path); exit(2); }
	fseek(f, 0, SEEK_END); b.n = ftell(f); rewind(f);
	b.p = malloc(b.n + 1);
	if (fread(b.p, 1, b.n, f) != b.n) exit(2);
	fclose(f);
	return b;
}
static void progress(const char *what, int done, int total) { (void)what; (void)done; (void)total; }

int main(int argc, char **argv) {
	Pack pack;
	Result r;
	if (argc < 5) return 2;
	host_root = argv[1];
	Buf plugin = slurp(argv[3]);
	if (pack_load(&pack, slurp(argv[2]))) { puts("vadný balík"); return 3; }
	for (int i = 5; i < argc; i++) {
		if (!strcmp(argv[i], "overlay")) host_overlay = 1;
		sscanf(argv[i], "fail=%d", &host_fail_after);
		sscanf(argv[i], "die=%d", &host_die_after);
	}
	if (!strcmp(argv[4], "count")) { printf("%d\n", installed_count(&pack)); return 0; }
	if (!strcmp(argv[4], "version")) { char v[16] = "?"; real_version(v, sizeof(v)); puts(v); return 0; }
	int ret = !strcmp(argv[4], "install") ? do_install(&pack, &plugin, progress, &r) : do_uninstall(&pack, progress, &r);
	printf("{\"ret\":%d,\"files\":%d,\"known\":%d,\"missing\":%d,\"failed\":%d,\"foreign\":%d,\"strings\":%u,\"untranslated\":%u,"
		"\"plugin\":%d,\"titles\":%d,\"error\":\"%s\"}\n", ret, r.files, r.known, r.missing, r.failed, r.foreign, r.strings,
		r.untranslated, r.plugin_added, r.titles, r.error);
	pack_free(&pack);
	return ret ? 1 : 0;
}
