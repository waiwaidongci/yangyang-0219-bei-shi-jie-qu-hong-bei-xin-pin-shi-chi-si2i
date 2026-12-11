"""Use the actual cooling and withdrawal ledger when serving trial products."""
from domain.fields import number, one, rows, text, token
from runtime.errors import BusinessError


def fetch(conn,tray):
    return one(conn,"SELECT * FROM trays WHERE tray=?",(tray,),"Unknown tray")


def active(conn,row,at):
    if row["status"]=="withdrawn":
        raise BusinessError("Tray was withdrawn",code="withdrawn_tray")
    if not row["starts_at"]<=at<row["use_by"]:
        raise BusinessError("Tray is outside the tasting window",code="tray_unavailable")
    return row


def load(conn,body,role):
    key=token(body,"tray")
    store=token(body,"store")
    sku=token(body,"sku")
    category=token(body,"category")
    capacity=number(body,"units",minimum=1,maximum=200)
    bake=number(body,"baked_at")
    opens=number(body,"start",minimum=bake)
    end=number(body,"use_by",minimum=opens+1,maximum=bake+300)
    state=token(body,"status")
    if state not in {"sample","regular"}:
        raise BusinessError("New trays must be sample or regular",400,code="unknown_tray_kind")
    conn.execute(
        """INSERT INTO trays(tray,store,sku,category,baked_at,starts_at,use_by,available_units,status)
           VALUES(?,?,?,?,?,?,?,?,?)""",(key,store,sku,category,bake,opens,end,capacity,state),
    )
    conn.execute("INSERT INTO tray_history VALUES(?,1,?,'received',NULL,?,?)",(key,bake,end,state))
    return {"tray":key,"revision":1,"units":capacity}


def checked_edit(conn,body):
    key=token(body,"tray")
    row=fetch(conn,key)
    if row["status"]=="withdrawn":
        raise BusinessError("Cannot amend withdrawn tray",code="withdrawn_tray")
    if number(body,"expected",minimum=1)!=row["revision"]:
        raise BusinessError("The tray record was changed",code="tray_revision_changed")
    previous=one(conn,"SELECT at FROM tray_history WHERE tray=? AND revision=?",
                 (key,row["revision"]),"Missing tray history")
    at=number(body,"at",minimum=previous["at"])
    return row,at,text(body,"reason")


def change(conn,row,at,reason,end,state):
    revision=row["revision"]+1
    conn.execute("UPDATE trays SET revision=?,status=?,use_by=? WHERE tray=?",(revision,state,end,row["tray"]))
    conn.execute("INSERT INTO tray_history VALUES(?,?,?,?,?,?,?)",
                 (row["tray"],revision,at,reason,row["use_by"],end,state))
    return {"tray":row["tray"],"revision":revision,"status":state,"use_by":end}


def withdraw(conn,body,role):
    row,at,reason=checked_edit(conn,body)
    return change(conn,row,at,reason,row["use_by"],"withdrawn")


def extend(conn,body,role):
    row,at,reason=checked_edit(conn,body)
    active(conn,row,at)
    end=number(body,"use_by",minimum=row["use_by"]+1,maximum=row["baked_at"]+300)
    return change(conn,row,at,reason,end,row["status"])


def inspect(conn,body,role):
    key=token(body,"tray")
    return {"tray":dict(fetch(conn,key)),
            "history":rows(conn,"SELECT * FROM tray_history WHERE tray=? ORDER BY revision",key)}


def display(conn,body,role):
    store=token(body,"store")
    now=number(body,"at")
    items=rows(conn,"SELECT * FROM visible_trays WHERE store=? AND starts_at<=? AND use_by>? ORDER BY use_by,tray",store,now,now)
    return {"store":store,"trays":items,"units":sum(entry["available_units"] for entry in items)}


def ledger(conn,body,role):
    store=token(body,"store")
    start=number(body,"from")
    end=number(body,"to",minimum=start+1)
    history=rows(conn,
        """SELECT h.tray,h.revision,h.at,h.reason,h.status,t.sku
           FROM tray_history h JOIN trays t USING(tray)
           WHERE t.store=? AND h.at>=? AND h.at<? ORDER BY h.at,h.tray,h.revision""",store,start,end)
    counts={}
    for record in history:
        counts[record["status"]]=counts.get(record["status"],0)+1
    return {"store":store,"changes":history,"counts":counts,"until":end}


def expiring_units(conn,body,role):
    store=token(body,"store")
    start=number(body,"from")
    end=number(body,"to",minimum=start+1)
    items=rows(
        conn,
        """SELECT tray,sku,status,use_by,available_units FROM visible_trays
           WHERE store=? AND starts_at<=? AND use_by>? AND use_by<=?
           ORDER BY use_by,tray""",store,start,start,end,
    )
    return {"store":store,"until":end,"trays":items,
            "sample_units":sum(row["available_units"] for row in items if row["status"]=="sample"),
            "regular_units":sum(row["available_units"] for row in items if row["status"]=="regular")}
