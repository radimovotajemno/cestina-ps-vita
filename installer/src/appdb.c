/* Názvy aplikací a texty v jejich bublinách v ur0:shell/db/app.db. Databáze se mění celá v paměti, takže SQLite
 * nepotřebuje souborový systém a vedle databáze nevzniká žurnál. */
#include "core.h"
#include <sqlite3.h>
#include <stdlib.h>
#include <string.h>

static int no_open(sqlite3_vfs *v, sqlite3_filename n, sqlite3_file *f, int fl, int *o) {
	(void)v; (void)n; (void)fl; (void)o; f->pMethods = NULL; return SQLITE_CANTOPEN;
}
static int no_delete(sqlite3_vfs *v, const char *n, int s) { (void)v; (void)n; (void)s; return SQLITE_IOERR; }
static int no_access(sqlite3_vfs *v, const char *n, int f, int *r) { (void)v; (void)n; (void)f; *r = 0; return SQLITE_OK; }
static int full_path(sqlite3_vfs *v, const char *n, int max, char *o) { (void)v; sqlite3_snprintf(max, o, "%s", n); return SQLITE_OK; }
static int no_random(sqlite3_vfs *v, int n, char *o) { (void)v; memset(o, 0x5A, n); return n; }
static int no_sleep(sqlite3_vfs *v, int us) { (void)v; return us; }
static int no_time(sqlite3_vfs *v, double *t) { (void)v; *t = 2460000.5; return SQLITE_OK; }
static int no_error(sqlite3_vfs *v, int n, char *o) { (void)v; (void)n; (void)o; return 0; }

int sqlite3_os_init(void) {
	static sqlite3_vfs vfs = { 1, sizeof(sqlite3_file), 512, NULL, "pamet", NULL, no_open, no_delete, no_access,
		full_path, NULL, NULL, NULL, NULL, no_random, no_sleep, no_time, no_error, NULL, NULL, NULL, NULL };
	return sqlite3_vfs_register(&vfs, 1);
}
int sqlite3_os_end(void) { return SQLITE_OK; }

static int run(sqlite3 *db, const char *sql, const char *val, const char *id, int64_t key, int *changes) {
	sqlite3_stmt *st;
	if (sqlite3_prepare_v2(db, sql, -1, &st, NULL) != SQLITE_OK) return -1;
	sqlite3_bind_text(st, 1, val, -1, SQLITE_STATIC);
	sqlite3_bind_text(st, 2, id, -1, SQLITE_STATIC);
	if (key >= 0) sqlite3_bind_int64(st, 3, key);
	int rc = sqlite3_step(st);
	sqlite3_finalize(st);
	if (rc != SQLITE_DONE) return -1;
	*changes += sqlite3_changes(db);
	return 0;
}

static int integrity_ok(sqlite3 *db) {
	sqlite3_stmt *st;
	int ok = 0;
	if (sqlite3_prepare_v2(db, "PRAGMA integrity_check", -1, &st, NULL) != SQLITE_OK) return 0;
	if (sqlite3_step(st) == SQLITE_ROW) ok = !strcmp((const char *)sqlite3_column_text(st, 0), "ok");
	sqlite3_finalize(st);
	return ok;
}

/* Shell ukládá texty s entitami, šablony i balík je mají bez nich. */
static const struct { const char *entity; char c; } ENTITIES[] = {
	{ "&amp;", '&' }, { "&lt;", '<' }, { "&gt;", '>' }, { "&apos;", '\'' }, { "&quot;", '"' } };
#define NENTITIES (sizeof(ENTITIES) / sizeof(*ENTITIES))

static uint32_t hash_unescaped(const char *s, size_t n, char *tmp) {
	size_t o = 0;
	for (size_t i = 0; i < n;) {
		size_t k = 0;
		for (; k < NENTITIES; k++) {
			size_t len = strlen(ENTITIES[k].entity);
			if (n - i >= len && !memcmp(s + i, ENTITIES[k].entity, len)) { tmp[o++] = ENTITIES[k].c; i += len; break; }
		}
		if (k == NENTITIES) tmp[o++] = s[i++];
	}
	return fnv1a(tmp, o);
}

static void append_escaped(sqlite3_str *out, const uint8_t *s, size_t n) {
	for (size_t i = 0; i < n; i++) {
		size_t k = 0;
		while (k < NENTITIES && ENTITIES[k].c != (char)s[i]) k++;
		if (k < NENTITIES) sqlite3_str_appendall(out, ENTITIES[k].entity);
		else sqlite3_str_append(out, (const char *)s + i, 1);
	}
}

/* Vymění texty <str> v uložené položce bubliny. 1 = změněno (out uvolní sqlite3_free), 0 = beze změny, -1 = chyba */
static int patch_item(const char *xml, const char *id, const AppText *texts, int ntexts, char **out) {
	int changed = 0;
	const char *p = xml, *s = xml;
	char *tmp = malloc(strlen(xml) + 1);
	sqlite3_str *o = sqlite3_str_new(NULL);
	while (tmp && (s = strstr(s, "<str"))) {
		const char *text = strchr(s, '>'), *close = text ? strstr(text, "</str>") : NULL;
		if (!close) break;
		text++;
		s = close;
		uint32_t h = hash_unescaped(text, close - text, tmp);
		for (int i = 0; i < ntexts; i++) {
			if (texts[i].from != h || strcmp(texts[i].id, id)) continue;
			sqlite3_str_append(o, p, text - p);
			append_escaped(o, texts[i].to, texts[i].len);
			p = close;
			changed = 1;
			break;
		}
	}
	sqlite3_str_appendall(o, p);
	int bad = !tmp || sqlite3_str_errcode(o) != SQLITE_OK;
	free(tmp);
	*out = sqlite3_str_finish(o);
	if (!bad && *out && changed) return 1;
	sqlite3_free(*out);
	*out = NULL;
	return bad ? -1 : 0;
}

/* Obsah bublin si shell uloží při prvním spuštění a šablonu znovu čte jen občas. */
static int patch_livearea(sqlite3 *db, const AppText *texts, int ntexts, int *changes) {
	for (int i = 0; i < 10; i++) {
		char sql[128];
		sqlite3_stmt *get, *set;
		int rc = SQLITE_DONE, bad = 0;
		sqlite3_snprintf(sizeof(sql), sql, "SELECT rowid,titleId,item%d_xml FROM tbl_livearea_frame WHERE item%d_xml IS NOT NULL", i, i);
		if (sqlite3_prepare_v2(db, sql, -1, &get, NULL) != SQLITE_OK) return 0; /* jiná verze systému, názvy upravit jde */
		sqlite3_snprintf(sizeof(sql), sql, "UPDATE tbl_livearea_frame SET item%d_xml=?1 WHERE rowid=?2", i);
		if (sqlite3_prepare_v2(db, sql, -1, &set, NULL) != SQLITE_OK) { sqlite3_finalize(get); return -1; }
		while (!bad && (rc = sqlite3_step(get)) == SQLITE_ROW) {
			const char *id = (const char *)sqlite3_column_text(get, 1), *xml = (const char *)sqlite3_column_text(get, 2);
			char *fresh = NULL;
			int change = id && xml ? patch_item(xml, id, texts, ntexts, &fresh) : 0;
			if (change < 0) bad = 1;
			if (change <= 0) continue;
			sqlite3_bind_text(set, 1, fresh, -1, sqlite3_free);
			sqlite3_bind_int64(set, 2, sqlite3_column_int64(get, 0));
			bad = sqlite3_step(set) != SQLITE_DONE;
			sqlite3_reset(set);
			*changes += !bad;
		}
		sqlite3_finalize(get);
		sqlite3_finalize(set);
		if (bad || rc != SQLITE_DONE) return -1;
	}
	return 0;
}

int appdb_patch(const Buf *in, const AppTitle *titles, int count, const AppText *texts, int ntexts, Buf *out) {
	sqlite3 *db = NULL;
	int changes = 0, ret = -1;
	/* bajty 18 a 19 rovné 2 znamenají režim WAL, ten v paměti otevřít nejde */
	if (in->n < 512 || memcmp(in->p, "SQLite format 3", 16) || in->p[18] != 1 || in->p[19] != 1) return -1;
	if (sqlite3_open(":memory:", &db) != SQLITE_OK) goto end;
	uint8_t *copy = sqlite3_malloc64(in->n);
	if (!copy) goto end;
	memcpy(copy, in->p, in->n);
	if (sqlite3_deserialize(db, "main", copy, in->n, in->n,
			SQLITE_DESERIALIZE_FREEONCLOSE | SQLITE_DESERIALIZE_RESIZEABLE) != SQLITE_OK) goto end;
	if (!integrity_ok(db) || sqlite3_exec(db, "BEGIN", NULL, NULL, NULL) != SQLITE_OK) goto end;
	for (int i = 0; i < count; i++) {
		const AppTitle *t = &titles[i];
		const char *info = "UPDATE tbl_appinfo SET val=?1 WHERE titleId=?2 AND key=?3 AND val IS NOT ?1";
		if (run(db, info, t->title, t->id, fnv1a("TITLE_18", 8), &changes) ||
		    run(db, info, t->stitle, t->id, fnv1a("STITLE_18", 9), &changes) ||
		    run(db, "UPDATE tbl_appinfo_icon SET title=?1 WHERE titleId=?2 AND title IS NOT ?1 COLLATE BINARY",
		        t->stitle, t->id, -1, &changes)) goto end;
	}
	if (patch_livearea(db, texts, ntexts, &changes)) goto end;
	if (sqlite3_exec(db, "COMMIT", NULL, NULL, NULL) != SQLITE_OK || !integrity_ok(db)) goto end;
	if (!changes) { ret = 0; goto end; }
	sqlite3_int64 n;
	unsigned char *data = sqlite3_serialize(db, "main", &n, 0);
	if (!data) goto end;
	if ((out->p = malloc(n))) { memcpy(out->p, data, n); out->n = n; ret = 1; }
	sqlite3_free(data);
end:
	sqlite3_close(db);
	return ret;
}
