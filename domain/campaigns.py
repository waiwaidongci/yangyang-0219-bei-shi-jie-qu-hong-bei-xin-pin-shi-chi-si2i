"""Version a day's distribution limits separately from trial stock and preferences."""
from domain.fields import number, one, rows, text, token
from runtime.errors import BusinessError


def fetch(conn,key):
    return one(conn,"SELECT * FROM campaigns WHERE campaign=?",(key,),"Unknown campaign")


def counts(conn,key):
    return one(conn,"SELECT * FROM tasting_counters WHERE campaign=?",(key,),"Campaign counters missing")


def limits(body):
    quota=number(body,"quota",minimum=1,maximum=1000)
    return quota,number(body,"sample_floor",maximum=quota)


def open_campaign(conn,body,role):
    key=token(body,"campaign")
    store=token(body,"store")
    day=number(body,"day")
    start=number(body,"opens")
    end=number(body,"closes",minimum=start+1)
    quota,floor=limits(body)
    conn.execute(
        """INSERT INTO campaigns(campaign,store,day,opens,closes,quota,minimum_samples)
        VALUES(?,?,?,?,?,?,?)""",(key,store,day,start,end,quota,floor))
    conn.execute("INSERT INTO tasting_policies VALUES(?,1,?,?,0,'opening allocation')",(key,quota,floor))
    conn.execute("INSERT INTO tasting_counters(campaign) VALUES(?)",(key,))
    return {"campaign":key,"revision":1,"quota":quota}


def gate(conn,key,at):
    row=fetch(conn,key)
    counter=counts(conn,key)
    if row["paused"]:
        return row,counter,"paused"
    if not row["opens"]<=at<row["closes"]:
        return row,counter,"closed"
    if counter["allocated"]>=row["quota"]:
        return row,counter,"daily_limit"
    return row,counter,"open"


def edit(conn,body):
    key=token(body,"campaign")
    row=fetch(conn,key)
    if number(body,"expected",minimum=1)!=row["revision"]:
        raise BusinessError("Campaign has a later policy",code="stale_campaign")
    return row,text(body,"reason")


def write_policy(conn,row,quota,floor,paused,why):
    revision=row["revision"]+1
    key=row["campaign"]
    conn.execute("UPDATE campaigns SET quota=?,minimum_samples=?,paused=?,revision=? WHERE campaign=?",
                 (quota,floor,paused,revision,key))
    conn.execute("INSERT INTO tasting_policies VALUES(?,?,?,?,?,?)",(key,revision,quota,floor,paused,why))
    return {"campaign":key,"revision":revision,"paused":bool(paused),"quota":quota}


def revise(conn,body,role):
    row,why=edit(conn,body)
    quota,floor=limits(body)
    if counts(conn,row["campaign"])["allocated"]>quota:
        raise BusinessError("Cannot lower the quota below distributed vouchers",code="allocated_quota")
    return write_policy(conn,row,quota,floor,row["paused"],why)


def pause(conn,body,role):
    row,why=edit(conn,body)
    return write_policy(conn,row,row["quota"],row["minimum_samples"],1,why)


def usage(conn,body,role):
    row,seen,state=gate(conn,token(body,"campaign"),number(body,"at"))
    remaining=max(0,row["quota"]-seen["allocated"])
    return {"campaign":row["campaign"],"revision":row["revision"],"status":state,
            "allocated":seen["allocated"],"samples":seen["samples"],"remaining":remaining,
            "sample_deficit":max(0,row["minimum_samples"]-seen["samples"])}


def history(conn,body,role):
    key=token(body,"campaign")
    fetch(conn,key)
    return {"campaign":key,"policies":rows(conn,"SELECT * FROM tasting_policies WHERE campaign=? ORDER BY revision",key)}


def calendar(conn,body,role):
    store=token(body,"store")
    gap=number(body,"day")
    end=number(body,"through",minimum=gap)
    entries=rows(conn,
        """SELECT a.day,a.campaign,a.opens,a.closes,a.paused,a.revision,a.quota,c.allocated,c.samples
        FROM campaigns a JOIN tasting_counters c USING(campaign)
        WHERE a.store=? AND a.day BETWEEN ? AND ? ORDER BY a.day""",store,gap,end)
    return {"store":store,"days":entries,"allocated":sum(row["allocated"] for row in entries)}


def pacing(conn,body,role):
    key=token(body,"campaign")
    at=number(body,"at")
    row,seen,state=gate(conn,key,at)
    duration=row["closes"]-row["opens"]
    elapsed=max(0,min(duration,at-row["opens"]))
    allocation_target=(elapsed*row["quota"])//duration
    sample_target=(elapsed*row["minimum_samples"])//duration
    return {
        "campaign":key,"state":state,"elapsed":elapsed,"duration":duration,
        "target_vouchers":allocation_target,"target_samples":sample_target,
        "allocation_gap":allocation_target-seen["allocated"],"sample_gap":sample_target-seen["samples"],
        "revision":row["revision"],
    }
