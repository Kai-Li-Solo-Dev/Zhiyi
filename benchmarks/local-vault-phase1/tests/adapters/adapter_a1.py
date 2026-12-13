"""Adapter for group A1 (Zhiyi, hybrid local models). A1 exposes the same API and layout as A, so this runs
A's adapter unchanged against examples/local-vault-hybrid."""
import os, runpy, sys
here = os.path.dirname(os.path.abspath(__file__))
os.environ["A_DIR"] = os.path.normpath(os.path.join(here, "../../../../examples/local-vault-hybrid"))
sys.argv[0] = os.path.join(here, "adapter_a.py")
runpy.run_path(sys.argv[0], run_name="__main__")
