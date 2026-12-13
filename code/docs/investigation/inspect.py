import sqlite3, sys, glob, os
d = sys.argv[1]
for f in sorted(glob.glob(os.path.join(d, "*.sqlite"))):
    con = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
    print("########", os.path.basename(f))
    for (name, sql) in con.execute("select name, sql from sqlite_master where type in ('table','view')"):
        n = con.execute(f'select count(*) from "{name}"').fetchone()[0]
        print(f"--- {name} ({n} rows)")
        print(sql)
        cur = con.execute(f'select * from "{name}" limit 3')
        cols = [c[0] for c in cur.description]
        for r in cur.fetchall():
            print("  ", dict(zip(cols, r)))
    print()
