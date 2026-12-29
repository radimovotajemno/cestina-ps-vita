<div align="center">

# Čeština pro PS Vita

**Kompletní český překlad systému PlayStation Vita**

LiveArea · Nastavení · systémové dialogy · vestavěné aplikace · názvy pod ikonami

[**⬇ Stáhnout poslední verzi**](../../releases/latest)

<img src="docs/img/livearea.png" width="560" alt="Bublina instalátoru na Vitě: česká vlajka a nápis Čeština pro PS Vita">

| | |
|---|---|
| <img src="docs/img/plocha.png" width="400" alt="Plocha s českými názvy aplikací"> | <img src="docs/img/nastaveni.png" width="400" alt="Nastavení v češtině"> |
| <img src="docs/img/bublina-nastaveni.png" width="400" alt="Bublina Nastavení s odkazem na uživatelskou příručku"> | <img src="docs/img/instalator.png" width="400" alt="Obrazovka instalátoru"> |
| <img src="docs/img/klavesnice.png" width="400" alt="Klávesnice QWERTZ s českými popisky"> | |

</div>

Sony do Vity češtinu nikdy nedala. Tenhle projekt ji doplňuje na konzole s HENkaku: nainstaluješ jednu aplikaci, stiskneš křížek a po restartu je systém česky.

- **Přeložený systém:** 4 420 textů ve 111 systémových souborech, názvy vestavěných aplikací a popisky na klávesnici. Anglicky zůstávají PS Store a další online služby.
- **Nezasahuje do systémového oddílu:** do `vs0:` se nic nezapisuje, překlad jde vypnout i odebrat.
- **Hry zůstávají anglicky:** překlad nahrazuje jazyk *English (United Kingdom)*. Ostatní jazyky systému se nemění.
- **Rozložení ikon zůstane** tak, jak ho máš.

## Na čem je to vyzkoušené

| Konzole | Systém | Stav |
|---|---|---|
| PS Vita 2000 | 3.60 s Ensō | ✅ funguje |
| PS Vita 1000 (OLED) | 3.65 s Ensō | ✅ funguje |
| PS TV | libovolný | ❔ nevyzkoušeno |
| libovolná | 3.68, 3.74 a další | ❔ nevyzkoušeno, část textů může zůstat anglicky |

Na konzoli je vyzkoušená čistá instalace, aktualizace přes starší verzi překladu i odebrání. Máš jiný model nebo verzi systému? Dej prosím vědět v [Issues](../../issues), jak to dopadlo, ať tabulku doplníme.

## Instalace

**Potřebuješ:**

- PS Vitu s [HENkaku](https://henkaku.xyz), ideálně s Ensō. Bez Ensō se překlad načte až po spuštění HENkaku a nemusí se projevit všude.
- [VitaShell](https://github.com/TheOfficialFloW/VitaShell)
- asi 40 MB volného místa na paměťové kartě

**Postup:**

1. Stáhni `cestina-vita.vpk` z [posledního vydání](../../releases/latest) a zkopíruj ho do Vity.
2. Ve VitaShellu soubor otevři a nainstaluj. Na dotaz o rozšířených oprávněních odpověz ano, aplikace je potřebuje ke čtení systémových souborů.
3. Na ploše spusť **Čeština pro PS Vita**, stiskni křížek a potvrď.
4. Na konci křížkem restartuj konzoli.
5. Pokud systém není česky, nastav jazyk na **English (United Kingdom)**.

**Klávesnice QWERTZ:** v Nastavení → Jazyk → Jazyky pro psaní přidej němčinu a při psaní na ni klávesnici přepni. Popisky na ní jsou česky, písmena ě š č ř ž ů ale Vita napsat neumí.

**Aktualizace:** nainstaluj novější VPK a v aplikaci spusť instalaci znovu.

**Odebrání:** v aplikaci stiskni trojúhelník. Pouhé smazání bubliny instalátoru češtinu neodebere.

## Když něco nefunguje

| Problém | Řešení |
|---|---|
| Systém je pořád anglicky | Zkontroluj, že je nastavený jazyk *English (United Kingdom)*, ne *United States*. |
| Konzole nenaběhne | Při zapínání drž **L**, pluginy se přeskočí. Pak ve VitaShellu smaž složku `ux0:vshPatch` a restartuj. Pokud v ní máš i jiné úpravy, smaž jen ty české. |
| Instalace se přerušila | Spusť ji znovu, naváže na předchozí. |
| Názvy pod ikonami jsou anglicky | Systém si obnovil databázi ikon. Spusť instalaci znovu. |
| Datum je ve tvaru „Prosinec 28“ | V Nastavení → Datum a čas zvol formát data **DD/MM/RRRR**. |
| Text je uříznutý nebo nedává smysl | Napiš do [Issues](../../issues), kde to je, nejlépe s fotkou. |

Aktualizace systému od Sony může HENkaku i překlad odstranit, proto ji neinstaluj.

## Jak to funguje

Instalátor přečte systémové soubory přímo z tvé konzole, vymění v nich anglické texty za české a upravené kopie uloží do `ux0:vshPatch`. Plugin [vshPatch](https://github.com/LiEnby/vshPatch) je pak systému podstrčí místo originálů. **V instalátoru nejsou žádné soubory ani texty Sony**, jen český překlad a otisky, podle kterých pozná, co má nahradit.

<details>
<summary><b>Co přesně instalátor na konzoli mění</b></summary>

| Místo | Změna | Záloha |
|---|---|---|
| `ux0:vshPatch/` | přeložené kopie 140 souborů | cizí úpravy na stejném místě se odloží do `ux0:data/psvita-cestina/zaloha/` a při odebrání vrátí |
| `ur0:tai/vshPatch.skprx` | přidaný plugin, pokud v configu ještě není | – |
| `config.txt` pro taiHEN | jeden přidaný řádek s pluginem | `config.txt.cestina.bak` ve stejné složce |
| `ur0:shell/db/app.db` | názvy systémových aplikací a texty v jejich bublinách | `ux0:data/psvita-cestina/app.db.bak` |

Každý zapsaný soubor se zpětně přečte a porovná. Na jiné verzi systému se přeloží jen texty, jejichž originál se nezměnil. Podrobnosti jsou v [docs/instalator.md](docs/instalator.md).

</details>

<details>
<summary><b>Co přeložené není</b></summary>

Písmena s háčky na klávesnici, popisky klávesnic v jiných jazycích než angličtině a němčině, značky a zkratky, japonské texty, skryté ladicí nabídky, uživatelská příručka registrace a správa účtu PSN, platby, PS Store, Facebook, Twitter a názvy aplikací Welcome Park, PS Store, near, PS4 Link a PS3 Remote Play. Texty přidané pluginy (třeba YAMT nebo HENkaku) překlad také nemění. Obsah stahovaný z internetu (PS Store, PSN) překlad neovlivní.

</details>

## Jak pomoct

- **Vyzkoušej to** na jiném modelu nebo verzi systému a napiš, jak to dopadlo.
- **Nahlas chybu v překladu.** Překlad vznikal podle textů, ne podle obrazovek, takže některé slovo může být v daném místě nešikovné. Názvosloví je v [docs/glosar.md](docs/glosar.md).

## Pro vývojáře

<details>
<summary><b>Sestavení instalátoru</b></summary>

Potřebuješ Python 3, [VitaSDK](https://vitasdk.org) s balíčkem `libvita2d` a zdrojáky SQLite (odkaz je v hlavičce `installer/build.py`). Soubory z konzole potřeba nejsou.

```bash
python3 installer/build.py vpk      # build/installer/cestina-vita.vpk
```

</details>

<details>
<summary><b>Úprava překladu a testy</b></summary>

Překlady jsou v `translations/`, jeden JSON na systémový soubor. `cs` je český text, `id` označuje řetězec a `otisk` je kontrolní součet anglického originálu. **Původní texty Sony tu záměrně nejsou.**

Kdo je chce vidět vedle češtiny, stáhne si systémové soubory z vlastní konzole s 3.60 (přes FTP ve VitaShellu, seznam je v [docs/vs0-soubory.txt](docs/vs0-soubory.txt)) do `original/3.60/`. Ta složka i `build/` jsou v `.gitignore`, necommituj je.

```bash
python3 tools/rco_extract.py original/3.60 build/vedle-sebe translations   # originál a překlad vedle sebe
python3 tools/check_translations.py translations original/3.60             # kontrola překladů
```

Testy běží na počítači v simulované konzoli a zkoušejí i výpadek proudu, plnou kartu a poškozené soubory. Potřebují originály, gcc a zdrojáky zlib:

```bash
python3 installer/build.py host
python3 tools/test_installer.py original/3.60 translations build/installer/host.exe build/installer/preklad.bin
```

</details>

| Složka | Obsah |
|---|---|
| [`translations/`](translations) | překlady |
| [`installer/`](installer) | aplikace pro Vitu v C a její testovací prostředí |
| [`tools/`](tools) | skripty v Pythonu pro práci se systémovými soubory |
| [`docs/`](docs) | [formát RCO](docs/format-rco.md), [instalátor](docs/instalator.md), [glosář](docs/glosar.md), [rozbor Vitohlyadu](docs/analyza-vitohlyad.md) |

## Licence

- **Kód** (`installer/`, `tools/`): [MIT](LICENSE)
- **České texty a dokumentace** (`translations/`, `docs/`): [CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0.txt)
- **Plugin vshPatch:** MIT, autor LiEnby, [text licence](installer/plugin/LICENSE.vshPatch)

## Poděkování

- [Vitohlyad](https://github.com/v-atamanenko/vitohlyad), ukrajinská lokalizace Vity, která ukázala, že to jde
- [vshPatch](https://github.com/LiEnby/vshPatch) od LiEnby
- [VitaSDK](https://vitasdk.org), [libvita2d](https://github.com/xerpi/libvita2d), [SQLite](https://sqlite.org) a [zlib](https://zlib.net)

---

<sub>Neoficiální fanouškovský projekt, který není nijak spojený se společností Sony Interactive Entertainment. „PlayStation“, „PS Vita“ a „LiveArea“ jsou její ochranné známky. Úpravy systému děláš na vlastní riziko.</sub>
