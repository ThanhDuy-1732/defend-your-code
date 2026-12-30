#!/usr/bin/env python3
"""book.py: đề đã chốt, điểm và lịch hỏi lại của defend-your-code. Chỉ ghi trong ~/.defend-your-code/.

  due [REPO]           chủ đề tới hạn, chủ đề có code đã đổi, và các ý trong CV nên hỏi (nếu có cv-proof)
  plan FILE.json       soát đề trước khi hỏi, chốt lại thành một buổi, in mã buổi
  next BUOI            in câu kế tiếp (không in đáp án)
  key BUOI Q           in đáp án của một câu, chỉ sau khi người dùng đã trả lời
  score BUOI Q ĐIỂM [--wrong] [--miss "..."]   ghi điểm 0 tới 4
  report [REPO]        bảng tiến bộ
"""
import argparse, datetime as dt, json, os, re, signal, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import safe_git as sg

D = sg.HOME / ".defend-your-code"; BOOK = D / "book.json"; CV = sg.HOME / ".cv-proof" / "evidence.json"
TYPES = {"pitch": "Giới thiệu", "flow": "Luồng chính", "why": "Lý do chọn", "break": "Khi hỏng", "change": "Đổi yêu cầu", "claim": "Ý trong CV", "own": "Phần của bạn", "debug": "Tìm lỗi"}
WAIT = {0: 1, 1: 1, 2: 3, 3: 7, 4: 21}
def today(): return dt.date.fromisoformat(os.environ.get("DYC_TODAY") or dt.date.today().isoformat())
def read(f, d): return json.loads(f.read_text(encoding="utf-8")) if f.exists() else d
def write(f, x):
    f.parent.mkdir(mode=0o700, parents=True, exist_ok=True); t = f.with_suffix(".tmp")
    t.write_text(json.dumps(x, ensure_ascii=False, indent=2), encoding="utf-8"); t.chmod(0o600); t.replace(f)
def book(): return read(BOOK, {"version": 1, "topics": {}, "log": []})
def sess(i):
    f = D / "sessions" / (i + ".json")
    if not re.fullmatch(r"[\w\-]+", i) or not f.exists(): sg.die("không có buổi '%s'" % i)
    return f, read(f, None)
def repo(rid):
    src, _ = sg.load(); r = sg.pick(src, rid)
    if r["kind"] == "employer": sg.die("repo công ty: chỉ hỏi theo lời kể của người dùng, không lấy code làm đáp án. Đặt repo là '-' và để anchor trống.")
    return r

def due(a):
    b, now = book(), today().isoformat(); src = sg.load()[0] if any(f.exists() for f in [sg.MINE] + sg.OTHER) else {"repos": []}
    paths = {r["id"]: r["path"] for r in src["repos"] if r["kind"] != "employer"}; n = 0
    for k, t in sorted(b["topics"].items(), key=lambda x: (x[1]["last"], x[1]["due"])):
        if a.repo and t["repo"] != a.repo: continue
        moved = False
        if t["repo"] in paths and t.get("path") and t.get("head"):
            p = paths[t["repo"]]
            moved = not sg.git(p, "ls-tree", "HEAD", "--", t["path"], ok=(0, 128)).strip() or bool(sg.git(p, "diff", "--name-only", t["head"], "HEAD", "--", t["path"], ok=(0, 128)).strip())
        if t["due"] <= now or moved:
            n += 1; print("- %s [%s, %s] điểm gần nhất %d%s%s\n    đã hỏi: %s%s" % (k, t["repo"], t["type"], t["last"], ", TỪNG NÓI SAI CODE" if t.get("wrong") else "", ", code đã đổi từ lần trước" if moved else "", t["q"], "\n    còn thiếu: " + t["miss"] if t.get("miss") else ""))
    print("Tới hạn hỏi lại: %d chủ đề. Tổng đã có: %d" % (n, len(b["topics"])))
    print("Repo đã khai báo: " + (", ".join("%s (%s)" % (r["id"], r["kind"]) for r in src["repos"]) or "chưa có"))
    if CV.exists():
        print("\nÝ trong CV (từ cv-proof), nên hỏi trước:")
        rank = {"partial": 0, "confirmed": 1, "proven": 2}
        cs = [c for c in read(CV, {})["claims"] if c["verdict"] in rank]
        for c in sorted(cs, key=lambda c: (not c.get("ai_assisted"), rank[c["verdict"]]))[:10]:
            print("- %s [%s%s] %s%s" % (c["id"], c["verdict"], ", AI cùng viết" if c.get("ai_assisted") else "", c.get("text_vi") or c.get("text_en"), " | " + c["note"] if c.get("note") else ""))

def plan(a):
    p = json.loads(Path(a.file).read_text(encoding="utf-8")); qs, bad, seen = p.get("questions", []), [], set()
    if not 3 <= len(qs) <= 12: bad.append("cần 3 tới 12 câu")
    known = book()["topics"]
    for i, q in enumerate(qs, 1):
        E = lambda m: bad.append("câu %d: %s" % (i, m))
        if q.get("type") not in TYPES: E("type phải là " + ", ".join(TYPES))
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", q.get("topic", "")): E("topic viết kiểu outbox-retry")
        if q.get("topic") in seen: E("trùng topic")
        seen.add(q.get("topic"))
        if q.get("lang") not in ("vi", "en"): E("lang là vi hoặc en")
        if not q.get("q", "").strip(): E("thiếu câu hỏi")
        if not 2 <= len(q.get("points", [])) <= 4: E("cần 2 tới 4 ý đáp án, chốt trước khi hỏi")
        rid, an = q.get("repo", "-"), q.get("anchor", "")
        if rid != "-":
            r = repo(rid); m = re.fullmatch(r"(.+):(\d+)", an); n = len(sg.git(r["path"], "show", "HEAD:" + m.group(1), ok=(0, 128)).splitlines()) if m else 0
            if not m or not 0 < int(m.group(2)) <= n: E("anchor '%s' không có trong code hiện tại" % an)
            else: q["path"] = m.group(1); q["head"] = sg.git(r["path"], "rev-parse", "HEAD").strip()
        elif not q.get("basis"): E("không có code thì ghi basis: đáp án dựa vào đâu")
        if re.search(r"[\w\-]+\.(java|ts|tsx|js|py|go|kt|sql|ya?ml)\b", q.get("q", "")): E("câu hỏi lộ tên file, người phỏng vấn thật không hỏi vậy")
        old = known.get(q.get("topic"))
        if old and old["q"].strip().lower() == q.get("q", "").strip().lower(): E("hỏi lại chủ đề cũ thì đổi góc hỏi, đừng dùng lại y câu trước")
        for t in [q.get("q", ""), *q.get("points", [])]:
            if sg.hide(t) != t: E("có chuỗi giống khoá hoặc email")
    if p.get("mix", "vi+en") == "vi+en" and len({q.get("lang") for q in qs}) < 2: bad.append("buổi song ngữ cần có cả câu vi và câu en")
    if len({q.get("type") for q in qs}) < min(3, len(qs)): bad.append("cần ít nhất 3 loại câu")
    if bad: print("\n".join("LỖI " + x for x in bad)); sys.exit(1)
    k = 1
    while (D / "sessions" / ("%s-%d.json" % (today(), k))).exists(): k += 1
    sid = "%s-%d" % (today(), k); write(D / "sessions" / (sid + ".json"), dict(p, id=sid, date=today().isoformat(), scores={}))
    print("Đã chốt %d câu. Mã buổi: %s" % (len(qs), sid))

def nxt(a):
    _, s = sess(a.session)
    for i, q in enumerate(s["questions"], 1):
        if str(i) not in s["scores"]:
            print("Câu %d/%d [%s, %s]\n%s" % (i, len(s["questions"]), TYPES[q["type"]], q["lang"], q["q"])); return
    print("HẾT CÂU. Chạy report rồi tổng kết.")

def getq(s, n):
    if not n.isdigit() or not 0 < int(n) <= len(s["questions"]): sg.die("buổi này không có câu %s" % n)
    return s["questions"][int(n) - 1]
def key(a):
    _, s = sess(a.session); q = getq(s, a.q)
    print("Đáp án câu %s%s" % (a.q, " (%s:%s)" % (q["repo"], q["anchor"]) if q.get("anchor") else " (dựa vào: %s)" % q.get("basis")))
    for p in q["points"]: print("- " + p)

def score(a):
    f, s = sess(a.session); q = getq(s, a.q); n = str(int(a.q)); b = book()
    if n in s["scores"]: sg.die("câu %s đã chấm" % n)
    v = min(a.value, 1) if a.wrong else a.value; miss = sg.hide((a.miss or "").strip())[:300]
    s["scores"][n] = {"score": v, "wrong": a.wrong, "miss": miss}; k = q["topic"]; old = b["topics"].get(k, {}); d = today()
    days = sorted(set(old.get("good_days", [])) | {d.isoformat()}) if v >= 3 else []
    firm = len(days) >= 2
    b["topics"][k] = {"repo": q.get("repo", "-"), "type": q["type"], "path": q.get("path"), "head": q.get("head"), "q": q["q"], "last": v, "wrong": a.wrong, "miss": miss,
                      "tries": old.get("tries", 0) + 1, "good_days": days, "firm": firm, "due": (d + dt.timedelta(days=45 if firm else WAIT[v])).isoformat()}
    b["log"].append({"date": d.isoformat(), "session": s["id"], "topic": k, "lang": q["lang"], "type": q["type"], "score": v})
    write(f, s); write(BOOK, b)
    print("Đã ghi %d/4%s. %s" % (v, " (nói sai so với code nên tối đa 1)" if a.wrong and a.value > 1 else "", "Vững: đạt 3 trở lên ở hai ngày khác nhau." if firm else "Hỏi lại từ %s." % b["topics"][k]["due"]))

def report(a):
    b = book(); ts = {k: t for k, t in b["topics"].items() if not a.repo or t["repo"] == a.repo}; lg = [x for x in b["log"] if x["topic"] in ts]
    if not lg: print("Chưa có buổi nào."); return
    avg = lambda xs: "%.1f" % (sum(xs) / len(xs)) if xs else "chưa hỏi"
    print("Buổi: %d. Vững: %d/%d chủ đề" % (len({x["session"] for x in lg}), sum(t["firm"] for t in ts.values()), len(ts)))
    print("Tiếng Việt %s/4, tiếng Anh %s/4" % tuple(avg([x["score"] for x in lg if x["lang"] == l]) for l in ("vi", "en")))
    print("Theo loại: " + ", ".join("%s %s" % (n, avg([x["score"] for x in lg if x["type"] == t])) for t, n in TYPES.items() if any(x["type"] == t for x in lg)))
    for k, t in sorted(ts.items(), key=lambda x: x[1]["last"]):
        tr = [str(x["score"]) for x in lg if x["topic"] == k]
        print("- %-28s %s  %s%s" % (k, " > ".join(tr), "vững" if t["firm"] else "hỏi lại từ " + t["due"], " | thiếu: " + t["miss"] if t["miss"] else ""))

if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"): signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="cmd", required=True)
    for c in ("due", "report"): s.add_parser(c).add_argument("repo", nargs="?")
    s.add_parser("plan").add_argument("file"); s.add_parser("next").add_argument("session")
    q = s.add_parser("key"); q.add_argument("session"); q.add_argument("q")
    q = s.add_parser("score"); q.add_argument("session"); q.add_argument("q"); q.add_argument("value", type=int, choices=range(5)); q.add_argument("--wrong", action="store_true"); q.add_argument("--miss")
    a = p.parse_args(); {"due": due, "plan": plan, "next": nxt, "key": key, "score": score, "report": report}[a.cmd](a)
