#!/usr/bin/env python3
"""翔工務店CRM 重複候補の洗い出し（読み取り専用・外部送信なし）
使い方: python3 find_duplicates.py customers.csv deals.csv [出力フォルダ]
出力   : out/customer_groups.csv, out/deal_groups.csv, out/ghost_customers.csv
画面には件数だけを表示し、氏名・電話などは出力CSVにのみ書きます。"""
import csv, re, sys, unicodedata, itertools, collections, datetime as dt
from pathlib import Path

def nfkc(s): return unicodedata.normalize("NFKC", s or "")
def phone(s):
    s = nfkc(s).strip()
    if not s: return ""
    d = re.sub(r"\D", "", s)
    if s.startswith("+81"): d = "0" + d[2:]
    return d if re.fullmatch(r"0\d{9,10}", d) else ""
def email(s):
    s = nfkc(s).strip().lower()
    return s if re.fullmatch(r"[^\s@]+@[^\s@]+", s) else ""
def person(s): return re.sub(r"[\s　]+", "", re.sub(r"(様|さま)$", "", nfkc(s).strip()))
def addr(s):
    s = nfkc(s).strip()
    s = re.sub(r"^(〒\s*)?\d{3}-?\d{4}\s*", "", s)
    s = re.sub(r"(?<=\d)(丁目|番地|番|号)(?=\d)", "-", s)
    s = re.sub(r"(?<=\d)(番地|号)$", "", s)
    s = re.sub(r"[\s　]+", "", s.replace("－", "-").replace("−", "-").replace("‐", "-"))
    return s.lower()
def site_ok(a): return len(a) >= 8 and re.search(r"[市区町村郡].*\d", a) is not None
def read(p): return list(csv.DictReader(open(p, encoding="utf-8-sig", newline="")))

class UF:
    def __init__(s): s.p = {}
    def f(s, x):
        s.p.setdefault(x, x)
        while s.p[x] != x: s.p[x] = s.p[s.p[x]]; x = s.p[x]
        return x
    def u(s, a, b): s.p[s.f(a)] = s.f(b)

def main():
    cpath, dpath = sys.argv[1], sys.argv[2]
    out = Path(sys.argv[3] if len(sys.argv) > 3 else "out"); out.mkdir(exist_ok=True)
    cust, deals = read(cpath), read(dpath)
    by_c = collections.defaultdict(list)
    for d in deals: by_c[d["customerId"]].append(d)
    live = lambda d: not d["archivedAt"] and not d["mergedInto"]

    # ---- 形式の混在（検索が効かない原因）----
    fmt = collections.Counter()
    for c in cust:
        raw = (c["phone"] or "").strip()
        if raw: fmt["電話_ハイフン付き" if "-" in raw or "－" in raw else "電話_数字のみ" if raw.isdigit() else "電話_その他(全角・空白等)"] += 1
        else: fmt["電話_空欄"] += 1
        if (c["email"] or "") != (c["email"] or "").lower(): fmt["メール_大文字混在"] += 1

    # ---- 顧客の重複候補 ----
    keys = collections.defaultdict(lambda: collections.defaultdict(set))  # kind -> key -> {id}
    for c in cust:
        for p in (phone(c["phone"]), phone(c["secondaryPhone"])):
            if p: keys["電話"][p].add(c["id"])
        e = email(c["email"])
        if e: keys["メール"][e].add(c["id"])
        n, a = person(c["name"]), addr(c["address"])
        if n and a: keys["氏名+顧客住所"][(n, a)].add(c["id"])
        if n: keys["氏名のみ"][n].add(c["id"])
    strong = ("電話", "メール", "氏名+顧客住所")
    uf = UF(); reasons = collections.defaultdict(set); shared_phone = set()
    for kind, m in keys.items():
        for k, ids in m.items():
            if len(ids) < 2: continue
            if kind == "電話" and len(ids) >= 5: shared_phone.add(k); continue  # 会社代表番号等の可能性
            for i in ids: reasons[i].add(kind)
            if kind in strong:
                for a, b in itertools.combinations(sorted(ids), 2): uf.u(a, b)
    groups = collections.defaultdict(list)
    for c in cust:
        if c["id"] in uf.p: groups[uf.f(c["id"])].append(c)
    cid_rows = []
    for gi, (root, members) in enumerate(sorted(groups.items(), key=lambda kv: -len(kv[1])), 1):
        for c in members:
            ds = by_c.get(c["id"], [])
            cid_rows.append([gi, len(members), "・".join(sorted(reasons[c["id"]])), c["id"], c["code"], c["name"], c["phone"],
                             c["secondaryPhone"], c["email"], c["address"], len(ds), sum(live(d) for d in ds)])
    with open(out / "customer_groups.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["グループ", "人数", "一致理由", "顧客ID", "顧客コード", "氏名", "電話", "2次連絡先", "メール", "顧客住所", "案件数", "有効案件数"]); w.writerows(cid_rows)

    # ---- 案件の重複候補（同一顧客グループ or 同一現場）----
    root_of = lambda cid: uf.f(cid) if cid in uf.p else cid
    cat = lambda d: {x.split("|")[0] for x in (d["works"] or "").split(";") if x}
    sites = lambda d: {addr(x.split("|")[1]) or addr(d["siteAddress"]) for x in (d["works"] or "").split(";") if x} or {addr(d["siteAddress"])}
    def day(s):
        try: return dt.date.fromisoformat((s or "")[:10])
        except ValueError: return None
    livedeals = [d for d in deals if live(d)]
    bucket = collections.defaultdict(list)
    for d in livedeals:
        for s in sites(d):
            if site_ok(s): bucket[s].append(d)
    pairs = {}
    for s, ds in bucket.items():
        for a, b in itertools.combinations(ds, 2):
            if a["id"] == b["id"]: continue
            same_c = root_of(a["customerId"]) == root_of(b["customerId"])
            common = cat(a) & cat(b)
            da, db = day(a["receivedOn"]), day(b["receivedOn"])
            gap = abs((da - db).days) if da and db else None
            if same_c and common: conf = "高" if gap is None or gap <= 180 else "中"; why = "同一顧客・同一現場・同じ工事区分"
            elif same_c: conf, why = "中", "同一顧客・同一現場（工事区分は別）"
            else: conf, why = "要確認", "同一現場だが顧客が別（顧客の重複 or 別人）"
            pairs[tuple(sorted((a["id"], b["id"])))] = (conf, why, "・".join(sorted(common)), gap, a, b)
    # 同一顧客で現場住所が空の案件同士
    for cid, ds in by_c.items():
        ds = [d for d in ds if live(d)]
    nosite = collections.defaultdict(list)
    for d in livedeals:
        if not any(site_ok(s) for s in sites(d)): nosite[root_of(d["customerId"])].append(d)
    for r, ds in nosite.items():
        for a, b in itertools.combinations(ds, 2):
            common = cat(a) & cat(b); da, db = day(a["receivedOn"]), day(b["receivedOn"])
            gap = abs((da - db).days) if da and db else None
            if common and gap is not None and gap <= 60:
                pairs.setdefault(tuple(sorted((a["id"], b["id"]))), ("中", "同一顧客・現場住所なし・60日以内に同じ工事区分", "・".join(sorted(common)), gap, a, b))
    rank = {"高": 0, "中": 1, "要確認": 2}
    with open(out / "deal_groups.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["確度", "理由", "共通の工事区分", "受付日の差(日)", "案件コードA", "案件コードB", "顧客IDA", "顧客IDB", "現場住所A", "現場住所B", "取込バッチA", "取込バッチB"])
        for conf, why, com, gap, a, b in sorted(pairs.values(), key=lambda v: (rank[v[0]], v[3] if v[3] is not None else 9999)):
            w.writerow([conf, why, com, gap if gap is not None else "", a["code"], b["code"], a["customerId"], b["customerId"], a["siteAddress"], b["siteAddress"], a["importBatchId"], b["importBatchId"]])

    # ---- 顧客検索に出てしまう「抜け殻」顧客（案件が全て統合・保管済み or 案件ゼロ）----
    ghost = [c for c in cust if not any(live(d) for d in by_c.get(c["id"], []))]
    with open(out / "ghost_customers.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["顧客ID", "顧客コード", "氏名", "電話", "案件数(保管含む)"])
        for c in ghost: w.writerow([c["id"], c["code"], c["name"], c["phone"], len(by_c.get(c["id"], []))])

    # ---- 取込バッチ由来の割合 ----
    imp = sum(1 for d in livedeals if d["importBatchId"])
    cnt = collections.Counter(v[0] for v in pairs.values())
    print(f"顧客 {len(cust)}件 / 案件 {len(deals)}件（有効 {len(livedeals)}件）")
    print(f"[顧客] 重複候補グループ {len(groups)}組・{sum(len(m) for m in groups.values())}件  理由別: " +
          ", ".join(f"{k}={sum(1 for i in reasons if k in reasons[i])}" for k in keys))
    print(f"       代表番号の可能性（5件以上が同一電話）: {len(shared_phone)}番号（グループ化していません）")
    print(f"[案件] 重複候補ペア {len(pairs)}組  高={cnt['高']} 中={cnt['中']} 要確認={cnt['要確認']}")
    print(f"[抜け殻顧客] 顧客検索に出るが有効な案件がない: {len(ghost)}件")
    print(f"[取込由来] 有効案件のうち移行取込: {imp}件")
    print("[形式の混在] " + ", ".join(f"{k}={v}" for k, v in sorted(fmt.items())))
    print(f"出力: {out}/customer_groups.csv, deal_groups.csv, ghost_customers.csv")
main()
