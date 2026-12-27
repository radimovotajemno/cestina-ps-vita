# Instalátor

Aplikace pro Vitu (`installer/`), title ID `VCZE00001`. Stav k 2026-12-27: testy na PC prošly. Na konzoli (Vita 2000, FW 3.60) proběhla instalace přes starší překlad, všech 141 souborů, databáze i config zkontrolované stažením zpět. Čistá instalace a odebrání na konzoli vyzkoušené nejsou.

## Proč vshPatch, a ne vs0

Vitohlyad přepisuje přímo `vs0:`. Tady je zvolená bezpečnější cesta: `ux0:vshPatch` je na konzoli vyzkoušený, dá se vypnout podržením L a nepotřebuje přimountovat `vs0:` pro zápis. Kód je vlastní, ne fork.

## Části

- `src/core.c`: úpravy RCO, `param.sfo`, `template.xml` a `config.txt` v paměti. Dělá totéž co `tools/rco_inject.py` a `tools/names_inject.py`.
- `src/appdb.c`: názvy v `app.db`. SQLite pracuje jen v paměti, soubor se čte a zapisuje vcelku.
- `src/install.c`: postup instalace a odebrání nad rozhraním `src/io.h`.
- `src/io_vita.c`, `src/main.c`: soubory a obrazovky na Vitě.
- `test/`: totéž rozhraní nad složkou na PC. Napodobuje i běžící vshPatch, výpadek proudu a plnou kartu a hlídá, že se nikdy nezapisuje do `vs0:`.
- `tools/build_pack.py`: vyrobí `preklad.bin`. Formát je popsaný v hlavičce skriptu.

## Na co si dát pozor

- **Běžící vshPatch podstrkuje přeložené soubory i při čtení z `vs0:`.** Proto se soubor v `ux0:vshPatch` před čtením originálu přejmenuje na `.cztmp`. Po přerušení se z něj při dalším spuštění obnoví.
- **Text se přeloží, jen když sedí otisk (FNV-1a) anglického originálu.** Tím je ošetřený jiný firmware i už přeložený vstup.
- **`config.txt` se vyměňuje přes druhý soubor**, takže po výpadku zůstane celý. `ux0:tai/config.txt` má přednost před `ur0:`.
- **`app.db` se přepisuje na místě**, protože ji má otevřenou shell. Výpadek přesně v tu chvíli by ji poškodil a systém by si ji sestavil znovu s výchozím rozložením ikon. Záloha je v `ux0:data/psvita-cestina/app.db.bak`.
- Plugin se zapíná až po přeložení souborů, a jen když se jich povedla aspoň polovina.

## Neověřeno na konzoli

- První instalace na konzoli bez pluginu (úprava `config.txt`, přidání `vshPatch.skprx`).
- Přepis `app.db` instalátorem. Při testu už názvy české byly, takže nebylo co měnit.
- Odebrání.

Ověřeno na konzoli: čtení originálů z `vs0:` i při běžícím vshPatch, výměna souborů v `ux0:vshPatch`. Aplikace se spustí a kreslí česká písmena. Bere latinkové systémové písmo, protože výchozí je japonské a místo háčků a čárek dává `_`.

Název musí být v `param.sfo` v UTF-8, proto ho zapisuje `installer/build.py` sám.

Ikonu a obrázky LiveArea kreslí `installer/art.py`. Tlačítko spuštění leží uprostřed pozadí, text proto patří k okrajům.
