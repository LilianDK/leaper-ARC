"""Beteiligungen: Mutter hält Anteile an Tochter."""
from storage import partners
from storage.base import Invalid, transaction


def list_all(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT parent, child, percent FROM shares ORDER BY parent, child")]


def _owns(con, parent: int, child: int) -> bool:
    """Hält parent direkt oder über mehrere Ebenen Anteile an child?"""
    return con.execute("""
        WITH RECURSIVE below(id) AS (SELECT child FROM shares WHERE parent = ?
                                     UNION SELECT s.child FROM shares s JOIN below b ON s.parent = b.id)
        SELECT 1 FROM below WHERE id = ?""", (parent, child)).fetchone() is not None


def save(parent: int, child: int, percent: float | None) -> list[dict]:
    """Beteiligung anlegen oder den Anteil ändern. percent = None: Anteil unbekannt."""
    if parent == child:
        raise Invalid("Ein Geschäftspartner kann nicht seine eigene Tochter sein.")
    with transaction() as con:
        partners.get(con, parent), partners.get(con, child)
        if _owns(con, child, parent):
            raise Invalid("Das ergäbe einen Kreis: Die Tochter ist bereits direkt oder indirekt Mutter.")
        others = con.execute("SELECT COALESCE(SUM(percent), 0) FROM shares WHERE child = ? AND parent != ?",
                             (child, parent)).fetchone()[0]
        if round(others + (percent or 0), 4) > 100:
            free = f"{round(100 - others, 4):g}".replace(".", ",")
            raise Invalid(f"Zusammen wären das mehr als 100 %. Frei sind noch {free} %.")
        con.execute("INSERT INTO shares VALUES (?, ?, ?) ON CONFLICT (parent, child) DO UPDATE SET percent = excluded.percent",
                    (parent, child, percent))
        return list_all(con)


def delete(parent: int, child: int) -> list[dict]:
    with transaction() as con:
        con.execute("DELETE FROM shares WHERE parent = ? AND child = ?", (parent, child))
        return list_all(con)
