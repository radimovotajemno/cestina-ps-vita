"""Čtečka kontejnerů CXML z PS Vity (RCOF = .rco, RCSF = tabulka řetězců uvnitř .rco).

Jen čtení. Formát je popsaný v docs/format-rco.md; vše, co je tady, je ověřené
na 111 RCO souborech (2 220 jazykových tabulek) skriptem tools/selftest.py.

Použití jako knihovna:

    import cxml
    rco = cxml.load("topmenu_plugin.rco")
    for locale_id, element, rcsf in cxml.locales(rco):
        for string_id, text in cxml.strings(rcsf):
            ...
"""
import struct
import zlib

TABLES = ("tree", "idtab", "idhash", "str", "wstr", "hash", "iarr", "farr", "file")

# typy atributů
T_INT, T_FLOAT, T_STRING, T_WSTRING, T_HASH, T_INTARRAY, T_FLOATARRAY, T_FILE = 1, 2, 3, 4, 5, 6, 7, 8
T_ID, T_IDREF, T_IDHASH, T_IDHASHREF = 9, 10, 11, 12


class Cxml:
    def __init__(self, buf):
        self.buf = buf
        self.magic = buf[:4]
        if self.magic not in (b"RCOF", b"RCSF"):
            raise ValueError("neznámý kontejner: %r" % self.magic)
        values = struct.unpack_from("<19I", buf, 4)
        self.version = values[0]
        # (offset, velikost) každé tabulky, v pořadí TABLES
        self.tables = {name: (values[1 + 2 * i], values[2 + 2 * i]) for i, name in enumerate(TABLES)}

    def off(self, name):
        return self.tables[name][0]

    def size(self, name):
        return self.tables[name][1]

    # --- strom -----------------------------------------------------------

    def cstr(self, offset):
        start = self.off("str") + offset
        end = self.buf.index(b"\0", start)
        return self.buf[start:end].decode("utf-8", "replace")

    def element(self, offset):
        base = self.off("tree") + offset
        name, nattr, parent, prev, nxt, first, last = struct.unpack_from("<7i", self.buf, base)
        attrs = {}
        for i in range(nattr):
            aname, atype, a, b = struct.unpack_from("<4i", self.buf, base + 28 + i * 16)
            attrs[self.cstr(aname)] = (atype, a, b)
        return {"off": offset, "name": self.cstr(name), "attrs": attrs,
                "parent": parent, "prev": prev, "next": nxt, "first": first, "last": last}

    def children(self, element):
        child = element["first"]
        while child != -1:
            e = self.element(child)
            yield e
            child = e["next"]

    def walk(self, element=None, depth=0):
        """Projde strom do hloubky, vrací (hloubka, element)."""
        if element is None:
            element = self.element(0)
        yield depth, element
        for child in self.children(element):
            yield from self.walk(child, depth + 1)

    # --- atributy ----------------------------------------------------------

    def attr(self, element, key):
        """Hodnota atributu převedená na Python typ (str / int / float / bytes)."""
        atype, a, b = element["attrs"][key]
        if atype == T_INT:
            return a
        if atype == T_FLOAT:
            return struct.unpack("<f", struct.pack("<i", a))[0]
        if atype == T_STRING:  # offset i délka v bajtech
            start = self.off("str") + a
            return self.buf[start:start + b].decode("utf-8", "replace")
        if atype == T_WSTRING:  # offset v jednotkách UTF-16, délka v BAJTECH
            start = self.off("wstr") + a * 2
            return self.buf[start:start + b].decode("utf-16-le", "replace")
        if atype in (T_ID, T_IDREF):  # položka id tabulky: int32 offset elementu + C řetězec
            start = self.off("idtab") + a + 4
            end = self.buf.index(b"\0", start)
            return self.buf[start:end].decode("utf-8", "replace")
        if atype in (T_IDHASH, T_IDHASHREF):  # položka: int32 offset elementu + uint32 hash
            return "%08x" % struct.unpack_from("<I", self.buf, self.off("idhash") + a + 4)[0]
        if atype == T_FILE:  # offset a velikost v tabulce souborů
            start = self.off("file") + a
            return self.buf[start:start + b]
        return (atype, a, b)  # hash, pole intů a floatů: zatím nerozbalujeme

    def raw_attr(self, element, key):
        """(typ, a, b) přesně tak, jak je v souboru."""
        return element["attrs"][key]


def load(path):
    with open(path, "rb") as f:
        return Cxml(f.read())


def locales(rco):
    """Pro každou jazykovou tabulku v RCO vrátí (id jazyka, element <locale>, rozbalený RCSF)."""
    for _, element in rco.walk():
        if element["name"] != "locale":
            continue
        data = rco.attr(element, "src")
        if "compress" in element["attrs"] and rco.attr(element, "compress") == "on":
            data = zlib.decompress(data)
        yield rco.attr(element, "id"), element, Cxml(data)


def strings(rcsf):
    """Seznam (id jako 8 hex znaků, text) v pořadí, v jakém jsou ve stromu."""
    out = []
    for _, element in rcsf.walk():
        if element["name"] == "string":
            out.append((rcsf.attr(element, "id"), rcsf.attr(element, "src")))
    return out


def locale_strings(path):
    """Slovník {id jazyka: [(id řetězce, text), ...]} pro jeden RCO soubor."""
    return {lid: strings(rcsf) for lid, _, rcsf in locales(load(path))}
