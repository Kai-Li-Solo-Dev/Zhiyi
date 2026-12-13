"""Adapter for group A (Zhiyi). Calls A's own Rust core (md_core / link_core, via a harness main that #[path]-includes
A's core files unchanged) and, for vault, A's own `rust_cli scan` output fed to A's own TypeScript graph_core/search_core,
exactly as A's test_local_vault.ts wires them. Format translation only (A's lowercase keys -> A's own `title` field)."""
import json, os, shutil, subprocess, sys, tempfile
SRC = os.environ.get("A_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../examples/local-vault"))
suite = sys.argv[1]; cases = json.load(sys.stdin); work = tempfile.mkdtemp()
HARNESS = r'''
#[path = "%s/core/link_core.rs"] pub mod link_core;
#[path = "%s/core/md_core.rs"] pub mod md_core;
use std::fs;
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let (mode, dir, n): (&str, &str, usize) = (&a[1], &a[2], a[3].parse().unwrap());
    for i in 0..n {
        let src = fs::read_to_string(format!("{}/{}.md", dir, i)).unwrap();
        let out = match mode {
            "render" => md_core::render_markdown(&src),
            "extract" => {
                let m = link_core::extract_links_and_tags(&src); let mut s = String::new();
                for l in m.links { s.push_str(&format!("L\t{}\t{}\n", l.target, l.display)); }
                for t in m.tags { s.push_str(&format!("T\t{}\n", t)); }
                s
            }
            _ => {
                let old = fs::read_to_string(format!("{}/{}.old", dir, i)).unwrap();
                let new = fs::read_to_string(format!("{}/{}.new", dir, i)).unwrap();
                link_core::rewrite_renamed_links(&src, &old, &new)
            }
        };
        fs::write(format!("{}/{}.out", dir, i), out).unwrap();
    }
}
''' % (SRC, SRC)
def rustc(src_path, out):
    p = subprocess.run(["rustc", "--edition", "2021", "-O", "-A", "warnings", src_path, "-o", out], capture_output=True, text=True)
    if p.returncode: sys.exit("rustc failed: " + p.stderr[-2000:])
def rust(mode, items):
    h = os.path.join(work, "harness.rs"); open(h, "w").write(HARNESS); b = os.path.join(work, "harness"); rustc(h, b)
    d = os.path.join(work, "io"); os.makedirs(d)
    for i, it in enumerate(items):
        open(f"{d}/{i}.md", "w").write(it[0])
        if mode == "rename": open(f"{d}/{i}.old", "w").write(it[1]); open(f"{d}/{i}.new", "w").write(it[2])
    subprocess.run([b, mode, d, str(len(items))], check=True, timeout=120)
    return [open(f"{d}/{i}.out").read() for i in range(len(items))]
out = []
try:
    if suite == "render":
        out = [{"html": h} for h in rust("render", [(c["markdown"],) for c in cases])]
    elif suite == "extract":
        for r in rust("extract", [(c["markdown"],) for c in cases]):
            ls = [l.split("\t") for l in r.splitlines()]
            out.append({"links": [[x[1], x[2]] for x in ls if x[0] == "L"], "tags": [x[1] for x in ls if x[0] == "T"]})
    elif suite == "rename":
        items, idx = [], []
        for ci, c in enumerate(cases):
            for t, b in c["notes"].items(): items.append((b, c["old"], c["new"])); idx.append((ci, t))
        res = rust("rename", items); out = [{"notes": {}} for _ in cases]
        for (ci, t), body in zip(idx, res): out[ci]["notes"][t] = body
    else:
        cli = os.path.join(work, "rust_cli"); rustc(os.path.join(SRC, "rust_cli.rs"), cli)
        for ci, c in enumerate(cases):
            vd = os.path.join(work, f"vault{ci}"); os.makedirs(vd)
            for t, b in c["notes"].items(): open(os.path.join(vd, t + ".md"), "w").write(b)
            c["dir"] = vd
        inp = os.path.join(work, "in.json"); json.dump(cases, open(inp, "w")); h = os.path.join(work, "h.ts")
        open(h, "w").write(f'''
import {{ readFileSync }} from "node:fs";
import {{ execFileSync }} from "node:child_process";
import {{ buildVaultGraph, findOrphansAndBroken, summarizeVault }} from {json.dumps(SRC + "/core/graph_core.ts")};
import {{ searchNotes, filterByTag }} from {json.dumps(SRC + "/core/search_core.ts")};
const cs = JSON.parse(readFileSync({json.dumps(inp)}, "utf8"));
const out = cs.map((c: any) => {{ try {{
  const notes: any[] = JSON.parse(execFileSync({json.dumps(cli)}, ["scan", c.dir], {{ encoding: "utf8" }}));
  const T: any = {{}}; for (const n of notes) T[n.key] = n.title; const t = (k: string) => T[k] ?? k;
  const g = buildVaultGraph(notes); const d = findOrphansAndBroken(notes, g); const s = summarizeVault(notes, g);
  const outgoing: any = {{}}, backlinks: any = {{}};
  for (const n of notes) {{ outgoing[n.title] = (g.outgoing[n.key] ?? []).map(t); backlinks[n.title] = (g.backlinks[n.key] ?? []).map(t); }}
  const sr: any = {{}}; for (const q of c.queries) sr[q] = searchNotes(notes, q).map((h: any) => t(h.key));
  const tf: any = {{}}; for (const x of c.tags) tf[x] = filterByTag(notes, x).map((n: any) => t(n.key));
  return {{ outgoing, backlinks, orphans: d.orphans.map(t), broken: d.broken.map((b: any) => [t(b.source), b.target]),
           note_count: s.note_count, tags: s.tag_counts, search: sr, tagfilter: tf }};
}} catch (e: any) {{ return {{ error: String(e?.message ?? e) }}; }} }});
console.log(JSON.stringify(out));
''')
        p = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", h], capture_output=True, text=True)
        if p.returncode: sys.exit("ts harness failed: " + p.stderr[-2000:])
        out = json.loads(p.stdout)
    print(json.dumps(out))
finally:
    shutil.rmtree(work, ignore_errors=True)
