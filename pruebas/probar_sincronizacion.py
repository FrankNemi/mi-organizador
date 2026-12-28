"""Simula dos dispositivos (PC y celular) y comprueba que se combinan bien. | Simulate two devices and check merging.
Uso | Usage: python pruebas/probar_sincronizacion.py
"""
import random
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sincronizacion as s  # noqa: E402


def dispositivo():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE metas(id INTEGER PRIMARY KEY, text TEXT, prog INTEGER DEFAULT 0, prio INTEGER DEFAULT 0);
    CREATE TABLE rutinas(id INTEGER PRIMARY KEY, text TEXT, freq TEXT, on_days INTEGER, off_days INTEGER, start TEXT,
        dias TEXT, last TEXT, prev TEXT, streak INTEGER DEFAULT 0, prio INTEGER DEFAULT 0);
    CREATE TABLE todos(id INTEGER PRIMARY KEY, text TEXT, done INTEGER DEFAULT 0, prio INTEGER DEFAULT 0);
    CREATE TABLE eventos(id INTEGER PRIMARY KEY, text TEXT, fecha TEXT, hora TEXT, lugar TEXT, notas TEXT, repite TEXT);""")
    s.preparar(db)
    return db


def hacer(db, sql, *args):
    time.sleep(0.003)  # para que cada cambio tenga una hora distinta | distinct timestamps
    db.execute(sql, args)
    db.commit()


def sincronizar(a, b):
    s.combinar(a, s.exportar(b))
    s.combinar(b, s.exportar(a))


def datos(db):
    return {t: sorted((f["uid"], f.get("text"), f.get("done"), f.get("prio"), f.get("prog")) for f in filas)
            for t, filas in s.exportar(db)["tablas"].items()}


def ver(nombre, condicion):
    print("OK   " if condicion else "FALLA", nombre)
    assert condicion


def uno(db, col="text", t="todos"):
    return [f[0] for f in db.execute(f"SELECT {col} FROM {t} ORDER BY prio")]


pc, cel = dispositivo(), dispositivo()
hacer(pc, "INSERT INTO todos(text, prio) VALUES('lavar', 1)")
hacer(cel, "INSERT INTO todos(text, prio) VALUES('estudiar', 1)")
sincronizar(pc, cel)
ver("lo nuevo de ambos se conserva", sorted(uno(pc)) == ["estudiar", "lavar"] and datos(pc) == datos(cel))
hacer(pc, "UPDATE todos SET done=1 WHERE text='lavar'")
hacer(cel, "UPDATE todos SET text='lavar la ropa' WHERE text='lavar'")
sincronizar(pc, cel)
ver("marcar en uno y editar en otro: quedan las dos cosas",
    cel.execute("SELECT done FROM todos WHERE text='lavar la ropa'").fetchone()[0] == 1 and datos(pc) == datos(cel))
hacer(pc, "DELETE FROM todos WHERE text='estudiar'")
sincronizar(pc, cel)
ver("lo borrado no revive", uno(cel) == ["lavar la ropa"])
hacer(pc, "DELETE FROM todos")
hacer(cel, "UPDATE todos SET text='editado después'")
sincronizar(pc, cel)
ver("editar después de borrar: se conserva", uno(pc) == ["editado después"] and datos(pc) == datos(cel))

hacer(pc, "INSERT INTO todos(text, prio) VALUES('X', 2)")
sincronizar(pc, cel)
hacer(pc, "DELETE FROM todos WHERE text='X'")
hacer(cel, "UPDATE todos SET prio=9 WHERE text='X'")
sincronizar(pc, cel)
ver("reordenar no revive lo borrado", "X" not in uno(pc) and datos(pc) == datos(cel))

random.seed(7)  # prueba con cientos de cambios al azar | hundreds of random changes
for ronda in range(120):
    for db in (pc, cel):
        for _ in range(random.randint(0, 5)):
            ids = [f[0] for f in db.execute("SELECT id FROM todos")]
            op = random.choice(["nuevo", "texto", "hecho", "prio", "borrar"]) if ids else "nuevo"
            if op == "nuevo":
                hacer(db, "INSERT INTO todos(text, prio) VALUES(?, ?)", f"t{random.random()}", random.randint(1, 5))
            elif op == "borrar":
                hacer(db, "DELETE FROM todos WHERE id=?", random.choice(ids))
            else:
                col, valor = {"texto": ("text", f"e{random.random()}"), "hecho": ("done", random.randint(0, 1)),
                              "prio": ("prio", random.randint(1, 8))}[op]
                hacer(db, f"UPDATE todos SET {col}=? WHERE id=?", valor, random.choice(ids))
    sincronizar(pc, cel)
    assert datos(pc) == datos(cel), f"distintos en la ronda {ronda}"
ver("120 rondas al azar: ambos quedan idénticos", True)
antes = datos(pc)
sincronizar(pc, cel)
ver("sincronizar otra vez no cambia nada", datos(pc) == antes == datos(cel))
