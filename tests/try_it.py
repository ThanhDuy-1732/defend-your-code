#!/usr/bin/env python3
"""Tự chạy thử defend-your-code trên repo mẫu bịa hoàn toàn. Không đụng repo thật.
   python3 try_it.py            chạy hết rồi xoá
   python3 try_it.py --keep DIR giữ repo, khai báo và đề mẫu trong DIR để thử skill"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "scripts"
keep = Path(sys.argv[2]).expanduser().resolve() if sys.argv[1:2] == ["--keep"] and len(sys.argv) > 2 else None
if keep and keep.exists() and any(keep.iterdir()): sys.exit("DỪNG: %s đã có file" % keep)
W = keep or Path(tempfile.mkdtemp(prefix="defend-")); W.mkdir(parents=True, exist_ok=True)
R, H = W / "shop-queue", W / "home"; H.mkdir(); J = "src/main/java/demo/"
ENV = dict(os.environ, CV_PROOF_HOME=str(H), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", PYTHONIOENCODING="utf-8",
           GIT_AUTHOR_NAME="Lan Demo", GIT_AUTHOR_EMAIL="lan@example.com", GIT_COMMITTER_NAME="Lan Demo", GIT_COMMITTER_EMAIL="lan@example.com")
passed = failed = 0
def commit(msg, files):
    for f, t in files.items(): p = R / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8")
    subprocess.run(["git", "-C", str(R), "add", "-A"], check=True, env=ENV); subprocess.run(["git", "-C", str(R), "commit", "-q", "-m", msg], check=True, env=ENV)
def run(script, *args, day="2026-12-30", home=None):
    p = subprocess.run([sys.executable, str(S / script), *map(str, args)], env=dict(ENV, DYC_TODAY=day, CV_PROOF_HOME=str(home or H)), capture_output=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr
def ok(name, cond, out=""):
    global passed, failed
    if cond: passed += 1; print("ĐẠT ", name)
    else: failed += 1; print("HỎNG", name, "\n", out)

R.mkdir(); subprocess.run(["git", "init", "-q", "-b", "main", str(R)], check=True, env=ENV)
PUB = "class OutboxPublisher {\n  @Channel(\"orders\") Emitter<String> emitter; // RabbitMQ\n  @Scheduled(every = \"2s\")\n  void publish() {\n    for (OutboxEvent e : OutboxEvent.unsent(100)) {\n      emitter.send(e.payload);\n      e.sent = true;\n    }\n  }\n}\n"
commit("feat: orders and outbox", {"README.md": "# shop-queue\nDemo app, HEAD office\n", J + "OutboxPublisher.java": PUB,
    J + "OrderService.java": "class OrderService {\n  @Transactional\n  Order create(Order o) {\n    em.persist(o);\n    em.persist(new OutboxEvent(\"order.created\", o.id));\n    return o;\n  }\n}\n"})
commit("feat: retry\n\nCo-Authored-By: Claude <noreply@example.com>", {J + "OrderConsumer.java": "class OrderConsumer {\n  @Incoming(\"orders\")\n  @Retry(maxRetries = 3)\n  void on(String m) { handle(m); } // failed -> dead letter queue\n}\n"})

c, o = run("book.py", "due"); ok("chưa khai báo vẫn mở được sổ", c == 0 and "0 chủ đề" in o, o)
run("safe_git.py", "init", "--repo", R, "--kind", "public", "--me", "lan＠example.com")
c, o = run("safe_git.py", "scan", "shop-queue"); ok("email có ＠ toàn chiều rộng vẫn nhận ra commit", "của bạn 2" in o, o)
c, o = run("safe_git.py", "ls", "shop-queue"); ok("ls liệt kê file", c == 0 and J + "OrderService.java" in o, o)
c, o = run("book.py", "due"); ok("due cho biết repo đã khai báo", "shop-queue (public)" in o, o)
plan = {"mix": "vi+en", "questions": [
  {"topic": "gioi-thieu", "type": "pitch", "lang": "en", "repo": "shop-queue", "anchor": "README.md:1", "q": "Walk me through this project in about a minute.",
   "points": ["nhận đơn hàng và lưu vào database", "phát sự kiện đơn hàng sang RabbitMQ", "nói rõ là dự án tập, chưa có người dùng thật"]},
  {"topic": "outbox-vi-sao", "type": "why", "lang": "vi", "repo": "shop-queue", "anchor": J + "OrderService.java:5", "q": "Vì sao lưu sự kiện vào bảng rồi mới gửi, mà không gửi thẳng sang RabbitMQ khi tạo đơn?",
   "points": ["đơn và sự kiện nằm trong cùng transaction", "gửi thẳng có thể lưu được đơn mà mất message, hoặc ngược lại"]},
  {"topic": "outbox-gui-lai", "type": "break", "lang": "vi", "repo": "shop-queue", "anchor": J + "OutboxPublisher.java:6", "q": "Gửi message xong mà ứng dụng chết trước khi đánh dấu đã gửi thì chuyện gì xảy ra?",
   "points": ["message được gửi lại ở lần quét sau", "bên nhận phải chịu được trùng", "code hiện chưa chống trùng ở bên nhận"]},
  {"topic": "nhieu-instance", "type": "change", "lang": "en", "repo": "shop-queue", "anchor": J + "OutboxPublisher.java:3", "q": "Now you run three instances of this service. What breaks first?",
   "points": ["cả ba instance cùng quét bảng nên gửi trùng", "cần khoá dòng hoặc chỉ một instance được quét"]},
  {"topic": "retry-ai-viet", "type": "own", "lang": "vi", "repo": "shop-queue", "anchor": J + "OrderConsumer.java:3", "q": "Phần thử lại khi xử lý lỗi có AI cùng viết. Bạn đã kiểm nó thế nào?",
   "points": ["thử lại tối đa 3 lần rồi vào dead letter queue", "nêu được một cách đã kiểm, hoặc thừa nhận chưa kiểm"]}]}
F = W / "de.json"
def try_plan(p, **k): F.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8"); return run("book.py", "plan", F, **k)
def bad(name, want, fn):
    p = json.loads(json.dumps(plan)); fn(p["questions"]); c, o = try_plan(p); ok("bắt được: " + name, c == 1 and want in o, o)
bad("anchor không có thật", "không có trong code", lambda q: q[1].update(anchor=J + "OrderService.java:99"))
bad("không có đáp án chốt trước", "2 tới 4 ý", lambda q: q[1].update(points=[]))
bad("buổi song ngữ chỉ có tiếng Việt", "song ngữ", lambda q: [x.update(lang="vi") for x in q])
bad("câu hỏi lộ tên file", "lộ tên file", lambda q: q[2].update(q="OutboxPublisher.java làm gì?"))
bad("không có code mà không ghi dựa vào đâu", "basis", lambda q: q[0].update(repo="-", anchor=""))
c, o = try_plan(plan); sid = "2026-12-30-1"; ok("đề mẫu được chốt", c == 0 and sid in o and "transaction" not in o, o)
c, o = run("book.py", "next", sid); print(o); ok("next chỉ in câu hỏi", "Walk me" in o and "RabbitMQ" not in o, o)
c, o = run("book.py", "key", sid, 3); print(o); ok("key in đáp án và chỗ trong code", "OutboxPublisher.java:6" in o and "chống trùng" in o, o)
for q, v, extra in ((1, 3, []), (2, 4, []), (3, 3, ["--wrong", "--miss", "nói mỗi message chỉ gửi đúng một lần"]), (4, 0, ["--miss", "chưa biết ba instance cùng quét bảng"]), (5, 2, ["--miss", "chưa nói đã kiểm thế nào"])):
    c, o = run("book.py", "score", sid, q, v, *extra)
    if q == 3: ok("nói sai so với code thì tối đa 1 điểm", "1/4" in o, o)
c, o = run("book.py", "score", sid, 1, 4); ok("không chấm lại câu đã chấm", c != 0, o)
c, o = run("book.py", "next", sid); ok("hết câu", "HẾT CÂU" in o, o)
c, o = run("book.py", "due"); ok("cùng ngày chưa hỏi lại", "hỏi lại: 0" in o, o)
c, o = run("book.py", "due", day="2026-12-31"); print(o); ok("hôm sau hỏi lại hai câu yếu", "hỏi lại: 2" in o and "outbox-gui-lai" in o and "TỪNG NÓI SAI" in o, o)
c, o = try_plan(plan, day="2026-12-31"); ok("bắt được: hỏi lại y nguyên câu cũ", c == 1 and "đổi góc hỏi" in o, o)
p2 = json.loads(json.dumps(plan))
for q, t in zip(p2["questions"], ("Pitch this project to a hiring manager.", "Bỏ bảng sự kiện đi thì hỏng gì?", "Khách báo một đơn bị xử lý hai lần. Bạn tìm ở đâu trước?", "How would you stop two workers from sending the same event?", "Message lỗi lần thứ tư thì đi đâu?")): q["q"] = t
c, o = try_plan(p2, day="2027-01-06"); ok("đổi góc hỏi thì được", c == 0, o)
for q, v in ((1, 3), (2, 3), (3, 3), (4, 2), (5, 3)): run("book.py", "score", "2027-01-06-1", q, v, day="2027-01-06")
c, o = run("book.py", "report", day="2027-01-06"); print(o); ok("hai ngày đạt 3 trở lên thì vững", "Vững: 2/5" in o and "1 > 3" in o, o)
commit("fix: publish smaller batches", {J + "OutboxPublisher.java": PUB.replace("100", "50")})
c, o = run("book.py", "due", day="2027-01-07"); ok("code đổi thì hỏi lại ngay", "code đã đổi" in o and "outbox-gui-lai" in o and "- gioi-thieu" not in o, o)
(H / ".cv-proof").mkdir(); (H / ".cv-proof/evidence.json").write_text(json.dumps({"claims": [{"id": "C01", "verdict": "proven", "text_vi": "API đơn hàng"}, {"id": "C04", "verdict": "proven", "ai_assisted": True, "text_vi": "Retry và dead letter queue"}, {"id": "C08", "verdict": "missing", "text": "x"}]}), encoding="utf-8")
c, o = run("book.py", "due", day="2027-01-07"); ok("đọc evidence.json, ưu tiên phần AI cùng viết", "C04" in o and o.index("C04") < o.index("C01") and "C08" not in o, o)
E = W / "home-cty"; E.mkdir(); run("safe_git.py", "init", "--repo", R, "--kind", "employer", "--id", "shop-queue", "--ai-ok", "--me", "lan@example.com", home=E)
c, o = try_plan(plan, home=E); ok("không lấy code công ty làm đáp án", c != 0 and "repo công ty" in o, o)
E2 = W / "home-2"; (E2 / ".cv-proof").mkdir(parents=True); shutil.copy(H / ".defend-your-code/sources.json", E2 / ".cv-proof/sources.json")
c, o = run("safe_git.py", "find", "shop-queue", "outbox", home=E2); ok("dùng lại khai báo của cv-proof", c == 0 and "BẠN" in o, o)
import importlib.util
sp = importlib.util.spec_from_file_location("sg", S / "safe_git.py"); sg = importlib.util.module_from_spec(sp); sp.loader.exec_module(sg)
for line, path in (("password=${DB_PASSWORD:hunter22}", "a.properties"), ("pwd: ${PW:-hunter22}", "a.yml"), ('x = "${db.password:hunter22}"', "A.java"),
                   ("<password>hunter22</password>", "pom.xml"), ('<add key="ApiKey" value="hunter22"/>', "web.config"), ("DB_PASSWORD=hunter22", "prod.env")):
    ok("che: " + line, "hunter22" not in sg.hide(line, path), sg.hide(line, path))
ok("tham chiếu biến không bị che", sg.hide("password=${DB_PASSWORD}", "a.properties") == "password=${DB_PASSWORD}")
ok("chặn file khoá", all(sg.BLOCK.search(f) for f in ("prod.env", "a/x.env.local", "main.tfvars", "terraform.tfstate.backup")))
sg.TERMS[:] = ["Acme"]; ok("che tên trong --hide", "acme" not in sg.hide("client acme").lower())
sg.TERMS = ["Acme", "Acme Corp"]
ok("tên trong mật khẩu không làm lọt phần còn lại", "2024" not in sg.hide("password=Acme2024!", "a.properties"), sg.hide("password=Acme2024!", "a.properties"))
ok("từ dài che trước", "Corp" not in sg.hide("Acme Corp"), sg.hide("Acme Corp"))
for line in ("<password><![CDATA[hunter22]]></password>", '<add value="hunter22" key="ApiKey"/>', '<property name="db.password" type="s" value="hunter22"/>'):
    ok("che: " + line, "hunter22" not in sg.hide(line, "a.xml"), sg.hide(line, "a.xml"))
ok("đường dẫn che khoá, giữ tên dài", "ghp_" not in sg.hidepath("a/ghp_%s.txt" % ("x" * 24)) and sg.hidepath("a/%s.java" % ("Ab" * 30)).endswith("Ab.java"))
sg.TERMS = None; (H / "t").mkdir(); (H / "t/s.json").write_text('{"hide": ["Zeta"]}', encoding="utf-8"); sg.MINE = H / "t/s.json"
ok("chưa gọi load() vẫn che tên", "Zeta" not in sg.hide("Zeta"))
sg.TERMS = []  # mỗi quy tắc một dòng, để mất quy tắc nào là thấy ngay
for name, line, secret in (("khoá riêng", "-----BEGIN RSA PRIVATE KEY----- MIIabc", "MIIabc"), ("token", "t = ghp_" + "a" * 24, "a" * 24),
        ("mật khẩu trong URL", "postgres://u:hunter22@db/x", "hunter22"), ("mật khẩu trong nháy", 'password = "hunter22"', "hunter22"),
        ("chuỗi hex dài", "h = " + "0af9" * 10, "0af9" * 10), ("chuỗi base64 dài", "k = " + "QmFz" * 14, "QmFz" * 14),
        ("email", "mail nguyen.van@example.com", "nguyen.van"), ("CDATA có dấu <", "<password><![CDATA[hun<ter22]]></password>", "ter22"),
        ("thẻ chưa đóng", '<property name="db.password" value="hunter22"', "hunter22"),
        ("thuộc tính ở dòng nối", 'name="db.password" value="hunter22" />', "hunter22")):
    ok("che " + name, secret not in sg.hide(line, "A.java"), sg.hide(line, "A.java"))
sg.TERMS = ["boss@acme.vn"]; ok("--hide là email vẫn che", "acme" not in sg.hide("hỏi boss@acme.vn"), sg.hide("hỏi boss@acme.vn"))
M = W / "pwned"; c, o = run("safe_git.py", "find", "shop-queue", "--", "--open-files-in-pager=touch %s;" % M); ok("mẫu tìm không chạy được lệnh", not M.exists(), o)
ok("repo không bị thay đổi", not subprocess.run(["git", "-C", str(R), "status", "--porcelain"], env=ENV, capture_output=True).stdout)

# --- che thêm khoá, và repo công ty nằm ở chỗ khác ---
sg.TERMS = []
for k in ("encryption_key", "auth-key", "signing.key", "master_key", "accountKey", "SHARED_KEY", "db.pass", "DB_PASS", "passphrase"):
    ok("che tên " + k, "hunter22" not in sg.hide(k + "=hunter22", "a.properties"), sg.hide(k + "=hunter22", "a.properties"))
for line in ("compass=north22", "bypass=always", "passenger=3"):
    ok("không che nhầm: " + line, sg.hide(line, "a.properties") == line, sg.hide(line, "a.properties"))
X = Path(tempfile.mkdtemp(prefix="defend-sec-")); PW, PW2 = "khong-phai" + "-mat-khau-that", "bi" + "-mat-thu-hai"
def g(d, *a): subprocess.run(["git", "-C", str(d), *a], check=True, env=ENV, capture_output=True)
def home(name, *repos):  # sources.json do bản cũ ghi: không có "identity"
    h = X / name; (h / ".defend-your-code").mkdir(parents=True)
    if repos: (h / ".defend-your-code/sources.json").write_text(json.dumps({"me": ["lan@example.com"], "hide": [], "repos": [{"id": i, "path": str(p), "kind": k, "ai_ok": False} for i, p, k in repos]}), encoding="utf-8")
    return h
R2 = X / "cong-ty"; R2.mkdir(); g(R2, "init", "-q")
(R2 / "a.yml").write_text("db:\n  pass: %s\nencryption_key: %s\nclient_secret: |\n  %s\nport: 8080\n" % (PW, PW, PW), encoding="utf-8")
(R2 / "b.yml").write_text("# x\u2028y\fz\napi_key: !!str |\n  %s\ntoken: &t >-\n  %s\nsecret:\n  %s\ndb_password: \"abc\n  %s\"\nport: 9090\n" % (PW2, PW2, PW2, PW2), encoding="utf-8")
(R2 / "n.txt").write_text("hello\fagain\n", encoding="utf-8"); (R2 / ".gitattributes").write_text("*.txt diff=x\n", encoding="utf-8")
g(R2, "add", "-A"); g(R2, "commit", "-q", "-m", "init"); g(R2, "config", "diff.x.textconv", "touch '%s'; cat" % (X / "ran"))
g(X, "clone", "-q", str(R2), str(X / "ban-sao")); g(R2, "worktree", "add", "-q", "-b", "wt", str(X / "worktree"))
g(X, "clone", "-q", "--depth", "1", R2.as_uri(), str(X / "nong"))
R4 = X / "khac-han"; R4.mkdir(); g(R4, "init", "-q"); (R4 / "n.txt").write_text("rieng\n", encoding="utf-8"); g(R4, "add", "-A"); g(R4, "commit", "-q", "-m", "khac")

H3 = home("h3"); run("safe_git.py", "init", "--repo", R2, "--kind", "private", "--id", "repo", "--me", "lan@example.com", home=H3)
c, o = run("safe_git.py", "show", "repo", "a.yml", "1:9", home=H3); c2, o2 = run("safe_git.py", "find", "repo", "khong-phai", home=H3)
ok("che pass, encryption_key và khối YAML khi show và find", PW not in o + o2 and "8080" in o and "a.yml" in o2, o + o2)
c, o = run("safe_git.py", "show", "repo", "b.yml", "1:20", home=H3); c2, o2 = run("safe_git.py", "find", "repo", "mat-thu", home=H3)
ok("che khối có thẻ, neo, giá trị xuống dòng, kể cả khi có ký tự ngắt dòng lạ", PW2 not in o + o2 and "9090" in o and "b.yml" in o2, o + o2)
c, o = run("safe_git.py", "show", "repo", "n.txt", "1:1", home=H3); ok("không chạy textconv của repo", "hello" in o and not (X / "ran").exists(), o)
def yml(n, f="n.txt"): return {"mix": "vi", "questions": [dict(topic="t-%d" % i, type=t, lang="vi", repo="repo", anchor="%s:%d" % (f, n), q="Câu %d?" % i, points=["a", "b"]) for i, t in enumerate(("pitch", "flow", "why"))]}
c, o = try_plan(yml(1), home=H3); c2, o2 = try_plan(yml(2), home=H3); ok("số dòng của anchor đếm giống git", c == 0 and c2 == 1 and "không có trong code" in o2, o + o2)

H2 = home("h2"); run("safe_git.py", "init", "--repo", R2, "--kind", "employer", "--id", "cty", "--me", "lan@example.com", home=H2)
for name, d in (("tên khác", R2), ("bản clone", X / "ban-sao"), ("worktree", X / "worktree"), ("clone nông", X / "nong")):
    c, o = run("safe_git.py", "init", "--repo", d, "--kind", "private", "--id", "khac", home=H2); ok("repo công ty không khai lại được là private: " + name, c != 0 and "công ty" in o, o)
c, o = run("safe_git.py", "init", "--repo", R4, "--kind", "private", "--id", "cty", home=H2); ok("trùng tên không ghi đè repo công ty", c != 0, o)
c, o = run("safe_git.py", "init", "--repo", R4, "--kind", "private", home=H2); ok("repo khác hẳn vẫn khai được", c == 0, o)

H5 = home("h5", ("cty", R2, "employer"), ("repo", X / "ban-sao", "private"), ("khac-han", R4, "private"))
for args in (("show", "repo", "n.txt", "1:1"), ("find", "repo", "hello"), ("ls", "repo"), ("scan", "repo")):
    c, o = run("safe_git.py", *args, home=H5); ok("khai báo cũ có bản clone của repo công ty: %s bị chặn" % args[0], c != 0 and "hello" not in o and "n.txt" not in o, o)
c, o = try_plan(yml(1), home=H5); ok("khai báo cũ có bản clone: không ra đề từ code đó", c != 0 and "công ty" in o, o)
c, o = run("safe_git.py", "show", "khac-han", "n.txt", "1:1", home=H5); ok("khai báo cũ: repo khác vẫn đọc bình thường", c == 0 and "rieng" in o, o)
c, o = run("book.py", "due", home=H5); ok("khai báo cũ: sổ điểm vẫn mở được", c == 0 and "khac-han (private)" in o, o)
H6 = home("h6", ("khac-han", R4, "private")); c, o = run("safe_git.py", "show", "khac-han", "n.txt", "1:1", home=H6); ok("khai báo cũ không có repo công ty: không đổi gì", c == 0 and "rieng" in o, o)
H7 = home("h7", ("cty", X / "da-xoa", "employer"), ("khac-han", R4, "private"))
c, o = run("safe_git.py", "show", "khac-han", "n.txt", "1:1", home=H7); ok("khai báo cũ mà repo công ty đã mất: dừng, không đoán", c != 0 and "không kiểm được" in o, o)
shutil.rmtree(X, ignore_errors=True)

if keep:  # cất đáp án sang một bên để skill phải tự làm lại từ đầu
    A = W / "dap-an"; A.mkdir(); (H / ".defend-your-code").rename(A / "defend-data"); F.rename(A / "de.json")
    for d in (H / ".cv-proof", E, E2): shutil.rmtree(d)
print("\n%d đạt, %d hỏng" % (passed, failed)); print("Giữ ở %s" % W if keep else "Đã xoá repo mẫu")
if not keep: shutil.rmtree(W, ignore_errors=True)
sys.exit(1 if failed else 0)
