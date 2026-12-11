"""Compute a time-safe exploration pick for available trays."""
from hashlib import sha256

from domain import campaigns, tastes, trays
from domain.fields import number, rows, text, token
from runtime.errors import BusinessError


def weight(conn,body,role):
    store=token(body,"store")
    sku=token(body,"sku")
    score=number(body,"score",minimum=-20,maximum=20)
    recorded=number(body,"at")
    previous=conn.execute("SELECT observed_at FROM tasting_weights WHERE store=? AND sku=?",(store,sku)).fetchone()
    if previous and recorded<=previous["observed_at"]:
        raise BusinessError("Weight revision predates current feedback",code="stale_weight")
    conn.execute("""INSERT INTO tasting_weights VALUES(?,?,?,?) ON CONFLICT(store,sku) DO UPDATE SET
                   measured_interest=excluded.measured_interest,observed_at=excluded.observed_at""",(store,sku,score,recorded))
    conn.execute("INSERT INTO weight_changes VALUES(?,?,?,?,?)",(store,sku,recorded,score,text(body,"note")))
    return {"store":store,"sku":sku,"score":score,"at":recorded}


def read_weights(conn,body,role):
    store=token(body,"store")
    return rows(conn,"SELECT * FROM weight_changes WHERE store=? ORDER BY sku,observed_at DESC",store)


def bucket(guest,campaign,sku,day):
    payload=f"{guest}/{campaign}/{sku}/{day}".encode()
    return int.from_bytes(sha256(payload).digest()[:4],"big") % 1000


def stage(conn,body):
    now=number(body,"at")
    key=token(body,"campaign")
    shopper=tastes.fetch(conn,token(body,"guest"))
    policy,counts,state=campaigns.gate(conn,key,now)
    return policy,counts,shopper,now,state


def available(conn,policy,at):
    yield from rows(
        conn, """SELECT t.*,
                  (SELECT w.measured_interest FROM weight_changes w WHERE w.store=t.store AND w.sku=t.sku
                   AND w.observed_at<=? ORDER BY w.observed_at DESC LIMIT 1) AS evidence_score
                 FROM visible_trays t WHERE store=? AND starts_at<=? AND use_by>? ORDER BY tray""",
        at,policy["store"],at,at,
    )


def gap(conn,body,role):
    policy=campaigns.fetch(conn,token(body,"campaign"))
    current=campaigns.counts(conn,policy["campaign"])
    at=number(body,"at")
    remaining=policy["quota"]-current["allocated"]
    deficit=max(0,policy["minimum_samples"]-current["samples"])
    samples=[row for row in available(conn,policy,at) if row["status"]=="sample"]
    return {"campaign":policy["campaign"],"slots":remaining,"sample_deficit":deficit,
            "sample_units":sum(row["available_units"] for row in samples),"protect_floor":remaining<=deficit and deficit>0}


def rank(conn,body):
    policy,counts,shopper,at,state=stage(conn,body)
    info={"campaign":policy["campaign"],"policy_revision":policy["revision"],
          "preference_revision":shopper["revision"],"state":state,"choices":[]}
    if not shopper["access"]:
        return {**info,"state":"no_consent"}
    if state!="open":
        return info
    floor=gap(conn,body,True)
    suppressed=tastes.banned(conn,shopper["guest"])
    signals=tastes.signals(conn,shopper["guest"],at)
    choices=[]
    for row in available(conn,policy,at):
        special=row["status"]=="sample"
        if row["sku"] in suppressed or (special and not shopper["explore"]):
            continue
        if floor["protect_floor"] and not special:
            continue
        score=(5 if row["category"]==shopper["category"] else 0)+2*signals.get(row["sku"],0)+(row["evidence_score"] or 0)
        exposure=bucket(shopper["guest"],policy["campaign"],row["sku"],policy["day"])
        priority=100 if special and floor["sample_deficit"] and exposure<250 else 0
        choices.append({"tray":row["tray"],"sku":row["sku"],"tray_revision":row["revision"],
                        "score":score,"bucket":exposure,"sample":special,"priority":priority,"use_by":row["use_by"]})
    choices.sort(key=lambda row:(-row["priority"],-row["score"],row["use_by"],row["tray"]))
    return {**info,"state":"ready" if choices else "no_eligible_tray","choices":choices}


def suggest(conn,body,role):
    result=rank(conn,body)
    return {k:v for k,v in result.items() if k!="choices"} | {"suggested":result["choices"][0] if result["choices"] else None}


def explain(conn,body,role):
    result=rank(conn,body)
    return {**result,"remaining":gap(conn,body,role)}


def compare(conn,body,role):
    campaign=token(body,"campaign")
    policy=campaigns.fetch(conn,campaign)
    guest=token(body,"guest")
    earlier=number(body,"earlier")
    later=number(body,"later",minimum=earlier+1)
    old=rank(conn,{"campaign":campaign,"guest":guest,"at":earlier})
    new=rank(conn,{"campaign":campaign,"guest":guest,"at":later})
    before={entry["tray"]:entry for entry in old["choices"]}
    after={entry["tray"]:entry for entry in new["choices"]}
    score_changes=[]
    for key in sorted(before.keys()&after.keys()):
        delta=after[key]["score"]-before[key]["score"]
        if delta:
            score_changes.append({"tray":key,"score_delta":delta})
    return {"campaign":campaign,"store":policy["store"],
            "earlier_state":old["state"],"later_state":new["state"],
            "gone":sorted(before.keys()-after.keys()),"new":sorted(after.keys()-before.keys()),
            "score_changes":score_changes}
