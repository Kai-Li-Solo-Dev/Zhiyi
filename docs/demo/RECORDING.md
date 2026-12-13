# Recording the README demo

The GIF at the top of the README is a **real run**: real models from your own `zhiyi.toml`, real gates, nothing
mocked. The only change from real time is that waits for the models are shortened, and the first line on screen
says so. [`demo.sh`](demo.sh) is the exact script that was recorded.

## What it shows

One unit (`python_param_types`, from the [dogfood run](../../examples/dogfood-precheck/CASE_STUDY.md)) goes from
its spec to a built module:

1. `check-prep` (KP1) → `architect` → `audit` (KP2b) all pass.
2. `design.md` is changed **after** the audit passed.
3. `build-unit` is **blocked** before the Builder runs: the audit no longer matches the design.
4. The changed design is audited again; `build-unit` (KP3) and `build` (KP4) pass.

This block happens on every run, so the demo does not depend on a model happening to make a mistake.

## Before recording

- Linux (or WSL2) with `bwrap`; `zhiyi doctor` passes with your model slots configured.
- A terminal about **100 columns × 30 rows**, dark theme, a plain prompt.
- Tools: [`asciinema`](https://asciinema.org) (recording), [`agg`](https://github.com/asciinema/agg)
  (cast → GIF), `gifsicle` (size).

Dry run once without recording: `bash docs/demo/demo.sh`. It works in a temporary folder and a temporary data
directory, so it does not touch your products or history.

## Record

```bash
asciinema rec --idle-time-limit 2 --command "bash docs/demo/demo.sh" demo.cast
```

`--idle-time-limit 2` caps every pause (mostly model calls) at 2 seconds. Nothing else is cut.

If a real run goes differently (for example the audit FLAGs the spec), that is the real tool working: either keep
it, or record again. Do not edit the cast.

## Convert

```bash
agg --font-size 16 demo.cast demo.gif
gifsicle -O3 --lossy=80 --colors 128 demo.gif -o docs/demo/zhiyi-demo.gif
ls -lh docs/demo/zhiyi-demo.gif     # aim for under 5 MB
```

## Put it in the README

Replace the `<!-- TODO: … GIF … -->` line in `README.md` and `README.zh-TW.md` with:

```markdown
![One unit from KP1 to KP4, with one gate block (real run, waiting sped up)](docs/demo/zhiyi-demo.gif)
```
