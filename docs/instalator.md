# Instalátor

Aplikace pro Vitu (`installer/`), title ID `VCZE00001`. Stav k 2026-12-27: testy na PC prošly. Na konzoli (Vita 2000, FW 3.60) proběhla instalace přes starší překlad, všech 141 souborů, databáze i config zkontrolované stažením zpět. Čistá instalace i odebrání jsou na konzoli taky vyzkoušené.

Verze 1.0 je od 2026-12-28 vyzkoušená i na Vitě 1000 s FW 3.65 (Ensō): 140 souborů, 4 477 textů, nic nezůstalo anglicky. Od 3.60 se tam liší jen 3 soubory (`NPXS10013/resource/remoteplay_plugin.rco`, `NPXS10013/second_screen.rco`, `companion_dialog_plugin.rco`), a to mimo texty. Verze 1.1 je na téže konzoli vyzkoušená 2026-12-28 (aktualizace z 1.0, bubliny v databázi česky). Vlajka v záhlaví, úvodní stránka a skutečná verze systému jsou ověřené 2026-12-29. Odebrání ve verzi 1.1 (vrácení angličtiny do bublin) prošlo jen testy na PC.

## Proč vshPatch, a ne vs0

Vitohlyad přepisuje přímo `vs0:`. Tady je zvolená bezpečnější cesta: `ux0:vshPatch` je na konzoli vyzkoušený, dá se vypnout podržením L a nepotřebuje přimountovat `vs0:` pro zápis. Kód je vlastní, ne fork.

## Části

- `src/core.c`: úpravy RCO, `param.sfo`, `template.xml` a `config.txt` v paměti. Dělá totéž co `tools/rco_inject.py` a `tools/names_inject.py`.
- `src/appdb.c`: názvy v `app.db` a texty bublin v `tbl_livearea_frame`. SQLite pracuje jen v paměti, soubor se čte a zapisuje vcelku.
- `src/install.c`: postup instalace a odebrání nad rozhraním `src/io.h`.
- `src/io_vita.c`, `src/main.c`: soubory a obrazovky na Vitě.
- `test/`: totéž rozhraní nad složkou na PC. Napodobuje i běžící vshPatch, výpadek proudu a plnou kartu a hlídá, že se nikdy nezapisuje do `vs0:`.
- `tools/build_pack.py`: vyrobí `preklad.bin`. Formát je popsaný v hlavičce skriptu.

## Na co si dát pozor

- **Aplikace čtou společné texty mimo vshPatch.** „Zrušit“, „Odstranit“, „Čekejte prosím…“ a další jsou v `common_resource.rco`. Shell vidí přeloženou verzi, ale Nastavení čte originál, i když jeho vlastní soubory vshPatch podstrčí (ověřeno 2026-12-29 na Vitě 1000 zkušební značkou v tabulkách `en` a `en-gb`; proč, nevíme). Text ve vlastní tabulce aplikace má přednost, proto `add_common()` doplní chybějící společné texty do všech RCO mimo `vsh/shell/`.
- **Běžící vshPatch podstrkuje přeložené soubory i při čtení z `vs0:`.** Proto se soubor v `ux0:vshPatch` před čtením originálu přejmenuje na `.cztmp`. Po přerušení se z něj při dalším spuštění obnoví.
- **Text se přeloží, jen když sedí otisk (FNV-1a) anglického originálu.** Tím je ošetřený jiný firmware i už přeložený vstup.
- **`config.txt` se vyměňuje přes druhý soubor**, takže po výpadku zůstane celý. `ux0:tai/config.txt` má přednost před `ur0:`.
- **`app.db` se přepisuje na místě**, protože ji má otevřenou shell. Výpadek přesně v tu chvíli by ji poškodil a systém by si ji sestavil znovu s výchozím rozložením ikon. Záloha je v `ux0:data/psvita-cestina/app.db.bak`.
- **Texty v bublinách si shell ukládá do `app.db`** (`tbl_livearea_frame.item0_xml` až `item9_xml`, s entitami jako `&apos;`) a `template.xml` znovu čte jen občas, kdy přesně, nevíme. Verze 1.0 je neměnila, a tak v Nastavení zůstalo „User's Guide“. Od 1.1 je instalátor přepisuje a při odebrání vrací.
- **`vita2d_load_PNG_file` na konzoli spadlo** (2026-12-29, Vita 1000): libpng ohlásila chybu a úklid ve vita2d pak uvolnil neplatnou adresu. Vlajka v záhlaví je proto uložená jako hotové pixely v `flag.rgba`.
- **HENkaku umí předstírat jinou verzi systému** a `sceKernelGetSystemSwVersion` pak vrací třeba 3.74 místo 3.65. Skutečná verze se proto čte z hlavičky SELF modulu `vs0:sys/external/libpgf.suprx` (ověřeno na souborech z FW 3.65).
- **Popisky kláves jsou obrázky** v `vsh/shell/ime_plugin.rco`. Vyměňuje se 10 kusů (angličtina a němčina) z `translations/klavesnice.json`, každý jen když sedí otisk původního obrázku. Kreslí je `tools/key_labels.py`, formát GIM je v `tools/rco_textures.py`. „Mezerník“ a „Hledat“ jsou ověřené na Vitě 1000 (1.2, 2026-12-29), „Přejít“, „Odeslat“ a „Nový řádek“ jen testy na PC.
- Plugin se zapíná až po přeložení souborů, a jen když se jich povedla aspoň polovina.

## Neověřeno na konzoli

- PS TV a jiné verze systému než 3.60 a 3.65.

Ověřeno na konzoli: čtení originálů z `vs0:` i při běžícím vshPatch, výměna souborů v `ux0:vshPatch`. Aplikace se spustí a kreslí česká písmena. Bere latinkové systémové písmo, protože výchozí je japonské a místo háčků a čárek dává `_`.

Název musí být v `param.sfo` v UTF-8, proto ho zapisuje `installer/build.py` sám.

Ikonu a obrázky LiveArea kreslí `installer/art.py`. Tlačítko spuštění leží uprostřed pozadí, text proto patří k okrajům.
