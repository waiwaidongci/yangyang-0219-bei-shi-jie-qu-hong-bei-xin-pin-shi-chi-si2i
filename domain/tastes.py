"""Consent and SKU suppression are applied independently of learned preferences."""
from domain.fields import flag, number, one, rows, token
from runtime.errors import BusinessError


def fetch(conn,key):
    return one(conn,"SELECT * FROM tasters WHERE guest=?",(key,),"Unknown shopper")


def create(conn,body,role):
    key=token(body,"guest")
    category=token(body,"category")
    enabled=int(flag(body,"enabled"))
    explore=int(flag(body,"explore"))
    conn.execute("INSERT INTO tasters VALUES(?,?,?,?,1)",(key,category,enabled,explore))
    conn.execute("INSERT INTO taste_history VALUES(?,1,?,?,NULL)",(key,category,enabled))
    return {"guest":key,"revision":1}


def change(conn,body,role):
    key=token(body,"guest")
    current=fetch(conn,key)
    if number(body,"expected",minimum=1)!=current["revision"]:
        raise BusinessError("Shopping choices have changed",code="stale_taste")
    revision=current["revision"]+1
    category=token(body,"category")
    enabled=int(flag(body,"enabled"))
    explore=int(flag(body,"explore")) if "explore" in body else current["explore"]
    banned=token(body,"ban") if body.get("ban") is not None else None
    conn.execute("UPDATE tasters SET category=?,access=?,explore=?,revision=? WHERE guest=?",
                 (category,enabled,explore,revision,key))
    if banned:
        conn.execute("""INSERT INTO taste_bans VALUES(?,?,?)
                     ON CONFLICT(guest,sku) DO UPDATE SET revision=excluded.revision""",(key,banned,revision))
    conn.execute("INSERT INTO taste_history VALUES(?,?,?,?,?)",(key,revision,category,enabled,banned))
    return {"guest":key,"revision":revision,"enabled":bool(enabled),"added_ban":banned}


def banned(conn,key):
    return {row["sku"] for row in rows(conn,"SELECT sku FROM taste_bans WHERE guest=?",key)}


def inspect(conn,body,role):
    key=token(body,"guest")
    return {"profile":dict(fetch(conn,key)),"banned":sorted(banned(conn,key))}


def feedback(conn,body,role):
    key=token(body,"guest")
    profile=fetch(conn,key)
    if not profile["access"]:
        raise BusinessError("Customer does not accept preference events",code="opting_out")
    note=token(body,"note")
    sku=token(body,"sku")
    at=number(body,"at")
    interest=number(body,"interest",minimum=-1,maximum=1)
    conn.execute("INSERT INTO return_notes VALUES(?,?,?,?,?)",(note,key,sku,at,interest))
    return {"note":note,"sku":sku,"interest":interest}


def history(conn,body,role):
    key=token(body,"guest")
    fetch(conn,key)
    return {"guest":key,"changes":rows(conn,"SELECT * FROM taste_history WHERE guest=? ORDER BY revision",key)}


def signals(conn,key,at):
    return {
        row["sku"]:row["interest"]
        for row in rows(conn,
            """SELECT r.sku,r.interest FROM return_notes r WHERE guest=? AND at<=?
               AND r.at=(SELECT MAX(last.at) FROM return_notes last
                        WHERE last.guest=r.guest AND last.sku=r.sku AND last.at<=?)""",key,at,at)
    }


def interests(conn,body,role):
    key=token(body,"guest")
    current=fetch(conn,key)
    at=number(body,"at")
    evidence=signals(conn,key,at) if current["access"] else {}
    suppressed=banned(conn,key)
    return {"guest":key,"consent":bool(current["access"]),
            "recommendable":{sku:score for sku,score in evidence.items() if sku not in suppressed},
            "ignored":sorted(suppressed.intersection(evidence))}


def consent_report(conn,body,role):
    key=token(body,"guest")
    profile=fetch(conn,key)
    at=number(body,"at")
    counts=rows(
        conn,
        """SELECT sku,COUNT(*) AS events,MAX(at) AS latest
           FROM return_notes WHERE guest=? AND at<=? GROUP BY sku ORDER BY sku""",
        key,at,
    )
    exclusions=banned(conn,key)
    return {"guest":key,"enabled":bool(profile["access"]),
            "preference_revision":profile["revision"],
            "signals":[{**row,"eligible":bool(profile["access"]) and row["sku"] not in exclusions} for row in counts],
            "total_events":sum(row["events"] for row in counts)}
