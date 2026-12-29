#include "core.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

#define MAX_TABLE (16u << 20)
#define COMMON_PATH "data/external/common/common_resource.rco"
enum { TREE, IDTAB, IDHASH, STR, WSTR, HASH, IARR, FARR, FILES, NTAB };

void buf_free(Buf *b) { free(b->p); b->p = NULL; b->n = 0; }

static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint16_t rd16(const uint8_t *p) { return p[0] | p[1] << 8; }
static void wr32(uint8_t *p, uint32_t v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }
static size_t align16(size_t n) { return (n + 15) & ~(size_t)15; }

uint32_t fnv1a(const void *data, size_t n) {
	const uint8_t *p = data;
	uint32_t h = 0x811C9DC5u;
	while (n--) h = (h ^ *p++) * 0x01000193u;
	return h;
}

/* --- balík překladu ------------------------------------------------------- */

typedef struct { const uint8_t *p, *end; int bad; } Reader;

static const uint8_t *take(Reader *r, size_t n) {
	static const uint8_t zero[256];
	if (r->bad || (size_t)(r->end - r->p) < n) { r->bad = 1; return n <= sizeof(zero) ? zero : NULL; }
	r->p += n;
	return r->p - n;
}
static void take_str(Reader *r, char *out, size_t max) {
	size_t n = *take(r, 1);
	const uint8_t *s = take(r, n);
	if (n >= max) { r->bad = 1; return; }
	memcpy(out, s, n);
	out[n] = 0;
}

void pack_free(Pack *pack) {
	if (pack->files)
		for (uint32_t i = 0; i < pack->nfiles; i++) free(pack->files[i].strings);
	free(pack->files);
	free(pack->texts);
	free(pack->labels);
	buf_free(&pack->raw);
	memset(pack, 0, sizeof(*pack));
}

int pack_load(Pack *pack, Buf raw) {
	memset(pack, 0, sizeof(*pack));
	pack->raw = raw;
	if (raw.n < 16 || memcmp(raw.p, "CZP2", 4) || crc32(0, raw.p, raw.n - 4) != rd32(raw.p + raw.n - 4)) goto bad;
	Reader r = { raw.p + 4, raw.p + raw.n - 4, 0 };
	uint32_t nfiles = rd32(take(&r, 4)), ntexts = rd32(take(&r, 4));
	if (nfiles > 1000 || ntexts > 1000) goto bad;
	pack->files = calloc(nfiles + 1, sizeof(PackFile));
	pack->texts = calloc(ntexts + 1, sizeof(PackString));
	if (!pack->files || !pack->texts) goto bad;
	pack->nfiles = nfiles;
	pack->ntexts = ntexts;
	for (uint32_t i = 0; i < nfiles && !r.bad; i++) {
		PackFile *f = &pack->files[i];
		f->kind = *take(&r, 1);
		take_str(&r, f->path, sizeof(f->path));
		f->crc = rd32(take(&r, 4));
		if (f->kind == KIND_RCO) {
			f->count = rd32(take(&r, 4));
			if (f->count > 20000 || !(f->strings = calloc(f->count + 1, sizeof(PackString)))) goto bad;
			for (uint32_t k = 0; k < f->count && !r.bad; k++) {
				PackString *s = &f->strings[k];
				s->id = rd32(take(&r, 4));
				s->orig = rd32(take(&r, 4));
				s->len = rd16(take(&r, 2));
				s->data = take(&r, s->len);
			}
		} else if (f->kind == KIND_SFO) {
			take_str(&r, f->title, sizeof(f->title));
			take_str(&r, f->stitle, sizeof(f->stitle));
		} else if (f->kind != KIND_TEMPLATE) goto bad;
	}
	for (uint32_t i = 0; i < ntexts && !r.bad; i++) {
		PackString *s = &pack->texts[i];
		s->orig = rd32(take(&r, 4));
		s->len = rd16(take(&r, 2));
		s->data = take(&r, s->len);
	}
	take_str(&r, pack->labels_path, sizeof(pack->labels_path));
	uint32_t nlabels = rd32(take(&r, 4));
	if (r.bad || nlabels > 1000 || !(pack->labels = calloc(nlabels + 1, sizeof(PackString)))) goto bad;
	pack->nlabels = nlabels;
	for (uint32_t i = 0; i < nlabels && !r.bad; i++) {
		PackString *s = &pack->labels[i];
		s->id = rd32(take(&r, 4));
		s->orig = rd32(take(&r, 4));
		s->len = rd16(take(&r, 2));
		s->data = take(&r, s->len);
		if (s->len < 5) goto bad;
	}
	if (!r.bad && r.p == r.end) return 0;
bad:
	pack_free(pack);
	return -1;
}

/* --- CXML (docs/format-rco.md) -------------------------------------------- */

typedef struct { const uint8_t *p; size_t n; uint32_t off[NTAB], size[NTAB]; } Cxml;

static int cxml_open(Cxml *c, const uint8_t *p, size_t n, const char *magic) {
	if (n < 80 || memcmp(p, magic, 4)) return -1;
	c->p = p;
	c->n = n;
	for (int i = 0; i < NTAB; i++) {
		c->off[i] = rd32(p + 8 + 8 * i);
		c->size[i] = rd32(p + 12 + 8 * i);
		if (c->off[i] > n || c->size[i] > n - c->off[i]) return -1;
	}
	/* poslední znak tabulky názvů musí být NUL, aby šly bezpečně porovnávat */
	if (!c->size[STR] || p[c->off[STR] + c->size[STR] - 1]) return -1;
	return 0;
}

static int name_is(const Cxml *c, uint32_t off, const char *s) {
	return off < c->size[STR] && !strcmp((const char *)c->p + c->off[STR] + off, s);
}

/* Elementy leží v tabulce tree těsně za sebou. Vrátí velikost elementu, 0 = chyba. */
static size_t elem_size(const Cxml *c, size_t pos) {
	if (c->size[TREE] - pos < 28) return 0;
	uint32_t nattr = rd32(c->p + c->off[TREE] + pos + 4);
	if (nattr > (c->size[TREE] - pos - 28) / 16) return 0;
	return 28 + (size_t)nattr * 16;
}

/* Offset atributu od začátku souboru, 0 = není. */
static size_t find_attr(const Cxml *c, size_t pos, const char *key) {
	size_t base = c->off[TREE] + pos;
	uint32_t nattr = rd32(c->p + base + 4);
	for (uint32_t i = 0; i < nattr; i++)
		if (name_is(c, rd32(c->p + base + 28 + 16 * i), key)) return base + 28 + 16 * i;
	return 0;
}

static const PackString *find_string(const PackFile *f, uint32_t id) {
	uint32_t lo = 0, hi = f->count;
	while (lo < hi) {
		uint32_t mid = (lo + hi) / 2;
		if (f->strings[mid].id < id) lo = mid + 1; else hi = mid;
	}
	return lo < f->count && f->strings[lo].id == id ? &f->strings[lo] : NULL;
}

/* Nová tabulka řetězců. S out == NULL jen spočítá statistiku. */
static int patch_table(const PackFile *f, const Buf *in, Buf *out, Stats *st) {
	Cxml c;
	if (cxml_open(&c, in->p, in->n, "RCSF")) return -1;
	for (int i = HASH; i < NTAB; i++) if (c.size[i]) return -1;
	size_t count = 0, extra = 0, k = 0;
	for (size_t pos = 0, s; pos < c.size[TREE]; pos += s, count++)
		if (!(s = elem_size(&c, pos))) return -1;
	for (uint32_t i = 0; i < f->count; i++) extra += f->strings[i].len + 2;

	typedef struct { const uint8_t *p; uint32_t len, off, hash; } Seen;
	Seen *seen = NULL;
	uint8_t *o = NULL;
	size_t start = c.off[WSTR], w = 0;
	size_t cap = start + (size_t)in->n * 2 + extra + count * 2 + 32;
	if (out) {
		seen = malloc((count + 1) * sizeof(Seen));
		o = calloc(1, cap);
		if (!seen || !o) goto bad;
		memcpy(o, in->p, start);
	}
	for (size_t pos = 0; pos < c.size[TREE]; pos += elem_size(&c, pos)) {
		if (!name_is(&c, rd32(c.p + c.off[TREE] + pos), "string")) continue;
		size_t src = find_attr(&c, pos, "src"), ida = find_attr(&c, pos, "id");
		if (!src || !ida || rd32(c.p + src + 4) != 4 || rd32(c.p + ida + 4) != 11) goto bad;
		uint64_t a = (uint64_t)rd32(c.p + src + 8) * 2;
		uint32_t len = rd32(c.p + src + 12), h = rd32(c.p + ida + 8);
		if (a > c.size[WSTR] || len > c.size[WSTR] - a || (len & 1)) goto bad;
		if (c.size[IDHASH] < 8 || h > c.size[IDHASH] - 8) goto bad;
		const uint8_t *text = c.p + c.off[WSTR] + a;
		const PackString *t = find_string(f, rd32(c.p + c.off[IDHASH] + h + 4));
		if (t) {
			if (fnv1a(text, len) == t->orig) { text = t->data; len = t->len; st->applied++; }
			else if (len == t->len && !memcmp(text, t->data, len)) st->same++;
			else st->other++;
		}
		if (!out) continue;
		uint32_t hash = fnv1a(text, len);
		size_t j = 0;
		while (j < k && !(seen[j].hash == hash && seen[j].len == len && !memcmp(seen[j].p, text, len))) j++;
		if (j == k) {
			if (start + w + len + 2 + 16 > cap) goto bad;
			seen[k++] = (Seen){ text, len, (uint32_t)(w / 2), hash };
			memcpy(o + start + w, text, len);
			w += len + 2;
		}
		wr32(o + src + 8, seen[j].off);
		wr32(o + src + 12, len);
	}
	if (out) {
		size_t end = align16(start + w);
		wr32(o + 8 + 8 * WSTR + 4, w);
		for (int i = HASH; i < NTAB; i++) { wr32(o + 8 + 8 * i, end); wr32(o + 12 + 8 * i, 0); }
		out->p = o;
		out->n = end;
	}
	free(seen);
	return 0;
bad:
	free(seen);
	free(o);
	return -1;
}

/* Aplikace čtou společné texty (Zrušit, Odstranit...) z common_resource.rco mimo vshPatch, takže by
 * zůstaly anglicky. Přidáme je na konec jejich vlastní tabulky, ta má přednost. */
static int add_common(const PackFile *common, Buf *t) {
	Cxml c;
	size_t extra = 0, last = 0, size[NTAB];
	uint8_t *tab[NTAB] = { 0 }, *o = NULL, pattern[60];
	int ret = -1;
	if (cxml_open(&c, t->p, t->n, "RCSF") || c.size[TREE] < 28 || (c.size[IDHASH] & 7)) return -1;
	last = rd32(c.p + c.off[TREE] + 24);
	/* jiné uspořádání, než známe: soubor zůstane bez doplnění */
	if (last < 28 || last >= c.size[TREE] || elem_size(&c, last) != 60 || c.size[TREE] - last != 60) return 0;
	size_t src = find_attr(&c, last, "src"), id = find_attr(&c, last, "id");
	if (!src || !id) return 0;
	src -= c.off[TREE] + last;
	id -= c.off[TREE] + last;
	memcpy(pattern, c.p + c.off[TREE] + last, 60);
	for (uint32_t i = 0; i < common->count; i++) extra += common->strings[i].len + 2;
	for (int i = 0; i < NTAB; i++) {
		size[i] = c.size[i];
		if (!(tab[i] = malloc(size[i] + extra + common->count * 60u + 1))) goto end;
		memcpy(tab[i], c.p + c.off[i], size[i]);
	}
	for (uint32_t i = 0; i < common->count; i++) {
		const PackString *s = &common->strings[i];
		size_t k = 0, pos = size[TREE];
		while (k < c.size[IDHASH] && rd32(tab[IDHASH] + k + 4) != s->id) k += 8;
		if (k < c.size[IDHASH]) continue;
		uint8_t *e = tab[TREE] + pos;
		memcpy(e, pattern, 60);
		wr32(e + 12, last);
		wr32(e + 16, 0xFFFFFFFFu);
		wr32(e + src + 8, size[WSTR] / 2);
		wr32(e + src + 12, s->len);
		wr32(e + id + 8, size[IDHASH]);
		wr32(tab[TREE] + last + 16, pos);
		wr32(tab[TREE] + 24, pos);
		size[TREE] += 60;
		wr32(tab[IDHASH] + size[IDHASH], pos);
		wr32(tab[IDHASH] + size[IDHASH] + 4, s->id);
		size[IDHASH] += 8;
		memcpy(tab[WSTR] + size[WSTR], s->data, s->len);
		memset(tab[WSTR] + size[WSTR] + s->len, 0, 2);
		size[WSTR] += s->len + 2;
		last = pos;
	}
	size_t n = 80;
	for (int i = 0; i < NTAB; i++) n = align16(n + size[i]);
	if (n > MAX_TABLE || !(o = calloc(1, n))) goto end;
	memcpy(o, t->p, 80);
	n = 80;
	for (int i = 0; i < NTAB; i++) {
		wr32(o + 8 + 8 * i, n);
		wr32(o + 12 + 8 * i, size[i]);
		memcpy(o + n, tab[i], size[i]);
		n = align16(n + size[i]);
	}
	free(t->p);
	t->p = o;
	t->n = n;
	ret = 0;
end:
	for (int i = 0; i < NTAB; i++) free(tab[i]);
	return ret;
}

/* Shell vidí přeložený společný soubor i přes vshPatch, ostatní procesy ne. */
static const PackFile *common_for(const Pack *pack, const PackFile *f) {
	if (!strcmp(f->path, COMMON_PATH) || !strncmp(f->path, "vsh/shell/", 10)) return NULL;
	for (uint32_t i = 0; i < pack->nfiles; i++)
		if (pack->files[i].kind == KIND_RCO && !strcmp(pack->files[i].path, COMMON_PATH)) return &pack->files[i];
	return NULL;
}

static int inflate_exact(const uint8_t *p, size_t n, size_t size, Buf *out) {
	uLongf len = size;
	if (!size || size > MAX_TABLE || !(out->p = malloc(size))) return -1;
	if (uncompress(out->p, &len, p, n) != Z_OK || len != size) { buf_free(out); return -1; }
	out->n = len;
	return 0;
}

/* Obrázky popisků kláves. Nový se přidá na konec, vymění se jen za známý originál.
 * Co nesedí (jiná verze systému), zůstane původní. */
static int patch_labels(const Pack *pack, Buf *b) {
	Cxml c;
	if (cxml_open(&c, b->p, b->n, "RCOF") || c.off[FILES] + (size_t)c.size[FILES] != b->n) return -1;
	size_t extra = 0, end = c.size[FILES];
	for (uint32_t i = 0; i < pack->nlabels; i++) extra += pack->labels[i].len + 16;
	uint8_t *o = calloc(1, b->n + extra);
	if (!o) return -1;
	memcpy(o, b->p, b->n);
	for (size_t pos = 0, s; pos < c.size[TREE]; pos += s) {
		if (!(s = elem_size(&c, pos))) { free(o); return -1; }
		if (!name_is(&c, rd32(c.p + c.off[TREE] + pos), "texture")) continue;
		size_t src = find_attr(&c, pos, "src"), id = find_attr(&c, pos, "id"), osz = find_attr(&c, pos, "origsize");
		if (!src || !id || !osz || rd32(c.p + src + 4) != 8 || rd32(c.p + id + 4) != 11 || rd32(c.p + osz + 4) != 1) continue;
		uint32_t a = rd32(c.p + src + 8), len = rd32(c.p + src + 12), h = rd32(c.p + id + 8);
		if (a > c.size[FILES] || len > c.size[FILES] - a || c.size[IDHASH] < 8 || h > c.size[IDHASH] - 8) continue;
		uint32_t tid = rd32(c.p + c.off[IDHASH] + h + 4);
		for (uint32_t i = 0; i < pack->nlabels; i++) {
			const PackString *t = &pack->labels[i];
			if (t->id != tid || t->orig != fnv1a(c.p + c.off[FILES] + a, len)) continue;
			/* stejné id víckrát v poškozeném souboru by přeteklo vyhrazené místo */
			if (align16(end) + t->len - 4 > c.size[FILES] + extra) break;
			end = align16(end);
			memcpy(o + c.off[FILES] + end, t->data + 4, t->len - 4);
			wr32(o + src + 8, end);
			wr32(o + src + 12, t->len - 4);
			wr32(o + osz + 8, rd32(t->data));
			end += t->len - 4;
			break;
		}
	}
	wr32(o + 12 + 8 * FILES, end);
	size_t n = c.off[FILES] + end;
	free(b->p);
	b->p = o;
	b->n = n;
	return 0;
}

static int patch_rco(const PackFile *f, const PackFile *common, const Buf *in, Buf *out, Stats *st) {
	Cxml c;
	Buf table = { 0 }, fresh = { 0 }, check = { 0 };
	uint8_t *packed = NULL;
	size_t loc = 0;
	int found = 0, ret = -1;
	if (cxml_open(&c, in->p, in->n, "RCOF")) return -1;
	for (size_t pos = 0, s; pos < c.size[TREE]; pos += s) {
		if (!(s = elem_size(&c, pos))) return -1;
		if (!name_is(&c, rd32(c.p + c.off[TREE] + pos), "locale")) continue;
		size_t id = find_attr(&c, pos, "id");
		if (!id || rd32(c.p + id + 4) != 9) return -1;
		uint32_t a = rd32(c.p + id + 8);
		if (a > c.size[IDTAB]) return -1;
		if (c.size[IDTAB] - a >= 10 && !memcmp(c.p + c.off[IDTAB] + a + 4, "en-gb", 6)) { loc = pos; found++; }
	}
	if (found != 1) return -1;
	size_t src = find_attr(&c, loc, "src"), osz = find_attr(&c, loc, "origsize"), cmp = find_attr(&c, loc, "compress");
	if (!src || !osz || !cmp || rd32(c.p + src + 4) != 8 || rd32(c.p + osz + 4) != 1) return -1;
	uint32_t a = rd32(c.p + src + 8), b = rd32(c.p + src + 12);
	if (a > c.size[FILES] || b > c.size[FILES] - a) return -1;
	if (c.off[FILES] + (size_t)c.size[FILES] != in->n) return -1;
	if (inflate_exact(c.p + c.off[FILES] + a, b, rd32(c.p + osz + 8), &table)) return -1;
	if (patch_table(f, &table, out ? &fresh : NULL, st)) goto end;
	if (!out || !st->applied) { ret = 0; goto end; }
	if (common && add_common(common, &fresh)) goto end;

	uLongf plen = compressBound(fresh.n);
	size_t start = align16(c.size[FILES]);
	if (!(packed = malloc(plen)) || compress2(packed, &plen, fresh.p, fresh.n, 9) != Z_OK) goto end;
	if (!(out->p = calloc(1, c.off[FILES] + start + plen))) goto end;
	out->n = c.off[FILES] + start + plen;
	memcpy(out->p, in->p, in->n);
	memcpy(out->p + c.off[FILES] + start, packed, plen);
	wr32(out->p + src + 8, start);
	wr32(out->p + src + 12, plen);
	wr32(out->p + osz + 8, fresh.n);
	wr32(out->p + 12 + 8 * FILES, start + plen);
	/* zpětná kontrola: vložený blok se musí rozbalit na to, co jsme sestavili */
	if (inflate_exact(out->p + c.off[FILES] + start, plen, fresh.n, &check) || memcmp(check.p, fresh.p, fresh.n)) {
		buf_free(out);
		goto end;
	}
	ret = 0;
end:
	free(packed);
	buf_free(&table);
	buf_free(&fresh);
	buf_free(&check);
	return ret;
}

/* --- param.sfo ------------------------------------------------------------ */

static int sfo_find(const Buf *b, const char *key, size_t *entry, size_t *data, uint32_t *max) {
	if (b->n < 20 || memcmp(b->p, "\0PSF", 4)) return -1;
	uint32_t keys = rd32(b->p + 8), vals = rd32(b->p + 12), count = rd32(b->p + 16);
	size_t klen = strlen(key) + 1;
	if (count > (b->n - 20) / 16 || keys > b->n || vals > b->n) return -1;
	for (uint32_t i = 0; i < count; i++) {
		size_t e = 20 + 16 * i, k = keys + (size_t)rd16(b->p + e), d = vals + (size_t)rd32(b->p + e + 12);
		uint32_t m = rd32(b->p + e + 8);
		if (k > b->n || b->n - k < klen || memcmp(b->p + k, key, klen)) continue;
		if (d > b->n || m > b->n - d) return -1;
		*entry = e; *data = d; *max = m;
		return 0;
	}
	return -1;
}

int sfo_get(const Buf *sfo, const char *key, char *out, size_t max) {
	size_t e, d;
	uint32_t m;
	if (sfo_find(sfo, key, &e, &d, &m)) return -1;
	size_t n = 0;
	while (n < m && sfo->p[d + n]) n++;
	if (n >= max) return -1;
	memcpy(out, sfo->p + d, n);
	out[n] = 0;
	return 0;
}

static int patch_sfo(const PackFile *f, const Buf *in, Buf *out, Stats *st) {
	const char *keys[2] = { "TITLE_18", "STITLE_18" }, *vals[2] = { f->title, f->stitle };
	size_t e[2], d[2];
	uint32_t m[2];
	for (int i = 0; i < 2; i++) {
		if (sfo_find(in, keys[i], &e[i], &d[i], &m[i]) || strlen(vals[i]) + 1 > m[i]) return -1;
		size_t n = strlen(vals[i]) + 1;
		if (!memcmp(in->p + d[i], vals[i], n)) st->same++; else st->applied++;
	}
	if (!out || !st->applied) return 0;
	if (!(out->p = malloc(in->n))) return -1;
	out->n = in->n;
	memcpy(out->p, in->p, in->n);
	for (int i = 0; i < 2; i++) {
		size_t n = strlen(vals[i]) + 1;
		memset(out->p + d[i], 0, m[i]);
		memcpy(out->p + d[i], vals[i], n);
		wr32(out->p + e[i] + 4, n);
	}
	return 0;
}

/* --- template.xml ---------------------------------------------------------- */

static const uint8_t *find(const uint8_t *p, const uint8_t *end, const char *s) {
	size_t n = strlen(s);
	for (; (size_t)(end - p) >= n; p++) if (!memcmp(p, s, n)) return p;
	return NULL;
}

static int is_en_gb(const uint8_t *p, const uint8_t *end) {
	while ((p = find(p, end, "<lang>"))) {
		p += 6;
		while (p < end && isspace(*p)) p++;
		if (end - p < 5 || memcmp(p, "en-gb", 5)) continue;
		p += 5;
		while (p < end && isspace(*p)) p++;
		if (end - p >= 7 && !memcmp(p, "</lang>", 7)) return 1;
	}
	return 0;
}

static int patch_template(const Pack *pack, const Buf *in, Buf *out, Stats *st) {
	const uint8_t *p = in->p, *end = in->p + in->n;
	size_t maxlen = 0, items = 0, n = 0;
	for (uint32_t i = 0; i < pack->ntexts; i++) if (pack->texts[i].len > maxlen) maxlen = pack->texts[i].len;
	for (const uint8_t *q = p; (q = find(q, end, "<str")); q++) items++;
	uint8_t *o = malloc(in->n + items * maxlen + 1);
	if (!o) return -1;
#define COPY(to) do { memcpy(o + n, p, (to) - p); n += (to) - p; p = (to); } while (0)
	const uint8_t *item;
	while ((item = find(p, end, "<liveitem>"))) {
		const uint8_t *stop = find(item, end, "</liveitem>");
		if (!stop) break;
		COPY(item);
		if (is_en_gb(item, stop)) {
			const uint8_t *s;
			while ((s = find(p, stop, "<str"))) {
				const uint8_t *text = find(s, stop, ">"), *close;
				if (!text || !(close = find(text, stop, "</str>"))) { free(o); return -1; }
				text++;
				if (!isspace(s[4]) && s[4] != '>') { COPY(text); continue; }
				COPY(text);
				uint32_t h = fnv1a(text, close - text);
				const PackString *t = NULL;
				int same = 0;
				for (uint32_t i = 0; i < pack->ntexts; i++) {
					if (pack->texts[i].orig == h) t = &pack->texts[i];
					if (pack->texts[i].len == close - text && !memcmp(pack->texts[i].data, text, close - text)) same = 1;
				}
				if (t) { memcpy(o + n, t->data, t->len); n += t->len; p = close; st->applied++; }
				else if (same) st->same++; else st->other++;
				COPY(close);
			}
		}
		COPY(stop + 11);
	}
	COPY(end);
#undef COPY
	if (out && st->applied) { out->p = o; out->n = n; } else free(o);
	return 0;
}

int template_texts(const Buf *in, PackString *out, int max) {
	const uint8_t *p = in->p, *end = in->p + in->n, *item;
	int n = 0;
	while ((item = find(p, end, "<liveitem>"))) {
		const uint8_t *stop = find(item, end, "</liveitem>"), *s = item;
		if (!stop) break;
		p = stop;
		if (!is_en_gb(item, stop)) continue;
		while (n < max && (s = find(s, stop, "<str"))) {
			const uint8_t *text = find(s, stop, ">"), *close;
			if (!text || !(close = find(text, stop, "</str>"))) break;
			text++;
			if ((isspace(s[4]) || s[4] == '>') && (size_t)(close - text) <= UINT16_MAX)
				out[n++] = (PackString){ 0, fnv1a(text, close - text), close - text, text };
			s = close;
		}
	}
	return n;
}

int patch_file(const Pack *pack, const PackFile *f, const Buf *in, Buf *out, Stats *st) {
	memset(st, 0, sizeof(*st));
	if (out) memset(out, 0, sizeof(*out));
	switch (f->kind) {
	case KIND_RCO:
		if (patch_rco(f, common_for(pack, f), in, out, st)) return -1;
		if (!out || !out->p || strcmp(f->path, pack->labels_path) || !patch_labels(pack, out)) return 0;
		buf_free(out);
		return -1;
	case KIND_SFO: return patch_sfo(f, in, out, st);
	default: return patch_template(pack, in, out, st);
	}
}

int is_ours(const Pack *pack, const PackFile *f, const Buf *in) {
	Stats st;
	return !patch_file(pack, f, in, NULL, &st) && st.same && st.same >= st.applied + st.other;
}

/* --- config.txt pro taiHEN -------------------------------------------------- */

static size_t line_end(const Buf *b, size_t pos) {
	while (pos < b->n && b->p[pos] != '\n') pos++;
	return pos;
}
/* Řádek bez okrajových mezer */
static void trim(const Buf *b, size_t from, size_t to, const char **s, size_t *n) {
	while (from < to && isspace(b->p[from])) from++;
	while (to > from && isspace(b->p[to - 1])) to--;
	*s = (const char *)b->p + from;
	*n = to - from;
}
static int ieq(const char *a, const char *b, size_t n) {
	while (n--) if (tolower((unsigned char)*a++) != tolower((unsigned char)*b++)) return 0;
	return 1;
}

int config_add(const Buf *in, const char *line, const char *plugin_name, Buf *out) {
	size_t at = 0, plen = strlen(plugin_name), n;
	int kernel = 0, first = 0;
	const char *s, *nl = "\n";
	for (size_t pos = 0; pos < in->n;) {
		size_t end = line_end(in, pos);
		if (end < in->n && end > pos && in->p[end - 1] == '\r') nl = "\r\n";
		trim(in, pos, end, &s, &n);
		if (n && *s == '*') {
			kernel = n == 7 && ieq(s, "*KERNEL", 7);
			if (kernel && !first) { first = 1; at = end; } else if (first == 1) first = 2;
		} else if (n && *s != '#') {
			if (kernel && n >= plen && ieq(s + n - plen, plugin_name, plen)) return 0;
			if (first == 1) at = end;
		}
		pos = end + 1;
	}
	char add[256];
	int len;
	if (first) { /* za poslední plugin první sekce *KERNEL */
		if (at && in->p[at - 1] == '\r') at--;
		len = snprintf(add, sizeof(add), "%s%s", nl, line);
	} else {
		at = in->n;
		len = snprintf(add, sizeof(add), "%s*KERNEL%s%s%s", in->n && in->p[in->n - 1] != '\n' ? nl : "", nl, line, nl);
	}
	if (len < 0 || len >= (int)sizeof(add) || !(out->p = malloc(in->n + len))) return -1;
	out->n = in->n + len;
	memcpy(out->p, in->p, at);
	memcpy(out->p + at, add, len);
	memcpy(out->p + at + len, in->p + at, in->n - at);
	return 1;
}

int config_remove(const Buf *in, const char *line, Buf *out) {
	int changed = 0;
	size_t n;
	const char *s;
	if (!(out->p = malloc(in->n + 1))) return -1;
	out->n = 0;
	for (size_t pos = 0; pos < in->n;) {
		size_t end = line_end(in, pos), next = end < in->n ? end + 1 : end;
		trim(in, pos, end, &s, &n);
		if (n == strlen(line) && ieq(s, line, n)) changed = 1;
		else { memcpy(out->p + out->n, in->p + pos, next - pos); out->n += next - pos; }
		pos = next;
	}
	if (!changed) buf_free(out);
	return changed;
}
