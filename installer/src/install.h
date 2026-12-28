#ifndef INSTALL_H
#define INSTALL_H
#include "core.h"

#define OVERLAY "ux0:vshPatch/"
#define DATA_DIR "ux0:data/psvita-cestina/"
#define PLUGIN "ur0:tai/vshPatch.skprx"
#define APPDB "ur0:shell/db/app.db"

typedef void (*Progress)(const char *what, int done, int total);

typedef struct {
	int files;          /* zapsané (nebo při odebrání smazané) soubory */
	int known;          /* originály shodné s FW 3.60 */
	int missing;        /* soubory, které na téhle konzoli nejsou */
	int failed;         /* soubory, které nešlo upravit, zůstaly původní */
	int foreign;        /* cizí úpravy odložené do zálohy / vrácené */
	unsigned strings, untranslated;
	int plugin_added;
	int titles;         /* 1 přepsané, 0 beze změny, -1 nepovedlo se */
	char error[256];    /* prázdné = v pořádku */
} Result;

/* Verze systému z hlavičky systémového modulu. sceKernelGetSystemSwVersion vrací číslo, které může
 * HENkaku podvrhnout. 0 = OK */
int real_version(char *out, size_t max);
int installed_count(const Pack *pack);
int do_install(const Pack *pack, const Buf *plugin, Progress progress, Result *r);   /* 0 = OK */
int do_uninstall(const Pack *pack, Progress progress, Result *r);
#endif
