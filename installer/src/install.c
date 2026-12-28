#include "install.h"
#include "io.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

#define MARKER DATA_DIR "plugin-pridan"
#define PATH_MAX_ 384

static int fail(Result *r, const char *fmt, ...) {
	va_list ap;
	va_start(ap, fmt);
	vsnprintf(r->error, sizeof(r->error), fmt, ap);
	va_end(ap);
	return -1;
}

static int same_file(const char *path, const Buf *want) {
	Buf got = { 0 };
	int ok = !io_read(path, &got) && got.n == want->n && !memcmp(got.p, want->p, want->n);
	buf_free(&got);
	return ok;
}

static int write_checked(const char *path, const Buf *data) {
	return io_write(path, data->p, data->n) || !same_file(path, data) ? -1 : 0;
}

static void paths(const PackFile *f, char *live, char *tmp, char *backup) {
	snprintf(live, PATH_MAX_, OVERLAY "%s", f->path);
	snprintf(tmp, PATH_MAX_, OVERLAY "%s.cztmp", f->path);
	snprintf(backup, PATH_MAX_, DATA_DIR "zaloha/%s", f->path);
}

/* Po přerušené instalaci leží původní soubor vedle s příponou .cztmp a ten hlavní může být neúplný. */
static int recover(const char *live, const char *tmp) {
	if (!io_exists(tmp)) return 0;
	if (io_exists(live) && io_remove(live)) return -1;
	return io_rename(tmp, live);
}

int real_version(char *out, size_t max) {
	Buf b = { 0 };
	uint64_t info = 0, version = 0;
	int ret = -1;
	if (io_read("vs0:sys/external/libpgf.suprx", &b)) return -1;
	/* hlavička SELF: na 0x38 je offset informací o aplikaci, v nich na 0x10 verze, třeba 0x0000036500000000 */
	if (b.n >= 0x40 && !memcmp(b.p, "SCE", 4)) memcpy(&info, b.p + 0x38, 8);
	if (info && info <= b.n && b.n - info >= 0x18) memcpy(&version, b.p + info + 0x10, 8);
	unsigned v = version >> 32;
	if (v >= 0x100 && v <= 0x999 && (v >> 4 & 15) < 10 && (v & 15) < 10) {
		snprintf(out, max, "%x.%02x", v >> 8, v & 0xFF);
		ret = 0;
	}
	buf_free(&b);
	return ret;
}

int installed_count(const Pack *pack) {
	char live[PATH_MAX_], tmp[PATH_MAX_], backup[PATH_MAX_];
	int n = 0;
	for (uint32_t i = 0; i < pack->nfiles; i++) {
		paths(&pack->files[i], live, tmp, backup);
		n += io_exists(live);
	}
	return n;
}

static int install_file(const Pack *pack, const PackFile *f, Result *r) {
	char live[PATH_MAX_], tmp[PATH_MAX_], backup[PATH_MAX_], source[PATH_MAX_];
	Buf orig = { 0 }, out = { 0 }, old = { 0 };
	Stats st;
	int ret = 0, had;
	paths(f, live, tmp, backup);
	snprintf(source, sizeof(source), "vs0:%s", f->path);
	if (recover(live, tmp)) return fail(r, "Nejde obnovit soubor po přerušené instalaci: %s", f->path);

	/* Běžící vshPatch by místo originálu vrátil soubor z ux0:vshPatch, proto ho na chvíli odsuneme. */
	had = io_exists(live);
	if (had && io_rename(live, tmp)) return fail(r, "Nejde přejmenovat %s", live);

	if (io_read(source, &orig)) { r->missing++; goto restore; }
	if (patch_file(pack, f, &orig, &out, &st) || (!st.applied && st.other)) { r->failed++; goto restore; }
	if (!st.applied) { ret = fail(r, "Systém už česky je, nebo jde číst jen upravený soubor: %s", f->path); goto restore; }

	if (had) {
		if (io_read(tmp, &old)) { ret = fail(r, "Nejde přečíst %s", tmp); goto restore; }
		int original = old.n == orig.n && !memcmp(old.p, orig.p, old.n);
		if (!original && !is_ours(pack, f, &old)) {
			if (!io_exists(backup) && write_checked(backup, &old)) {
				io_remove(backup);
				ret = fail(r, "Nejde zazálohovat cizí úpravu %s", f->path);
				goto restore;
			}
			r->foreign++;
		}
	}
	if (write_checked(live, &out)) {
		io_remove(live);
		ret = fail(r, "Zápis se nepovedl: %s", live);
		goto restore;
	}
	if (had) io_remove(tmp);
	r->files++;
	r->strings += st.applied;
	r->untranslated += st.other;
	r->known += crc32(0, orig.p, orig.n) == f->crc;
	goto end;
restore:
	if (had && io_rename(tmp, live) && !ret) ret = fail(r, "Nejde vrátit původní %s", live);
end:
	buf_free(&orig);
	buf_free(&out);
	buf_free(&old);
	return ret;
}

/* taiHEN čte ux0:tai/config.txt a jen když není, tak ur0:tai/config.txt */
static const char *config_path(void) {
	return io_exists("ux0:tai/config.txt") ? "ux0:tai/config.txt" : "ur0:tai/config.txt";
}

/* Výměna přes druhý soubor: i když vypadne proud, zůstane celý starý nebo celý nový config. */
static int replace_config(const char *path, const Buf *old, const Buf *fresh, Result *r) {
	char bak[PATH_MAX_], next[PATH_MAX_];
	snprintf(bak, sizeof(bak), "%s.cestina.bak", path);
	snprintf(next, sizeof(next), "%s.cestina.new", path);
	if (write_checked(bak, old)) return fail(r, "Nejde zazálohovat %s", path);
	if (write_checked(next, fresh)) { io_remove(next); return fail(r, "Nejde zapsat %s", next); }
	if (io_remove(path)) { io_remove(next); return fail(r, "Nejde upravit %s, zůstal původní", path); }
	if (!io_rename(next, path)) return 0;
	if (write_checked(path, old)) return fail(r, "POZOR: vrať ručně %s ze zálohy %s", path, bak);
	return fail(r, "Nejde upravit %s, původní obsah zůstal", path);
}

/* Dokončí výměnu configu přerušenou mezi smazáním a přejmenováním. */
static void recover_config(void) {
	const char *all[2] = { "ux0:tai/config.txt", "ur0:tai/config.txt" };
	char next[PATH_MAX_];
	for (int i = 0; i < 2; i++) {
		snprintf(next, sizeof(next), "%s.cestina.new", all[i]);
		if (!io_exists(next)) continue;
		if (io_exists(all[i])) io_remove(next); else io_rename(next, all[i]);
	}
}

static int enable_plugin(const Buf *plugin, Result *r) {
	recover_config();
	const char *path = config_path();
	Buf in = { 0 }, out = { 0 };
	int ret = 0;
	if (io_read(path, &in)) return fail(r, "Nejde přečíst %s. Je na konzoli HENkaku?", path);
	int change = config_add(&in, PLUGIN, "vshPatch.skprx", &out);
	if (change < 0) ret = fail(r, "Málo paměti");
	if (change > 0) {
		if (!same_file(PLUGIN, plugin) && write_checked(PLUGIN, plugin)) ret = fail(r, "Nejde zapsat " PLUGIN);
		else if (io_write(MARKER, path, strlen(path))) ret = fail(r, "Nejde zapsat " MARKER);
		else if (!(ret = replace_config(path, &in, &out, r))) r->plugin_added = 1;
	}
	buf_free(&in);
	buf_free(&out);
	return ret;
}

/* Náhrady textů v bublinách. Při odebrání se původní texty čtou z vs0 do keep, ten uvolní volající. */
static int livearea_texts(const Pack *pack, const PackFile *f, int czech, AppText *out, Buf *keep) {
	PackString found[32];
	const PackString *from = pack->texts;
	char source[PATH_MAX_];
	int n = 0, count = pack->ntexts;
	if (!czech) {
		snprintf(source, sizeof(source), "vs0:%s", f->path);
		if (io_read(source, keep)) return 0;
		count = template_texts(keep, found, 32);
		from = found;
	}
	for (int i = 0; i < count; i++) {
		for (uint32_t k = 0; k < pack->ntexts; k++) {
			const PackString *t = &pack->texts[k];
			if (t->orig != from[i].orig) continue;
			memcpy(out[n].id, f->path + 4, 9);
			out[n].from = czech ? t->orig : fnv1a(t->data, t->len);
			out[n].to = from[i].data;
			out[n++].len = from[i].len;
			break;
		}
	}
	return n;
}

/* Názvy pod ikonami a texty v bublinách. Chyba tady nevadí překladu, jen zůstanou původní názvy. */
static int patch_titles(const Pack *pack, int czech) {
	AppTitle *t = calloc(pack->nfiles + 1, sizeof(AppTitle));
	AppText *texts = calloc(pack->nfiles * (size_t)(pack->ntexts > 32 ? pack->ntexts : 32) + 1, sizeof(AppText));
	Buf *keep = calloc(pack->nfiles + 1, sizeof(Buf));
	Buf in = { 0 }, out = { 0 };
	int n = 0, ntexts = 0, ret = -1;
	if (!t || !texts || !keep) goto end;
	for (uint32_t i = 0; i < pack->nfiles; i++) {
		const PackFile *f = &pack->files[i];
		if (strncmp(f->path, "app/", 4) || strlen(f->path) < 14) continue;
		if (f->kind == KIND_TEMPLATE) ntexts += livearea_texts(pack, f, czech, texts + ntexts, &keep[i]);
		if (f->kind != KIND_SFO) continue;
		memcpy(t[n].id, f->path + 4, 9);
		if (czech) {
			strcpy(t[n].title, f->title);
			strcpy(t[n].stitle, f->stitle);
		} else {
			char source[PATH_MAX_];
			Buf sfo = { 0 };
			snprintf(source, sizeof(source), "vs0:%s", f->path);
			int bad = io_read(source, &sfo) || sfo_get(&sfo, "TITLE_18", t[n].title, sizeof(t[n].title))
				|| sfo_get(&sfo, "STITLE_18", t[n].stitle, sizeof(t[n].stitle));
			buf_free(&sfo);
			if (bad) continue;
		}
		n++;
	}
	/* žurnál znamená rozdělaný zápis systému, do toho nesaháme */
	if (io_exists(APPDB "-journal") || io_exists(APPDB "-wal") || io_read(APPDB, &in)) goto end;
	int change = appdb_patch(&in, t, n, texts, ntexts, &out);
	if (change <= 0) { ret = change; goto end; }
	if (!io_exists(DATA_DIR "app.db.bak") && write_checked(DATA_DIR "app.db.bak", &in)) {
		io_remove(DATA_DIR "app.db.bak");
		goto end;
	}
	if (!same_file(APPDB, &in)) goto end; /* systém ji mezitím změnil */
	if (write_checked(APPDB, &out)) { write_checked(APPDB, &in); goto end; }
	ret = 1;
end:
	for (uint32_t i = 0; keep && i < pack->nfiles; i++) buf_free(&keep[i]);
	free(keep);
	free(texts);
	free(t);
	buf_free(&in);
	buf_free(&out);
	return ret;
}

int do_install(const Pack *pack, const Buf *plugin, Progress progress, Result *r) {
	memset(r, 0, sizeof(*r));
	for (uint32_t i = 0; i < pack->nfiles; i++) {
		progress(pack->files[i].path, i, pack->nfiles);
		if (install_file(pack, &pack->files[i], r)) return -1;
	}
	/* Plugin zapínáme, jen když se překlad opravdu povedl. */
	if (r->files < (int)pack->nfiles / 2) return fail(r, "Většinu souborů nešlo přeložit (hotovo %d z %d). Tuhle verzi systému instalátor nezná.", r->files, (int)pack->nfiles);
	progress("plugin vshPatch", pack->nfiles, pack->nfiles);
	if (enable_plugin(plugin, r)) return -1;
	progress("názvy aplikací", pack->nfiles, pack->nfiles);
	r->titles = patch_titles(pack, 1);
	return 0;
}

/* Smaže prázdné složky od souboru nahoru až po ux0:vshPatch. */
static void prune(const char *path) {
	char dir[PATH_MAX_];
	char *slash;
	snprintf(dir, sizeof(dir), "%s", path);
	while ((slash = strrchr(dir, '/'))) {
		*slash = 0;
		if (io_rmdir(dir)) return;
	}
}

static int disable_plugin(Result *r) {
	Buf marker = { 0 }, in = { 0 }, out = { 0 };
	char path[PATH_MAX_];
	int ret = 0;
	recover_config();
	/* Plugin odebereme, jen když jsme ho přidali my a ve vshPatch nezůstaly jiné úpravy. */
	if (io_exists("ux0:vshPatch") || io_read(MARKER, &marker)) return 0;
	snprintf(path, sizeof(path), "%.*s", (int)marker.n, (const char *)marker.p);
	if (!io_read(path, &in) && config_remove(&in, PLUGIN, &out) > 0) ret = replace_config(path, &in, &out, r);
	if (!ret) { io_remove(PLUGIN); io_remove(MARKER); }
	buf_free(&marker);
	buf_free(&in);
	buf_free(&out);
	return ret;
}

int do_uninstall(const Pack *pack, Progress progress, Result *r) {
	char live[PATH_MAX_], tmp[PATH_MAX_], backup[PATH_MAX_];
	memset(r, 0, sizeof(*r));
	for (uint32_t i = 0; i < pack->nfiles; i++) {
		const PackFile *f = &pack->files[i];
		Buf b = { 0 };
		progress(f->path, i, pack->nfiles);
		paths(f, live, tmp, backup);
		if (recover(live, tmp)) return fail(r, "Nejde obnovit %s", live);
		if (io_exists(live)) {
			if (io_read(live, &b)) return fail(r, "Nejde přečíst %s", live);
			int ours = is_ours(pack, f, &b);
			buf_free(&b);
			if (!ours) continue;
			if (io_remove(live)) return fail(r, "Nejde smazat %s", live);
			r->files++;
		}
		if (io_exists(backup)) {
			if (io_read(backup, &b) || write_checked(live, &b)) {
				buf_free(&b);
				return fail(r, "Nejde vrátit cizí úpravu %s, záloha zůstala v %s", f->path, backup);
			}
			buf_free(&b);
			io_remove(backup);
			prune(backup);
			r->foreign++;
		} else prune(live);
	}
	progress("názvy aplikací", pack->nfiles, pack->nfiles);
	r->titles = patch_titles(pack, 0);
	return disable_plugin(r);
}
