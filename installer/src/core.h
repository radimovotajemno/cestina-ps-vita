/* Úpravy systémových souborů v paměti. Bez závislosti na Vitě, testuje se i na PC. */
#ifndef CORE_H
#define CORE_H
#include <stddef.h>
#include <stdint.h>

typedef struct { uint8_t *p; size_t n; } Buf;
void buf_free(Buf *b);

enum { KIND_RCO, KIND_SFO, KIND_TEMPLATE };

typedef struct { uint32_t id, orig; uint16_t len; const uint8_t *data; } PackString;
typedef struct {
	int kind;
	char path[128];          /* bez "vs0:" */
	uint32_t crc;            /* CRC32 originálu z FW 3.60 */
	uint32_t count;          /* KIND_RCO */
	PackString *strings;
	char title[128], stitle[52]; /* KIND_SFO */
} PackFile;
typedef struct {
	Buf raw;
	uint32_t nfiles, ntexts, nlabels;
	PackFile *files;
	PackString *texts;       /* šablony, id se nepoužívá */
	char labels_path[128];   /* RCO s obrázky popisků kláves */
	PackString *labels;      /* data: u32 velikost po rozbalení + zlib */
} Pack;

/* applied: přeložené texty, same: texty, které už česky byly, other: neznámé originály */
typedef struct { unsigned applied, same, other; } Stats;

uint32_t fnv1a(const void *data, size_t n);
int pack_load(Pack *pack, Buf raw);          /* 0 = OK, raw převezme */
void pack_free(Pack *pack);

/* 0 = OK. Vstup se nemění. Při applied == 0 zůstane out prázdný. */
int patch_file(const Pack *pack, const PackFile *f, const Buf *in, Buf *out, Stats *st);
/* Je soubor náš překlad (i ze starší verze)? */
int is_ours(const Pack *pack, const PackFile *f, const Buf *in);
/* Texty položek en-gb v template.xml, orig je jejich otisk. Vrací počet, data ukazují do in. */
int template_texts(const Buf *in, PackString *out, int max);
int sfo_get(const Buf *sfo, const char *key, char *out, size_t max);

/* 1 = změněno, 0 = není co měnit, -1 = chyba */
int config_add(const Buf *in, const char *line, const char *plugin_name, Buf *out);
int config_remove(const Buf *in, const char *line, Buf *out);

typedef struct { char id[16], title[128], stitle[52]; } AppTitle;
/* Text v bublině aplikace: otisk toho, co se má nahradit, a nový text */
typedef struct { char id[16]; uint32_t from; const uint8_t *to; uint16_t len; } AppText;
int appdb_patch(const Buf *in, const AppTitle *titles, int count, const AppText *texts, int ntexts, Buf *out);
#endif
