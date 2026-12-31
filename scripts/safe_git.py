#!/usr/bin/env python3
"""safe_git.py: đọc repo để tìm bằng chứng. Không ghi vào repo, không gọi mạng, che khoá và email.

  init --repo DUONG_DAN --kind public|private|employer [--id TEN] [--me EMAIL ...] [--hide TU ...] [--ai-ok]
  scan [ID]                  commit của bạn, phần của người khác, commit nhập khối, commit có AI cùng viết
  ls ID                      liệt kê file đang có trong code
  find ID MAU [MAU ...]      tìm trong code hiện tại; không thấy thì tìm trong lịch sử
  show ID FILE DAU:CUOI      xem một đoạn (tối đa 120 dòng), kèm ai sửa dòng đó lần cuối
"""
import argparse, json, os, re, signal, subprocess, sys, unicodedata
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent.name
HOME = Path(os.environ.get("CV_PROOF_HOME") or Path.home())
MINE = HOME / ("." + SKILL) / "sources.json"
OTHER = [HOME / ".cv-proof" / "sources.json", HOME / ".defend-your-code" / "sources.json"]

BLOCK = re.compile(r"(^|/)([^/]*\.env(\.[^/]*)?|\.env[^/]*|[^/]*\.(tfvars|tfstate)(\.[^/]*)?|\.npmrc|\.netrc|\.pgpass|id_(rsa|ed25519|ecdsa)[^/]*|credentials[^/]*|"
                   r"service-?account[^/]*\.json|[^/]*\.(pem|key|p12|pfx|jks|keystore|tfstate))$", re.I)
NOISE = re.compile(r"(^|/)(node_modules|vendor|third_party|dist|build|target|out|\.next|generated)/|"
                   r"(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|\.min\.(js|css)|\.map|\.svg|\.snap)$", re.I)
DOC = re.compile(r"(^|/)(docs?|adr)/|\.(md|adoc|txt|rst)$", re.I)
TEST = re.compile(r"(^|/)(test|tests|__tests__|spec|e2e)/|(Test|IT)\.java$|\.(test|spec)\.[jt]sx?$")
CONF = re.compile(r"\.(env|properties|ya?ml|toml|ini|conf|cfg|json|xml|sh)$|(^|/)(Dockerfile|docker-compose[^/]*)$", re.I)
AI = re.compile(r"co-authored-by:.*(claude|copilot|cursor|codex|gemini|aider|devin)|generated with .*(claude|codex|cursor)", re.I)

WORD = r"[\w.\-]*(?:passw(?:or)?d|pwd|secret|token|api[_\-.]?key|access[_\-.]?key|private[_\-.]?key|(?:encryption|auth|signing|master|account|shared)[_\-.]?key|(?<![A-Za-z])pass(?![A-Za-z])|passphrase|credential|jwt)[\w.\-]*"
LONG = re.compile(r"\b[A-Fa-f0-9]{32,}\b|(?<![\w/.])[A-Za-z0-9+/]{48,}={0,2}(?![\w/])")
RULES = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*"), "[ĐÃ CHE: private key]"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{12,}|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\bsk-[\w\-]{16,}|\bAIza[\w\-]{20,}|"
                r"\bxox[abprs]-[\w\-]{10,}|\beyJ[\w\-]{8,}\.[\w\-]{8,}(?:\.[\w\-]+)?"), "[ĐÃ CHE: khoá]"),
    (re.compile(r"(\w+://[^\s:/@]*:)[^\s@/]+(@)"), r"\1[ĐÃ CHE]\2"),
    (re.compile(r"((?i:" + WORD + r")[\"']?\s*[:=]\s*)([\"'])(?!\$\{[^}:]*\}\2)[^\"']{3,}\2"), r"\1\2[ĐÃ CHE]\2"),
    (re.compile(r"(\$\{(?i:" + WORD + r"):-?)[^}]+(\})"), r"\1[ĐÃ CHE]\2"),
    (re.compile(r"(<(?i:" + WORD + r")(?:\s[^<>]*)?>\s*<!\[CDATA\[)(?!\$\{[^}:]*\}\]\])(?:(?!\]\]>).)+"), r"\1[ĐÃ CHE]"),
    (re.compile(r"(<(?i:" + WORD + r")(?:\s[^<>]*)?>)(?!\s*<!\[CDATA\[)(?!\$\{[^}:]*\}<)[^<]+(</)"), r"\1[ĐÃ CHE]\2"),
    (LONG, "[ĐÃ CHE: chuỗi dài]"),
    (re.compile(r"\b([\w.+\-])[\w.+\-]*@([\w\-]+\.[\w.\-]+)"), r"\1***@\2"),
]
CONF_RULE = re.compile(r"((?i:" + WORD + r")[\"']?\s*[:=]\s*)(?!\s*[\"']?\$\{[^}:]*\}[\"']?[,;]?\s*$)(?!\[ĐÃ CHE[^\]]*\]\s*$)(\S.*)$")
DOC_RULE = re.compile(r"((?i:" + WORD + r")[\"'`]?\s*[:=]\s*)[\"'`]?(?=\S*\d)[^\s\"'`$]{6,}")

SECRET_ATTR = re.compile(r"\b(?:name|key)\s*=\s*([\"'])(?i:" + WORD + r")\1")
VALUE_ATTR = re.compile(r"(\bvalue\s*=\s*([\"']))(?!\$\{[^}:]*\}\2)(?:(?!\2).)+")

YAML_BLOCK = re.compile(r"\s*(?:-\s+)?[\"']?(?i:" + WORD + r")[\"']?\s*:(?:\s.*)?$")

def lines(text):
    """Đánh số dòng như git: chỉ ngắt ở \\n, không ngắt ở \\f hay U+2028."""
    out = text.split("\n")
    if out[-1] == "": out.pop()
    return [x.rstrip("\r") for x in out]

def yaml_secret_lines(body, path):
    """Số dòng thụt vào dưới một khoá nhạy cảm (giá trị viết kiểu gì cũng vậy, thà che thừa): che cả dòng."""
    out, ind = set(), None
    if not re.search(r"\.ya?ml$", path, re.I): return out
    for n, t in enumerate(body, 1):
        depth = len(t) - len(t.lstrip())
        if ind is not None:
            if not t.strip() or depth > ind: out.add(n); continue
            ind = None
        if YAML_BLOCK.match(t): ind = depth
    return out

TERMS = None  # từ khai qua --hide; None là chưa nạp

def mask(text):
    global TERMS
    if TERMS is None:  # tự nạp, để nơi nào quên gọi load() vẫn che
        f = next((f for f in [MINE] + OTHER if f.exists()), None)
        TERMS = [x for x in json.loads(f.read_text(encoding="utf-8")).get("hide", []) if x] if f else []
    if not TERMS: return text
    forms = set(TERMS)
    for x in TERMS:  # email đã bị rút thành a***@... thì so theo dạng đó nữa
        for rx, to in RULES: x = rx.sub(to, x)
        forms.add(x)
    # một lượt, từ dài trước, để từ này không cắt ngang hay sửa dấu che của từ kia
    return re.sub("|".join(map(re.escape, sorted(forms, key=len, reverse=True))), "[ĐÃ CHE: tên]", text, flags=re.I)

def hide(line, path=""):
    if SECRET_ATTR.search(line): line = VALUE_ATTR.sub(r"\1[ĐÃ CHE]", line)
    for rx, to in RULES: line = rx.sub(to, line)
    if CONF.search(path): line = CONF_RULE.sub(r"\1[ĐÃ CHE]", line)
    elif DOC.search(path): line = DOC_RULE.sub(r"\1[ĐÃ CHE]", line)
    return mask(line)  # che tên sau cùng, nếu trước thì mật khẩu chứa tên sẽ lọt phần còn lại

def hidepath(p):  # như hide() nhưng không coi đường dẫn dài là khoá
    for rx, to in RULES:
        if rx is not LONG: p = rx.sub(to, p)
    return mask(p)

def die(msg): sys.exit("DỪNG: " + msg)

def git(repo, *args, ok=(0,)):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", LC_ALL="C")
    p = subprocess.run(["git", "--no-pager", "-c", "core.quotepath=off", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false", "-C", str(repo), *args], capture_output=True, env=env)
    if p.returncode not in ok: die("git %s: %s" % (args[0], hide(p.stderr.decode("utf-8", "replace").strip())))
    return p.stdout.decode("utf-8", "replace")

def load():
    for f in [MINE] + OTHER:
        if f.exists():
            global TERMS
            src = json.loads(f.read_text(encoding="utf-8")); TERMS = [x for x in src.get("hide", []) if x]
            return src, f
    die("chưa có sources.json. Chạy: safe_git.py init --repo ... --kind ...")

def pick(src, rid):
    for r in src["repos"]:
        if r["id"] == rid:
            if r["kind"] == "employer" and not r.get("ai_ok"):
                die("repo '%s' của công ty và bạn chưa xác nhận công ty cho phép đưa vào công cụ AI. Bỏ qua repo này, hỏi người dùng thay vì đọc code." % rid)
            if r["kind"] != "employer" and company_clash(r["path"], src["repos"]):
                die("repo '%s' trùng, hoặc không kiểm được là khác, với một repo đã khai là của công ty. Không đọc; hỏi người dùng." % rid)
            return r
    die("repo '%s' chưa khai báo. Đang có: %s" % (rid, ", ".join(r["id"] for r in src["repos"])))

def common(p):  # worktree của cùng một repo có chung thư mục này
    d = Path(git(p, "rev-parse", "--git-common-dir").strip())
    return (d if d.is_absolute() else Path(p) / d).resolve()

def identity(p):
    """Dấu nhận repo không phụ thuộc chỗ để: commit gốc và địa chỉ remote. None là không kiểm được."""
    if not Path(p).is_dir() or git(p, "rev-parse", "--is-shallow-repository", ok=(0, 128)).strip() != "false": return None
    roots = git(p, "rev-list", "--max-parents=0", "HEAD", "--all", ok=(0, 128)).split()
    if not roots: return None
    urls = git(p, "config", "--get-regexp", r"^remote\..*\.url$", ok=(0, 1)).splitlines()
    norm = (re.sub(r"^\w+://|^[^@/\s]+@|\.git/?$|/$", "", u.split(" ", 1)[1].strip().lower()) for u in urls)
    return set(roots) | {re.sub(r"^[^@/]+@", "", u).replace(":", "/") for u in norm}

def company_clash(path, repos):
    """True nếu path là, hoặc không chứng minh được là khác, một repo đã khai của công ty."""
    mark = None
    for r in repos:
        if r["kind"] != "employer": continue
        here = Path(r["path"]).is_dir()
        if here and Path(path).is_dir() and common(r["path"]) == common(path): return True
        old = set(r.get("identity") or []) | ((identity(r["path"]) or set()) if here else set())
        mark = mark or identity(path)
        if not old or not mark or old & mark: return True
    return False

def init(a):
    top = Path(git(Path(a.repo).expanduser(), "rev-parse", "--show-toplevel").strip())
    old = [f for f in [MINE] + OTHER if f.exists()]  # dùng lại khai báo của skill kia nếu có
    src = json.loads(old[0].read_text(encoding="utf-8")) if old else {"me": [], "hide": [], "repos": []}
    me = a.me or [git(top, "config", "user.email", ok=(0, 1)).strip()]
    # NFKC đổi ký tự toàn chiều rộng (＠) về dạng thường, sửa cả địa chỉ đã lưu trước đó
    src["me"] = sorted({unicodedata.normalize("NFKC", m).strip().lower() for m in [*src["me"], *me] if m})
    src["hide"] = sorted(set(src["hide"]) | set(a.hide or []))
    rid = a.id or top.name
    same = [r for r in src["repos"] if r["id"] == rid or (Path(r["path"]).is_dir() and common(r["path"]) == common(top))]
    if a.kind != "employer" and (any(r["kind"] == "employer" for r in same) or company_clash(top, src["repos"])):
        die("repo này trùng, hoặc không kiểm được là khác, với một repo đã khai là của công ty. Nếu khai nhầm, người dùng tự sửa %s." % MINE)
    mark = identity(top) or set()
    for r in same:
        moved = not Path(r["path"]).is_dir()
        if not moved and common(r["path"]) != common(top) or moved and r["kind"] == "employer" and not mark & set(r.get("identity") or []):
            die("tên '%s' đang dùng cho repo khác. Thêm --id TEN_KHAC." % r["id"])
        mark |= set(r.get("identity") or [])
    src["repos"] = [r for r in src["repos"] if r not in same] + [{"id": rid, "path": str(top), "kind": a.kind, "ai_ok": bool(a.ai_ok), "identity": sorted(mark)}]
    MINE.parent.mkdir(mode=0o700, exist_ok=True)
    MINE.write_text(json.dumps(src, ensure_ascii=False, indent=2), encoding="utf-8"); MINE.chmod(0o600)
    print("Đã khai báo %s (%s). Email của bạn: %s" % (rid, a.kind, ", ".join(hide(m) for m in src["me"]) or "CHƯA CÓ, thêm --me"))

def commits(path):
    raw = git(path, "log", "--no-textconv", "--no-ext-diff", "--no-merges", "--numstat", "--no-renames", "--date=short", "--format=%x1e%H%x1f%aE%x1f%aN%x1f%ad%x1f%s%x1f%b%x1d")
    for rec in raw.split("\x1e")[1:]:
        head, _, stat = rec.partition("\x1d")
        h, mail, name, day, subj, body = head.split("\x1f", 5)
        files = []
        for ln in stat.strip().splitlines():
            add, dele, f = ln.split("\t", 2)
            if add != "-": files.append((int(add), int(dele), f))
        yield dict(h=h, mail=mail.lower(), name=name, day=day, subj=subj, ai=bool(AI.search(body)), files=files)

def scan(a):
    src, where = load(); me = set(src["me"])
    for r in src["repos"]:
        if a.id and r["id"] != a.id: continue
        if r["kind"] == "employer" and not r.get("ai_ok"):
            print("\n## %s (employer): bỏ qua, chưa có xác nhận được dùng AI" % r["id"]); continue
        r = pick(src, r["id"]); path = r["path"]; allc = list(commits(path)); mine = [c for c in allc if c["mail"] in me]
        print("\n## %s (%s): %d commit, của bạn %d" % (r["id"], r["kind"], len(allc), len(mine)))
        if git(path, "rev-parse", "--is-shallow-repository").strip() == "true":
            print("CHÚ Ý: clone nông, thiếu lịch sử. Chạy `git fetch --unshallow` trước khi kết luận 'không có'.")
        if mine: print("Thời gian: %s đến %s" % (mine[-1]["day"], mine[0]["day"]))
        if r["kind"] == "employer":
            ext = {}
            for c in mine:
                for add, _, f in c["files"]:
                    if not NOISE.search(f): ext[Path(f).suffix or "khác"] = ext.get(Path(f).suffix or "khác", 0) + add
            print("Dòng bạn thêm theo loại file: " + ", ".join("%s %d" % x for x in sorted(ext.items(), key=lambda x: -x[1])[:6]))
            print("Repo công ty: chỉ in số tổng. Mọi ý trong CV dựa vào repo này phải do người dùng xác nhận."); continue
        rest = {}
        for c in allc:
            if c["mail"] not in me: rest.setdefault((c["name"], c["mail"]), []).append(c)
        if rest: print("Tác giả khác (có ai là bạn với email khác không?): " + "; ".join("%s <%s> %d" % (hide(n), hide(m), len(v)) for (n, m), v in rest.items()))
        area = {}
        for c in allc:
            for add, _, f in c["files"]:
                if NOISE.search(f): continue
                p = Path(f).parts; k = "/".join(p[:-1][-3:]) or "."
                area.setdefault(k, [0, 0])[c["mail"] not in me] += add
        print("Dòng thêm vào theo thư mục (bạn / người khác, đã bỏ lock file và thư viện):")
        for k, (x, y) in sorted(area.items(), key=lambda t: -t[1][0])[:15]: print("  %-44s %6d / %d" % (hidepath(k), x, y))
        print("Commit của bạn (mới nhất trước, tối đa 60):")
        for c in mine[:60]:
            add = sum(x[0] for x in c["files"]); noise = sum(x[0] for x in c["files"] if NOISE.search(x[2]))
            flag = (" [NHẬP KHỐI]" if add >= 1000 or (noise and noise * 2 > add) else "") + (" [AI cùng viết]" if c["ai"] else "")
            print("  %s %s +%d %s%s" % (c["h"][:10], c["day"], add, hide(c["subj"])[:90], flag))

def blame(path, f, n, m=None):
    out = git(path, "blame", "--no-textconv", "--line-porcelain", "-w", "-L", "%d,%d" % (n, m or n), "HEAD", "--", f)
    rows, cur = [], {}
    for ln in lines(out):
        if re.match(r"^[0-9a-f]{40} \d+ \d+", ln): cur = {"h": ln[:10], "n": int(ln.split()[2])}
        elif ln.startswith("author-mail "): cur["mail"] = ln[12:].strip("<>").lower()
        elif ln.startswith("\t"): cur["text"] = ln[1:]; rows.append(cur)
    return rows

def ls(a):
    src, _ = load(); r = pick(src, a.id)
    if r["kind"] == "employer": die("không liệt kê file repo công ty.")
    fs = [f for f in git(r["path"], "ls-tree", "-r", "--name-only", "HEAD").splitlines() if not NOISE.search(f) and not BLOCK.search(f)]
    print("\n".join(hidepath(f) for f in fs[:300]))
    if len(fs) > 300: print("... còn %d file, dùng find để thu hẹp" % (len(fs) - 300))

def find(a):
    src, _ = load(); r = pick(src, a.id); me = set(src["me"]); path = r["path"]
    for pat in a.pattern:
        hits, secret = [], {}
        for ln in git(path, "grep", "-n", "-z", "-I", "-i", "-E", "-e", pat, "HEAD", "--", ok=(0, 1)).split("\n")[:-1]:
            f, n, text = ln.split("\0", 2); f = f.split(":", 1)[1]
            if not NOISE.search(f) and not BLOCK.search(f): hits.append((f, int(n), text))
        print("\n### '%s' trong %s: %d dòng" % (pat, r["id"], len(hits)))
        if r["kind"] == "employer":
            print("Repo công ty: không in đường dẫn hay nội dung."); continue
        if hits and all(DOC.search(h[0]) for h in hits): print("CHỈ CÓ TRONG TÀI LIỆU, chưa thấy trong code: mức cao nhất là 'designed'.")
        elif hits and all(DOC.search(h[0]) or TEST.search(h[0]) for h in hits): print("Chỉ có trong test và tài liệu.")
        order = sorted(hits, key=lambda h: (bool(DOC.search(h[0])), bool(TEST.search(h[0]))))
        for f, n, text in order[:20]:
            b = blame(path, f, n)[0]
            if f not in secret: secret[f] = yaml_secret_lines(lines(git(path, "show", "HEAD:" + f)), f)
            if n in secret[f]: text = "[ĐÃ CHE]"
            print("  %s:%d  %s %s | %s" % (hidepath(f), n, b["h"], "BẠN" if b["mail"] in me else "người khác", hide(text.strip(), f)[:110]))
        if len(hits) > 20: print("  ... còn %d dòng, thu hẹp mẫu tìm" % (len(hits) - 20))
        if not hits or all(DOC.search(h[0]) for h in hits):
            old = git(path, "log", "--no-textconv", "--no-ext-diff", "--no-merges", "--date=short", "--format=%h %ad %aE %s", "-i", "--extended-regexp", "-G", pat, "--", ".", ":(exclude)*.md").splitlines()
            if old:
                print("  TỪNG CÓ trong lịch sử, nay không còn trong code:")
                for ln in old[:6]:
                    h, d, m, s = ln.split(" ", 3); print("    %s %s %s %s" % (h, d, "BẠN" if m.lower() in me else "người khác", hide(s)))

def show(a):
    src, _ = load(); r = pick(src, a.id); me = set(src["me"])
    if r["kind"] == "employer": die("không xem nội dung repo công ty.")
    if BLOCK.search(a.file): die("%s là loại file hay chứa khoá, không mở." % a.file)
    if not re.match(r"^\d+:\d+$", a.range): die("đoạn cần xem viết dạng DAU:CUOI, ví dụ 10:40")
    x, y = map(int, a.range.split(":")); body = lines(git(r["path"], "show", "HEAD:" + a.file)); total = len(body)
    secret = yaml_secret_lines(body, a.file)
    x = max(x, 1); y = min(y, total, x + 119)
    if x > total: die("%s chỉ có %d dòng" % (a.file, total))
    pem = False
    for b in blame(r["path"], a.file, x, y):
        t = b["text"]
        if "PRIVATE KEY-----" in t: pem = "BEGIN" in t; t = "[ĐÃ CHE: private key]"
        elif pem or b["n"] in secret: t = "[ĐÃ CHE]"
        print("%4d %s %-3s | %s" % (b["n"], b["h"], "BẠN" if b["mail"] in me else "-", hide(t, a.file)))

if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"): signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    q = s.add_parser("init"); q.add_argument("--repo", required=True); q.add_argument("--kind", required=True, choices=["public", "private", "employer"])
    q.add_argument("--id"); q.add_argument("--me", nargs="*"); q.add_argument("--hide", nargs="*"); q.add_argument("--ai-ok", action="store_true")
    q = s.add_parser("scan"); q.add_argument("id", nargs="?")
    q = s.add_parser("ls"); q.add_argument("id")
    q = s.add_parser("find"); q.add_argument("id"); q.add_argument("pattern", nargs="+")
    q = s.add_parser("show"); q.add_argument("id"); q.add_argument("file"); q.add_argument("range")
    a = p.parse_args(); {"init": init, "scan": scan, "ls": ls, "find": find, "show": show}[a.cmd](a)
