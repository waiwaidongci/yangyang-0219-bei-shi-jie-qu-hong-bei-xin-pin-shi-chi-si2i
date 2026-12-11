"""Allocate one stock unit and one day slot atomically, then stand by the recorded receipt."""
from domain import campaigns, recommendations, tastes, trays
from domain.fields import number, one, rows, token
from runtime.errors import BusinessError


def fetch(conn,key):
    return one(conn,"SELECT * FROM vouchers WHERE voucher=?",(key,),"No voucher with that identifier")


def inspect(conn,body,role):
    key=token(body,"voucher")
    order=fetch(conn,key)
    check=conn.execute("SELECT * FROM voucher_checks WHERE voucher=?",(key,)).fetchone()
    return {**dict(order),"check":dict(check) if check else None}


def reserve(conn,body,role):
    key=token(body,"voucher")
    guest=token(body,"guest")
    campaign=token(body,"campaign")
    at=number(body,"at")
    previous=conn.execute("SELECT * FROM vouchers WHERE campaign=? AND guest=?",(campaign,guest)).fetchone()
    if previous:
        if previous["voucher"]!=key:
            raise BusinessError("Visitor already received a voucher for this day",code="already_received")
        return inspect(conn,body,role)
    outcome=recommendations.rank(conn,body)
    if outcome["state"]!="ready":
        raise BusinessError("Tasting not available",code=outcome["state"])
    pick=outcome["choices"][0]
    policy=campaigns.fetch(conn,campaign)
    expires=min(pick["use_by"],policy["closes"],at+25)
    stock=conn.execute(
        "UPDATE trays SET available_units=available_units-1 WHERE tray=? AND available_units>0 AND revision=?",
        (pick["tray"],pick["tray_revision"]),
    )
    if stock.rowcount!=1:
        raise BusinessError("Tray inventory changed",code="stock_changed")
    conn.execute("UPDATE tasting_counters SET allocated=allocated+1,samples=samples+? WHERE campaign=?",
                 (int(pick["sample"]),campaign))
    conn.execute(
        "INSERT INTO vouchers VALUES(?,?,?,?,?,?,?,?,?,?,'held')",
        (key,campaign,guest,pick["tray"],at,expires,policy["revision"],pick["tray_revision"],
         outcome["preference_revision"],int(pick["sample"])),
    )
    return inspect(conn,body,role)


def reason(conn,row,at):
    if at>=row["expires"]:
        return "expired"
    stock=trays.fetch(conn,row["tray"])
    try:
        trays.active(conn,stock,at)
    except BusinessError as error:
        return error.code
    policy=campaigns.fetch(conn,row["campaign"])
    if policy["paused"]:
        return "campaign_paused"
    person=tastes.fetch(conn,row["guest"])
    if not person["access"] or stock["sku"] in tastes.banned(conn,row["guest"]):
        return "preference_withdrawn"
    if stock["revision"]!=row["tray_revision"]:
        return "tray_version_changed"
    return None


def redeem(conn,body,role):
    key=token(body,"voucher")
    row=fetch(conn,key)
    at=number(body,"at",minimum=row["at"])
    if row["state"]!="held":
        return inspect(conn,body,role)
    rejection=reason(conn,row,at)
    state="declined" if rejection else "redeemed"
    conn.execute("UPDATE vouchers SET state=? WHERE voucher=?",(state,key))
    conn.execute("INSERT INTO voucher_checks VALUES(?,?,?,?)",(key,at,state,rejection))
    return inspect(conn,body,role)


def history(conn,body,role):
    key=token(body,"guest")
    tastes.fetch(conn,key)
    return rows(conn,"SELECT voucher,campaign,state,tray,at,expires FROM vouchers WHERE guest=? ORDER BY at,voucher",key)


def reconcile(conn,body,role):
    key=token(body,"campaign")
    at=number(body,"at")
    count=campaigns.counts(conn,key)
    orders=rows(conn,"SELECT * FROM vouchers WHERE campaign=? AND at<=? ORDER BY at,voucher",key,at)
    status={}
    for order in orders:
        label=reason(conn,order,at) or order["state"] if order["state"]=="held" else order["state"]
        status[label]=status.get(label,0)+1
    return {"campaign":key,"receipts":len(orders),"counts":status,
            "allocated":count["allocated"],"sample_allocations":count["samples"]}


def counter_pickup(conn,body,role):
    store=token(body,"store")
    at=number(body,"at")
    live=rows(
        conn,
        """SELECT v.*,t.sku FROM vouchers v JOIN trays t USING(tray)
           WHERE t.store=? AND v.at<=? AND v.state='held'
           ORDER BY v.expires,v.voucher""",store,at,
    )
    for row in live:
        row["blocked_reason"]=reason(conn,row,at)
    return {"store":store,"pending":live,"ready":sum(row["blocked_reason"] is None for row in live)}
