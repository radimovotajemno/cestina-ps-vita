#include "install.h"
#include "io.h"
#include <psp2/appmgr.h>
#include <psp2/apputil.h>
#include <psp2/ctrl.h>
#include <psp2/kernel/modulemgr.h>
#include <psp2/kernel/processmgr.h>
#include <psp2/kernel/threadmgr.h>
#include <psp2/power.h>
#include <psp2/shellutil.h>
#include <psp2/system_param.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <vita2d.h>

int _newlib_heap_size_user = 64 * 1024 * 1024;
unsigned int sceUserMainThreadStackSize = 1024 * 1024;

#define WHITE RGBA8(255, 255, 255, 255)
#define GREY  RGBA8(170, 180, 195, 255)
#define RED   RGBA8(255, 120, 110, 255)
#define GREEN RGBA8(130, 220, 140, 255)
#define BACK  RGBA8(17, 69, 126, 255)
#define DARK  RGBA8(16, 24, 38, 255)
#define FLAG_W 75
#define FLAG_H 50
#define NEEDED (40ull << 20)

static vita2d_pvf *font;
static vita2d_texture *flag;
static int line_y;

static void begin(void) {
	vita2d_start_drawing();
	vita2d_clear_screen();
	vita2d_draw_rectangle(0, 0, 960, 70, BACK);
	vita2d_pvf_draw_text(font, 40, 46, WHITE, 1.4f, "Čeština pro PS Vita");
	if (flag) vita2d_draw_texture(flag, 960 - FLAG_W - 30, 10);
	line_y = 120;
}
static void end(void) {
	vita2d_end_drawing();
	vita2d_swap_buffers();
	sceKernelPowerTick(SCE_KERNEL_POWER_TICK_DEFAULT);
}

/* Vypíše text, dlouhé řádky zalomí na mezerách. */
static void text(unsigned int color, const char *fmt, ...) {
	char s[1024], row[1024];
	va_list ap;
	va_start(ap, fmt);
	vsnprintf(s, sizeof(s), fmt, ap);
	va_end(ap);
	char *p = s;
	do {
		size_t len = strlen(p);
		strcpy(row, p);
		while (vita2d_pvf_text_width(font, 1.0f, row) > 880) {
			char *space = strrchr(row, ' ');
			if (!space) break;
			*space = 0;
		}
		vita2d_pvf_draw_text(font, 40, line_y, color, 1.0f, row);
		line_y += 30;
		size_t used = strlen(row);
		p += used < len ? used + 1 : len;
	} while (*p);
}
static void gap(void) { line_y += 14; }

static unsigned int pressed(void) {
	static unsigned int last = ~0u;
	SceCtrlData pad;
	memset(&pad, 0, sizeof(pad));
	sceCtrlPeekBufferPositive(0, &pad, 1);
	unsigned int now = pad.buttons & ~last;
	last = pad.buttons;
	return now;
}

static void progress(const char *what, int done, int total) {
	begin();
	text(WHITE, "Pracuji, nevypínej konzoli…");
	gap();
	vita2d_draw_rectangle(40, line_y, 880, 20, RGBA8(50, 62, 82, 255));
	vita2d_draw_rectangle(40, line_y, total ? 880.0f * done / total : 0, 20, GREEN);
	line_y += 60;
	text(GREY, "%d / %d", done, total);
	text(GREY, "%s", what);
	end();
}

static void message(unsigned int color, const char *title, const char *body) {
	for (;;) {
		begin();
		text(color, "%s", title);
		gap();
		text(WHITE, "%s", body);
		gap();
		text(GREY, "Kolečko: konec");
		end();
		if (pressed() & SCE_CTRL_CIRCLE) return;
	}
}

static int confirm(const char *title, const char *body) {
	for (;;) {
		begin();
		text(WHITE, "%s", title);
		gap();
		text(GREY, "%s", body);
		gap();
		text(GREEN, "Křížek: pokračovat");
		text(WHITE, "Kolečko: zpět");
		end();
		unsigned int b = pressed();
		if (b & SCE_CTRL_CROSS) return 1;
		if (b & SCE_CTRL_CIRCLE) return 0;
	}
}

/* Výsledek a restart. Vrací se jen při chybě. */
static void result(int ret, const Result *r, int install, int language) {
	for (;;) {
		begin();
		if (ret) {
			text(RED, install ? "Instalace se nepovedla" : "Odebrání se nepovedlo");
			gap();
			text(WHITE, "%s", r->error);
			gap();
			text(GREY, "Zpracované soubory: %d. Instalaci i odebrání můžeš spustit znovu.", r->files);
			gap();
			text(WHITE, "Kolečko: konec");
		} else {
			text(GREEN, install ? "Hotovo, čeština je nainstalovaná" : "Hotovo, čeština je odebraná");
			gap();
			if (install) {
				text(WHITE, "Soubory: %d, přeložené texty: %u.", r->files, r->strings);
				if (r->known != r->files) text(GREY, "Systém se liší od ověřené verze 3.60 (shodných souborů: %d).", r->known);
				if (r->failed || r->missing || r->untranslated)
					text(GREY, "V původním jazyce zůstává: %d souborů a %u textů.", r->failed + r->missing, r->untranslated);
				if (r->foreign) text(GREY, "Cizí úpravy odložené do zálohy: %d.", r->foreign);
				if (language != SCE_SYSTEM_PARAM_LANG_ENGLISH_GB)
					text(WHITE, "Po restartu nastav jazyk systému na English (United Kingdom).");
			} else text(WHITE, "Smazané soubory: %d.", r->files);
			if (r->titles < 0) text(GREY, "Názvy pod ikonami se nepovedlo změnit, zůstaly původní.");
			gap();
			text(WHITE, "Křížek: restartovat konzoli");
		}
		end();
		unsigned int b = pressed();
		if (ret && (b & SCE_CTRL_CIRCLE)) return;
		if (!ret && (b & SCE_CTRL_CROSS)) {
			scePowerRequestColdReset();
			sceKernelDelayThread(10 * 1000 * 1000);
		}
	}
}

static void lock_shell(int on) {
	if (on) sceShellUtilLock(SCE_SHELL_UTIL_LOCK_TYPE_PS_BTN | SCE_SHELL_UTIL_LOCK_TYPE_QUICK_MENU);
	else sceShellUtilUnlock(SCE_SHELL_UTIL_LOCK_TYPE_PS_BTN | SCE_SHELL_UTIL_LOCK_TYPE_QUICK_MENU);
}

static void app(void) {
	Pack pack;
	Buf raw = { 0 }, plugin = { 0 };
	Result r;
	char version[32] = "?";
	int language = -1;

	SceAppUtilInitParam init;
	SceAppUtilBootParam boot;
	memset(&init, 0, sizeof(init));
	memset(&boot, 0, sizeof(boot));
	sceAppUtilInit(&init, &boot);
	sceAppUtilSystemParamGetInt(SCE_SYSTEM_PARAM_ID_LANG, &language);
	SceKernelSystemSwVersion sw;
	memset(&sw, 0, sizeof(sw));
	sw.size = sizeof(sw);
	if (sceKernelGetSystemSwVersion(&sw) >= 0) snprintf(version, sizeof(version), "%.27s", sw.versionString);
	char real[16], shown[64];
	if (real_version(real, sizeof(real))) snprintf(real, sizeof(real), "%.15s", version);
	/* rozdíl znamená, že HENkaku předstírá jinou verzi */
	if (strncmp(real, version, strlen(real))) snprintf(shown, sizeof(shown), "%s (hlásí se jako %s)", real, version);
	else snprintf(shown, sizeof(shown), "%s", real);

	if (io_read("app0:preklad.bin", &raw) || pack_load(&pack, raw) || io_read("app0:vshPatch.skprx", &plugin)) {
		message(RED, "Instalátor je poškozený", "Stáhni a nainstaluj ho prosím znovu.");
		return;
	}
	int count = installed_count(&pack);
	for (;;) {
		begin();
		text(GREY, "Verze systému: %s", shown);
		text(GREY, count ? "Ve vshPatch je %d z %d souborů překladu." : "Překlad není nainstalovaný.", count, (int)pack.nfiles);
		gap();
		text(GREEN, count ? "Křížek: nainstalovat znovu (aktualizace)" : "Křížek: nainstalovat češtinu");
		if (count) text(WHITE, "Trojúhelník: odebrat češtinu");
		text(WHITE, "Kolečko: konec");
		gap();
		text(GREY, "Čeština nahradí jazyk English (United Kingdom). Systémový oddíl vs0: se nemění, upravené soubory "
			"se ukládají do ux0:vshPatch.");
		end();
		unsigned int b = pressed();
		if (b & SCE_CTRL_CIRCLE) return;
		if (b & SCE_CTRL_CROSS) {
			uint64_t max = 0, space = 0;
			if (sceAppMgrGetDevInfo("ux0:", &max, &space) >= 0 && space < NEEDED) {
				message(RED, "Málo místa", "Na paměťové kartě uvolni aspoň 40 MB.");
				continue;
			}
			if (!confirm("Nainstalovat češtinu?", "Potrvá to asi minutu a na konci se konzole restartuje. "
					"Měj nabitou baterii nebo připojenou nabíječku.")) continue;
			lock_shell(1);
			int ret = do_install(&pack, &plugin, progress, &r);
			result(ret, &r, 1, language);
			lock_shell(0);
			return;
		}
		if (count && (b & SCE_CTRL_TRIANGLE)) {
			if (!confirm("Odebrat češtinu?", "Systém se vrátí do původního stavu a konzole se restartuje.")) continue;
			lock_shell(1);
			int ret = do_uninstall(&pack, progress, &r);
			result(ret, &r, 0, language);
			lock_shell(0);
			return;
		}
	}
}

/* Hotové pixely RGBA. Bez vlajky se aplikace obejde, proto chyba jen vrátí NULL. */
static vita2d_texture *load_flag(void) {
	Buf raw = { 0 };
	vita2d_texture *t = NULL;
	if (!io_read("app0:flag.rgba", &raw) && raw.n == FLAG_W * FLAG_H * 4 && (t = vita2d_create_empty_texture(FLAG_W, FLAG_H))) {
		uint8_t *to = vita2d_texture_get_datap(t);
		unsigned int stride = vita2d_texture_get_stride(t);
		for (int y = 0; y < FLAG_H; y++) memcpy(to + y * stride, raw.p + y * FLAG_W * 4, FLAG_W * 4);
	}
	buf_free(&raw);
	return t;
}

int main(void) {
	sceShellUtilInitEvents(0);
	vita2d_init();
	vita2d_set_clear_color(DARK);
	/* Výchozí systémové písmo je japonské a česká písmena s háčky nemá. */
	const vita2d_system_pvf_config latin[] = { { SCE_PVF_LANGUAGE_LATIN, NULL } };
	font = vita2d_load_system_pvf(1, latin);
	if (!font) font = vita2d_load_custom_pvf("sa0:data/font/pvf/ltn0.pvf");
	flag = load_flag();
	if (font) app();
	vita2d_fini();
	sceKernelExitProcess(0);
	return 0;
}
