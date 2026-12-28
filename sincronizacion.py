"""Combina los datos de dos dispositivos sin perder cambios. | Merge data from two devices without losing changes.

Cada elemento tiene | Every item has:
  uid    identificador único, igual en todos los dispositivos | unique id, same on every device
  mod    cuándo cambió el contenido (milisegundos)            | when the content changed (ms)
  mod_e  cuándo cambió el estado (hecho / sin hacer)          | when the state changed (done / not done)
  mod_p  cuándo cambió la prioridad                           | when the priority changed
La tabla 'borrados' recuerda lo eliminado, para que no "reviva".
Table 'borrados' remembers deletions so items do not come back.
"""
import datetime as dt
import json

# Columnas de cada tabla, agrupadas por la fecha que las controla | columns grouped by their timestamp
GRUPOS = {
    "metas": {"mod": ("text", "prog"), "mod_p": ("prio",)},
    "rutinas": {"mod": ("text", "freq", "on_days", "off_days", "start", "dias"),
                "mod_e": ("last", "prev", "streak"), "mod_p": ("prio",)},
    "todos": {"mod": ("text",), "mod_e": ("done",), "mod_p": ("prio",)},
    "eventos": {"mod": ("text", "fecha", "hora", "lugar", "notas", "repite")},
}
MARCAS = ("mod", "mod_e", "mod_p")
AHORA = "CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)"  # hora actual en ms | current time in ms
ACTIVO = "(SELECT aplicando FROM sinc) = 0"  # los disparadores se apagan al combinar | triggers off while merging


def preparar(db):
    """Agrega columnas y 'disparadores' (triggers): anotan cada cambio solos, sin tocar el resto del programa.
    Add columns and triggers that record every change automatically."""
    db.execute("CREATE TABLE IF NOT EXISTS borrados(uid TEXT PRIMARY KEY, tabla TEXT, mod INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS sinc(aplicando INTEGER)")
    db.execute("DELETE FROM sinc")
    db.execute("INSERT INTO sinc VALUES(0)")
    for t, grupos in GRUPOS.items():
        hay = [c[1] for c in db.execute(f"PRAGMA table_info({t})")]
        for c, tipo in (("uid", "TEXT"), ("mod", "INTEGER DEFAULT 0"), ("mod_e", "INTEGER DEFAULT 0"), ("mod_p", "INTEGER DEFAULT 0")):
            if c not in hay:
                db.execute(f"ALTER TABLE {t} ADD COLUMN {c} {tipo}")
        db.execute(f"UPDATE {t} SET uid=lower(hex(randomblob(16))), mod={AHORA}, mod_e={AHORA}, mod_p={AHORA} WHERE uid IS NULL")
        db.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {t}_uid ON {t}(uid)")
        db.execute(f"DROP TRIGGER IF EXISTS {t}_nuevo")
        db.execute(f"""CREATE TRIGGER {t}_nuevo AFTER INSERT ON {t} WHEN NEW.uid IS NULL AND {ACTIVO} BEGIN
            UPDATE {t} SET uid=lower(hex(randomblob(16))), mod={AHORA}, mod_e={AHORA}, mod_p={AHORA} WHERE id=NEW.id; END""")
        for marca, cols in grupos.items():
            cambio = " OR ".join(f"OLD.{c} IS NOT NEW.{c}" for c in cols)  # solo si de verdad cambió | real changes only
            db.execute(f"DROP TRIGGER IF EXISTS {t}_{marca}")
            db.execute(f"""CREATE TRIGGER {t}_{marca} AFTER UPDATE OF {','.join(cols)} ON {t} WHEN ({cambio}) AND {ACTIVO} BEGIN
                UPDATE {t} SET {marca}={AHORA} WHERE id=NEW.id; END""")
        db.execute(f"DROP TRIGGER IF EXISTS {t}_borrar")
        db.execute(f"""CREATE TRIGGER {t}_borrar AFTER DELETE ON {t} WHEN OLD.uid IS NOT NULL AND {ACTIVO} BEGIN
            INSERT OR REPLACE INTO borrados VALUES(OLD.uid, '{t}', {AHORA}); END""")


def marcar_todo(db):
    """Tras restaurar un respaldo, lo restaurado cuenta como lo más nuevo. | Restored data counts as newest."""
    for t in GRUPOS:
        db.execute(f"UPDATE {t} SET mod={AHORA}, mod_e={AHORA}, mod_p={AHORA}")
        db.execute(f"DELETE FROM borrados WHERE uid IN (SELECT uid FROM {t})")


def _filas(db, sql, args=()):
    cur = db.execute(sql, args)
    nombres = [c[0] for c in cur.description]
    return [dict(zip(nombres, f)) for f in cur.fetchall()]


def exportar(db):
    """Todo lo necesario para enviarlo a otro dispositivo. | Everything needed by another device."""
    tablas = {t: [{k: v for k, v in f.items() if k != "id"} for f in _filas(db, f"SELECT * FROM {t}")] for t in GRUPOS}
    return {"v": 1, "tablas": tablas, "borrados": _filas(db, "SELECT * FROM borrados")}


def _valida(t, f):
    if not isinstance(f, dict) or not f.get("uid") or not isinstance(f.get("text"), str):
        return False
    if t == "eventos":
        try:
            dt.date.fromisoformat(f.get("fecha") or "")
        except (ValueError, TypeError):
            return False
    return True


def combinar(db, remoto):
    """Une lo que llega de otro dispositivo. En cada grupo gana el cambio más reciente.
    Merge remote data. Within each group, the latest change wins."""
    try:
        db.execute("UPDATE sinc SET aplicando=1")
        # Un reloj adelantado no debe ganar para siempre: ninguna fecha puede estar en el futuro
        # A clock set ahead must not win forever: no timestamp may be in the future
        ahora = db.execute(f"SELECT {AHORA}").fetchone()[0]
        tope = ahora + 5 * 60 * 1000  # se toleran 5 minutos de diferencia | 5 minutes of drift are tolerated
        corregir = lambda v: ahora if v > tope else v
        db.execute("UPDATE borrados SET mod=? WHERE mod>?", (ahora, tope))
        for t in GRUPOS:
            for m in MARCAS:
                db.execute(f"UPDATE {t} SET {m}=? WHERE {m}>?", (ahora, tope))
        for b in remoto.get("borrados", []):
            if b.get("tabla") in GRUPOS:
                db.execute("INSERT INTO borrados VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET mod=MAX(mod, excluded.mod)",
                           (b["uid"], b["tabla"], corregir(int(b["mod"]))))
        for t, grupos in GRUPOS.items():
            columnas = ["uid", *MARCAS, *(c for cols in grupos.values() for c in cols)]
            locales = {f["uid"]: f for f in _filas(db, f"SELECT * FROM {t}")}
            for f in remoto.get("tablas", {}).get(t, []):
                if not _valida(t, f):
                    continue
                f = {**f, **{m: corregir(f.get(m) or 0) for m in MARCAS}}
                mio = locales.get(f["uid"])
                if mio is None:  # elemento nuevo para este dispositivo | new item for this device
                    cols = [c for c in columnas if c in f]
                    db.execute(f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [f[c] for c in cols])
                    continue
                for marca, cols in grupos.items():
                    suyo = (f.get(marca) or 0, json.dumps([f.get(c) for c in cols]))  # el texto desempata | tie-breaker
                    if suyo > (mio[marca] or 0, json.dumps([mio[c] for c in cols])):
                        db.execute(f"UPDATE {t} SET {marca}=?, {','.join(c + '=?' for c in cols)} WHERE uid=?",
                                   [f.get(marca) or 0, *(f.get(c) for c in cols), f["uid"]])
            # Borrar gana, salvo que el elemento se haya cambiado después | deletion wins unless edited later
            db.execute(f"DELETE FROM {t} WHERE uid IN (SELECT b.uid FROM borrados b WHERE b.uid={t}.uid "
                       f"AND b.mod >= MAX({t}.mod, {t}.mod_e))")  # reordenar no revive nada | reordering revives nothing
            db.execute(f"DELETE FROM borrados WHERE uid IN (SELECT uid FROM {t})")
            if "mod_p" in grupos:  # posiciones 1, 2, 3... iguales en ambos | same numbering on both devices
                orden = db.execute(f"SELECT uid, prio FROM {t} ORDER BY prio, mod_p DESC, uid").fetchall()
                if any(f[1] != n + 1 for n, f in enumerate(orden)):
                    # Este orden nuevo es el más reciente, para que el otro dispositivo adopte el mismo
                    # This new order becomes the newest, so the other device adopts it too
                    marca = db.execute(f"SELECT MAX(mod_p) + 1 FROM {t}").fetchone()[0]
                    db.executemany(f"UPDATE {t} SET prio=?, mod_p=? WHERE uid=?", [(n + 1, marca, f[0]) for n, f in enumerate(orden)])
        db.execute("UPDATE sinc SET aplicando=0")
        db.commit()
    except Exception:
        db.rollback()  # si algo falla no se cambia nada | on failure nothing changes
        raise
