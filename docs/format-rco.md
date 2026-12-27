# Formát RCO a tabulek řetězců

Všechno v oddílech „Ověřeno“ platí pro 111 RCO souborů z Vitohlyadu (2 220 jazykových tabulek, 101 080 řetězců) a kontroluje to `tools/selftest.py`. Soubory pocházejí z FW 3.60/3.65, na jiné verzi je potřeba selftest pustit znovu. Zápis je vyzkoušený na konzoli s FW 3.60.

## Ověřeno: kontejner CXML

RCO soubor i tabulka řetězců uvnitř něj používají stejný kontejner. Liší se jen značkou: `RCOF` pro RCO, `RCSF` pro tabulku řetězců. Čísla jsou little-endian.

| Offset | Velikost | Obsah |
|---|---|---|
| 0 | 4 | značka `RCOF` nebo `RCSF` |
| 4 | 4 | verze, vždy `0x110` |
| 8 | 72 | devět dvojic (offset, velikost) po 4 bajtech |

Dvojice popisují tabulky v tomto pořadí a ve stejném pořadí tabulky leží v souboru:

| Název v nástrojích | Obsah |
|---|---|
| `tree` | strom elementů |
| `idtab` | textová ID |
| `idhash` | číselná ID (hash) |
| `str` | názvy elementů a atributů, řetězce UTF-8 |
| `wstr` | řetězce UTF-16 |
| `hash`, `iarr`, `farr` | hashe, pole celých čísel, pole floatů |
| `file` | vložené soubory |

- Hlavička má 80 bajtů, první tabulka začíná na offsetu 80.
- Každá tabulka začíná na násobku 16, výplň před ní je menší než 16 bajtů.
- Offsety v atributech jsou relativní k začátku příslušné tabulky.

### Element stromu

Sedm hodnot `int32`: název (offset do `str`), počet atributů, rodič, předchozí sourozenec, další sourozenec, první potomek, poslední potomek. Odkazy jsou offsety do `tree`, hodnota −1 znamená „žádný“. Za nimi následují atributy po 16 bajtech: název (offset do `str`), typ, hodnota `a`, hodnota `b`.

| Typ | Význam | `a` | `b` |
|---|---|---|---|
| 1 | celé číslo | hodnota | – |
| 2 | float | bity floatu | – |
| 3 | řetězec UTF-8 | offset do `str` v bajtech | délka v bajtech |
| 4 | řetězec UTF-16 | offset do `wstr` **v jednotkách UTF-16** | délka **v bajtech** |
| 5 | hash (význam převzatý, neověřený) | offset do `hash` | – |
| 6 | pole celých čísel (neověřeno) | offset do `iarr` | počet |
| 7 | pole floatů (neověřeno) | offset do `farr` | počet |
| 8 | vložený soubor | offset do `file` | velikost v bajtech |
| 9, 10 | textové ID a odkaz na něj | offset do `idtab` | – |
| 11, 12 | číselné ID a odkaz na něj | offset do `idhash` | – |

Typy 5, 6 a 7 nástroje nerozbalují a jejich význam je převzatý z veřejného popisu formátu, pro překlad nejsou potřeba. Typ 4 se vyskytuje jen v tabulkách řetězců, typ 10 se v datech nevyskytuje vůbec. Položka `idtab` je `int32` (offset elementu, který ID nese) a za ním řetězec ukončený nulou. Položka `idhash` má 8 bajtů: `int32` offset elementu a `uint32` hash. Zpětné odkazy na element sedí u všech 2 220 jazyků i 101 080 řetězců.

## Ověřeno: jazykové tabulky v RCO

```
<resource>
  <stringtable>
    <locale id="ja"    src=<soubor> compress="on" origsize=6478>
    <locale id="en"    …>
    …
    <locale id="en-gb" …>
```

- Každý RCO má 20 elementů `<locale>` s ID `ja en fr es de it nl pt ru ko zh-t zh-s fi sv da no pl pt-br en-gb tr`.
- Pořadí elementů se mezi soubory liší (v datech je 21 různých pořadí). Jazyk hledej podle `id`, nikdy podle pozice.
- `src` ukazuje do tabulky `file`. Data jsou zlib s hlavičkou `78 da` (nejvyšší komprese). Vložené soubory začínají na násobku 16.
- `origsize` je přesná velikost po rozbalení. Jediná výjimka v datech je chyba Vitohlyadu v `contacts_near_plugin.rco`.
- **Víc jazyků může sdílet jeden blok dat.** U Vitohlyadu ukazují `en-gb` a `ru` na stejný blok ve 102 souborech. V originálech Sony může stejně tak `en-gb` sdílet blok s `en`. Blok tedy nikdy nepřepisuj na místě, dokud nevíš, že ho nepoužívá jiný jazyk.

## Ověřeno: tabulka řetězců (RCSF)

```
<stringset>
  <string src=<UTF-16> id=<hash>>
  …
```

- Kořen je `<stringset>`, potomci jsou jen `<string>` s atributy `src` (typ 4) a `id` (typ 11).
- Používají se jen tabulky `tree`, `idhash`, `str` a `wstr`. Ostatní mají nulovou velikost.
- Tabulka `str` je vždy `stringset\0string\0src\0id\0` (24 bajtů).
- **Offset řetězce je v jednotkách UTF-16, délka v bajtech** a nezahrnuje ukončovací nulu. Za každým řetězcem je jeden znak NUL (2 bajty).
- Řetězce leží těsně za sebou: další začíná na `offset + délka/2 + 1`. První začíná na nule.
- Stejné texty se ukládají jednou. Na 101 080 elementů připadá 99 447 různých řetězců.
- Velikost `wstr` je přesně součet `délka + 2` přes různé řetězce.
- Hash v atributu `id` je pro stejný řetězec ve všech jazycích stejný a v rámci tabulky se neopakuje. Slouží jako klíč překladu. Ve 109 souborech ze 111 mají všechny jazyky stejnou množinu ID. Ve zbylých dvou (`photocam_plugin.rco`, `system_update_plugin.rco`) se o jedno ID liší jen tabulky `en-gb` a `ru`, které upravil Vitohlyad.
- U 53 tabulek (hlavně `ja`, `ko`, `zh-t`, `zh-s`) leží za poslední tabulkou zbytek zdrojového XML, který tam nechal kompilátor Sony. `origsize` ho zahrnuje.

## Neověřeno

- Jak se počítá hash ID. Pro překlad to není potřeba, ID jen přebíráme.
- Jestli systém kontroluje ještě něco kromě struktury (například celkovou velikost nebo pořadí bloků). V hlavičce žádný kontrolní součet není.
- Jestli se soubory z jiných verzí FW (hlavně 3.74) drží stejných pravidel.
- Jak se systém chová k řetězcům delším než originál (přetečení v UI).

## Zápis (`tools/rco_inject.py`)

Implementováno podle postupu níže, blok se přidává na konec. Testy prošly na 111 RCO z FW 3.60 i na datech Vitohlyadu.

1. **Nová tabulka řetězců.** Strom, `idhash` a `str` zůstanou beze změny. Z překladů sestav novou `wstr` (UTF-16LE, NUL za každým, stejné texty jednou, pořadí podle prvního výskytu ve stromu). U každého `<string>` přepiš `src` na nový offset a délku. Přepočítej offsety tabulek za `wstr` v hlavičce a dodrž zarovnání na 16.
2. **Komprese.** zlib úroveň 9.
3. **Vložení do RCO.** Nejjednodušší a nejbezpečnější je přidat nový blok na konec tabulky `file` (zarovnaný na 16), zvětšit velikost `file` v hlavičce a v elementu `<locale id="en-gb">` přepsat `src` a `origsize`. Starý blok zůstane v souboru jako mrtvá data. Úspornější varianta blok nahradí a posune offsety všech atributů typu 8 za ním, ale jen pokud starý blok nesdílí jiný jazyk.
4. **Řetězec bez překladu** dostane původní text z `en-gb`.

### Testy (`tools/test_inject.py` a `tools/selftest.py`)

- Sestavení tabulky z nezměněných textů dá bajt po bajtu původní RCSF (u tabulek bez zbytku XML na konci).
- Po vložení se všech 19 ostatních jazyků rozbalí na stejné bajty jako předtím.
- Všechny ostatní vložené soubory (textury, zvuky, layouty) jsou beze změny.
- `tools/selftest.py` na výsledku projde.
- Zpětné přečtení `en-gb` vrátí přesně vložené texty, včetně `\n` a zástupných znaků jako `%1`.
