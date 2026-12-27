# Analýza Vitohlyadu

Vitohlyad je homebrew instalátor ukrajinské lokalizace systému PS Vita. Je to jediný nalezený projekt, který překládá celý systém do jazyka, který Sony nepodporuje, a proto z něj vycházíme.

- Zdroj: https://github.com/v-atamanenko/vitohlyad, commit `d555437` z 2024-08-14, verze 0.9
- Analyzováno 2026-12-25 čtením zdrojáku a rozborem všech 146 datových souborů. Nic z toho nebylo vyzkoušeno na konzoli.
- Hotovou češtinu systému se nepodařilo najít.

## Výchozí stav

Systém Vity zná 20 jazyků s pevnými ID:

| ID | Jazyk | ID | Jazyk | ID | Jazyk | ID | Jazyk |
|---|---|---|---|---|---|---|---|
| 0 | japonština | 5 | italština | 10 | čínština (trad.) | 15 | norština |
| 1 | angličtina (US) | 6 | nizozemština | 11 | čínština (zjedn.) | 16 | polština |
| 2 | francouzština | 7 | portugalština (PT) | 12 | finština | 17 | portugalština (BR) |
| 3 | španělština | 8 | ruština | 13 | švédština | 18 | angličtina (UK) |
| 4 | němčina | 9 | korejština | 14 | dánština | 19 | turečtina |

Nový jazyk se přidat nedá, dá se jen nahradit obsah některého slotu.

## Co instalátor dělá

Všechno je v `src/main.c` (658 řádků).

1. Zamkne tlačítko PS a načte dva kernel pluginy jen po dobu běhu: `nosleep.skprx` (hotová binárka v `extras/`) a `cdlg-fix.skprx` (řádky 53–69). Druhý přesměrovává otevírání `libcdlg*.suprx` a dvou RCO, aby instalátoru fungovala systémová dialogová okna i po přemountování vs0. Po instalaci žádný plugin v systému nezůstává.
2. Přemountuje `vs0:` pro zápis přes `vshIoUmount(0x300)` a `_vshIoMount(0x300, …)` (řádky 71–84).
3. Spočítá SHA-1 všech 146 souborů v balíčku i v systému a podle výsledku nabídne instalaci, odinstalaci nebo opravu (řádky 181–250).
4. Instalace (řádky 254–379): každý originál zkopíruje vedle sebe jako `<soubor>.bak`, pokud záloha ještě neexistuje, a ověří ji přes SHA-1. Potom originály přepíše soubory z `app0:data/`.
5. Smaže `ur0:shell/db/app.db` (řádek 374). Systém si databázi při startu sestaví znovu, proto se resetuje rozložení bublin.
6. Vždy skončí studeným restartem (řádek 167).
7. Odinstalace (řádky 383–459) vrátí soubory ze záloh `.bak` a znovu smaže `app.db`.

Seznam souborů a jejich SHA-1 je v `src/data.h`. Generuje ho při buildu `extras/scripts/generate_data_h.sh` ze složky `data/`, takže instalátor zkopíruje cokoli, co ve složce je.

Build potřebuje VitaSDK, vitaGL, vitashark, SDL2 a taiHEN. Za běhu vyžaduje `ur0:/data/libshacccg.suprx`.

## Co přepisuje

146 souborů na vs0, seznam je v `docs/vs0-soubory.txt`:

- **111 RCO** s texty rozhraní: shell (`vs0:vsh/`), Nastavení (`NPXS10015`), společné dialogy (`vs0:data/external/cdlg/`), vestavěné aplikace (`vs0:app/NPXS*`).
- **30 `param.sfo`** s názvy vestavěných aplikací pod bublinami.
- **5 LiveArea šablon** `template.xml` (NPXS10001, 10002, 10004, 10015, 10093). Šablona NPXS10002 položku `en-gb` vůbec nemá, angličtina tam používá výchozí položku.

Soubory se nahrazují celé. Proto je balíček svázaný s verzí firmwaru, ze které vznikl: README uvádí 3.60 a 3.65, PS TV a jiné verze autoři netestovali.

## Jazykový slot

Instalátor uživateli říká, že nahradí English (United Kingdom). V datech je ale ukrajinština ve dvou slotech:

| Kde | en-gb (ID 18) | ru (ID 8) |
|---|---|---|
| RCO (111 souborů) | ukrajinsky ve 110 | ukrajinsky ve 110 |
| `param.sfo` (30 souborů) | `TITLE_18` ukrajinsky ve 29, v NPXS10060 pole chybí | `TITLE_08` ukrajinsky ve 30 |
| `template.xml` (5 souborů) | položky `en-gb` ukrajinsky ve 4, v NPXS10002 položka není | položky `ru` ukrajinsky |

- Ve 102 RCO ukazují `en-gb` i `ru` na tentýž blok dat, v 8 se liší jedním až třemi řetězci.
- Výjimka je `vsh/shell/livearea/content_manager.rco`: `en-gb` je tam původní angličtina a `ru` původní ruština.
- Kdo si Vitohlyad nainstaluje, přijde tedy i o ruštinu, aniž mu to instalátor oznámí.

Pro češtinu je en-gb dobrá volba: americká angličtina zůstane k dispozici a hry, které se ptají na jazyk systému, dostanou English (UK) a poběží anglicky.

## Co v repozitáři není

- Žádné zdroje překladu (XML, PO, tabulky). Jsou tam jen hotové binární RCO.
- Žádný skript, který RCO sestavuje. Jak autoři soubory vyrobili, se z repa nedá zjistit.
- Soubor LICENSE. Hlavičky zdrojáků uvádějí licenci MIT, datové soubory jsou ale upravené soubory Sony.

## Slabiny, kterým se chceme vyhnout

- Zapisuje přímo do vs0. Při kopírování nekontroluje návratovou hodnotu `sceIoWrite` ani volné místo, přitom zálohy zabírají na vs0 dalších zhruba 20 MB. Kontrolu SHA-1 po instalaci jen nabízí.
- Nahrazuje celé soubory z jiné verze FW, místo aby upravil soubory z konkrétní konzole.
- V `data/external/cdlg/contacts_near_plugin.rco` má tabulka `en-gb` špatné `origsize` (2 048 místo 2 176 bajtů).
- V `param.sfo` přepsali texty na místě, ale pole `len` nechali na délce původního anglického názvu. Naznačuje to, že systém čte do znaku NUL, při vlastním zápisu ale `len` nastavíme správně.

## Objem textu

Anglická tabulka (`en`) ve 111 RCO, neprázdné řetězce. NS = normostrana, 1 800 znaků.

| Část | Souborů | Řetězců | Slov | NS |
|---|---|---|---|---|
| Shell a společné prvky | 21 | 724 | 6 268 | 21 |
| Nastavení | 20 | 1 019 | 5 474 | 19 |
| Společné dialogy (ukládání, hlášky, přihlášení) | 29 | 807 | 4 743 | 15 |
| Správa herních dat | 4 | 242 | 2 212 | 7 |
| Úvodní nastavení | 2 | 302 | 1 241 | 5 |
| Vestavěné aplikace | 35 | 1 917 | 13 837 | 45 |
| **Celkem** | **111** | **5 011** | **33 775** | **111** |

- Unikátních řetězců je 3 003 (24 622 slov, 82 NS). Zbytek se opakuje mezi soubory.
- Řetězce jsou krátké: medián 19 znaků, 90 % má do 99 znaků, 2 767 řetězců má nejvýš tři slova.
- Nejdelší texty (do 791 znaků) jsou zdravotní upozornění v `NPXS10027/game_manual_plugin.rco`.
- K tomu 30 názvů aplikací (dvě pole v každém `param.sfo`) a několik popisků v šablonách.
- Součet NS po částech dává kvůli zaokrouhlení 112.

Rozpis po souborech vypíše `python3 tools/rco_stats.py <složka> en --files`.

## Česká písmena

V textech Sony (bez přepsaných slotů en-gb a ru) se z českých písmen s diakritikou vyskytují á é í ó ú a jejich velké varianty, a čtyřikrát š ve finštině. Písmena č ď ě ň ř ť ů ý ž nepoužívá žádný z jazyků, takže z dat nejde poznat, jestli je systémový font umí. Polština a turečtina používají jiné znaky ze stejného bloku Unicode, což je nadějné, ale není to důkaz. Ověřit se to dá jen na konzoli.

## Odkazy

- Vitohlyad: https://github.com/v-atamanenko/vitohlyad
- Jazyky systému: https://playstationdev.wiki/psvitadevwiki/Languages
- Formát CXML/RCO: https://www.psdevwiki.com/vita/Resource_Container_CXML_(RCO,_QRC,_Theme_Files,_RAF,_CXML)
- CXML-Decompiler (rozbalení i zabalení RCO): https://gamebrew.org/wiki/CXML_Compiler_Vita, vydání https://silica.codes/Li/cxml-decompiler/releases, novější fork https://github.com/Storm21CH/CXMLDecompiler
- Hromadné rozbalení a zabalení RCO (skript autora nástroje): https://gist.github.com/LiEnby/78387f90e649f9b6e7d8cdd96456aa52
- psp2cxml-tool (XML → cxml/rco/rcs): https://github.com/Princess-of-Sleeping/psp2cxml-tool
- vshPatch (soubory z `ux0:/vshPatch/` místo vs0): https://gamebrew.org/wiki/VshPatch_Vita
- Diskuse o úpravách systémového UI: https://gbatemp.net/threads/vsh-level-modding-of-the-vita-ui.605146/
- Návod na custom firmware: https://vita.hacks.guide/
