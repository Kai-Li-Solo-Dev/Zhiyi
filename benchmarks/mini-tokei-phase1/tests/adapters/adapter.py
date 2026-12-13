"""Adapter: `adapter.py <group> <suite>` with JSON cases on stdin (see check.py).
Builds tiny native harnesses that call each group's OWN functions. Translation only: no logic of ours."""
import json, os, subprocess, sys, tempfile, shutil, pathlib
GROUP, SUITE = sys.argv[1], sys.argv[2]
cases = json.load(sys.stdin)
_BENCH = pathlib.Path(__file__).resolve().parents[2]
ZHIYI = os.environ.get("ZHIYI_REPO", str(_BENCH.parents[1]))
G = {
 "A": {"go_files": [f"{ZHIYI}/examples/mini-tokei/core/ignore_core.go"], "go_pkg": "main",
       "rs": f"{ZHIYI}/examples/mini-tokei/core/count_core.rs", "ts": f"{ZHIYI}/examples/mini-tokei/core/report_core.ts"},
 "B": {"go_dir": os.environ.get("B_DIR", str(_BENCH / "baseline-b")) + "/go/ignore", "go_pkg": "ignore",
       "rs": os.environ.get("B_DIR", str(_BENCH / "baseline-b")) + "/rust/src/lib.rs",
       "ts": os.environ.get("B_DIR", str(_BENCH / "baseline-b")) + "/ts/aggregate.ts"},
}
_C = os.environ.get("C_DIR", str(_BENCH / "baseline-c")) + "/units"
G["C"] = {"go_dir": _C + "/ignore_core", "go_pkg": "ignorecore", "rs": _C + "/count_core/src/lib.rs", "ts": _C + "/report_core/report_core.ts"}
cfg = G[GROUP]
work = tempfile.mkdtemp()

def go_gitignore():
    inp = os.path.join(work, "in.json"); json.dump(cases, open(inp, "w"))
    if cfg["go_pkg"] == "main":   # A: functions live in package main; copy the core file next to our main
        for f in cfg["go_files"]: shutil.copy(f, work)
        body = """
	var rules []IgnoreRule
	for _, l := range strings.Split(c.Gitignore, "\\n") { rules = append(rules, ParseIgnoreRule(l)) }
	for _, f := range c.Files { if IsIgnored(rules, f, false) { ign = append(ign, f) } }"""
        imp = ""
    elif cfg["go_pkg"] == "ignorecore":   # C: ParseIgnoreFile(content) + IsIgnored(rules, path, isDir)
        shutil.copytree(cfg["go_dir"], os.path.join(work, "ignorecore"), ignore=shutil.ignore_patterns("cmd", "go.mod", "*_test.go"))
        body = """
	rules := ignorecore.ParseIgnoreFile(c.Gitignore)
	for _, f := range c.Files { if ignorecore.IsIgnored(rules, f, false) { ign = append(ign, f) } }"""
        imp = '"h/ignorecore"'
    else:                         # B: package ignore with Parse(content).IsIgnored(path, isDir)
        shutil.copytree(cfg["go_dir"], os.path.join(work, "ignore"))
        for t in pathlib.Path(work, "ignore").glob("*_test.go"): t.unlink()
        body = """
	m := ignore.Parse(c.Gitignore)
	for _, f := range c.Files { if m.IsIgnored(f, false) { ign = append(ign, f) } }"""
        imp = '"h/ignore"'
    open(os.path.join(work, "go.mod"), "w").write("module h\n\ngo 1.22\n")
    open(os.path.join(work, "zz_harness.go"), "w").write(f"""package main
import ("encoding/json"; "os"; "strings"; {imp})
var _ = strings.Split
type C struct {{ Gitignore string `json:"gitignore"`; Files []string `json:"files"` }}
func main() {{
	var cs []C; b, _ := os.ReadFile(os.Args[1]); json.Unmarshal(b, &cs)
	out := []map[string][]string{{}}
	for _, c := range cs {{
		ign := []string{{}}{body}
		out = append(out, map[string][]string{{"ignored": ign}})
	}}
	json.NewEncoder(os.Stdout).Encode(out)
}}
""")
    p = subprocess.run(["go", "run", ".", inp], cwd=work, capture_output=True, text=True, env=dict(os.environ, GOFLAGS="-mod=mod", GOTOOLCHAIN="local"))
    if p.returncode: sys.exit("go harness failed: " + p.stderr[-1500:])
    return json.loads(p.stdout)

def rust_count():
    d = os.path.join(work, "cases"); os.makedirs(d)
    for i, c in enumerate(cases):
        open(os.path.join(d, f"{i}.src"), "w", newline="").write(c["source"])
        open(os.path.join(d, f"{i}.style"), "w").write(c["style"])
    if GROUP in ("A", "C"):
        syn = 'let syn = core::detect_syntax(match style.as_str() { "c" => "c", "c_nested" => "rs", _ => "py" }).expect("syntax");\n        let r = core::count_source(&src, &syn);'
    else:
        syn = 'let lang = core::language_for_path(match style.as_str() { "c" => "a.c", "c_nested" => "a.rs", _ => "a.py" }).expect("lang");\n        let r = core::count(&src, &lang.syntax);'
    open(os.path.join(work, "h.rs"), "w").write(f"""#[path = "{cfg['rs']}"]
#[allow(dead_code)]
mod core;
fn main() {{
    let n = {len(cases)};
    for i in 0..n {{
        let src = std::fs::read_to_string(format!("{d}/{{}}.src", i)).unwrap();
        let style = std::fs::read_to_string(format!("{d}/{{}}.style", i)).unwrap();
        {syn}
        println!("{{}} {{}} {{}} {{}}", r.lines, r.blanks, r.comments, r.code);
    }}
}}
""")
    p = subprocess.run(["rustc", "--edition", "2021", "-A", "warnings", "h.rs", "-o", "h"], cwd=work, capture_output=True, text=True)
    if p.returncode: sys.exit("rust harness failed: " + p.stderr[-1500:])
    out = subprocess.run([os.path.join(work, "h")], capture_output=True, text=True).stdout.split("\n")
    res = []
    for l in out[:len(cases)]:
        a, b, c_, d_ = map(int, l.split()); res.append({"lines": a, "blanks": b, "comments": c_, "code": d_})
    return res

def ts_agg():
    inp = os.path.join(work, "in.json"); json.dump(cases, open(inp, "w"))
    if GROUP in ("A", "C"):
        call = "const rows = M.aggregateByLanguage(c.files.map((f: any) => ({ language: f.language, blanks: f.blanks, comments: f.comments, code: f.code, lines: f.lines })));\n    return { languages: rows.map((r: any) => ({ ...r, share_bps: r.code_share_bps })) };"
    else:
        call = "const s = M.aggregate(c.files);\n    return { languages: s.languages.map((r: any) => ({ ...r, share_bps: r.codeShareBp })) };"
    h = os.path.join(work, "h.ts")
    open(h, "w").write(f"""import {{ readFileSync }} from "node:fs";
import {{ pathToFileURL }} from "node:url";
const M: any = await import(pathToFileURL({json.dumps(cfg['ts'])}).href);
const cs = JSON.parse(readFileSync({json.dumps(inp)}, "utf8"));
const out = cs.map((c: any) => {{ try {{
    {call}
  }} catch (e: any) {{ return {{ error: String(e?.message ?? e) }}; }} }});
console.log(JSON.stringify(out));
""")
    p = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", h], capture_output=True, text=True)
    if p.returncode: sys.exit("ts harness failed: " + p.stderr[-1500:])
    return json.loads(p.stdout)

try:
    print(json.dumps({"gitignore": go_gitignore, "count": rust_count, "agg": ts_agg}[SUITE]()))
finally:
    shutil.rmtree(work, ignore_errors=True)
