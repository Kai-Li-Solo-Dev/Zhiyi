"""`python -m zhiyi ...` runs the same CLI as the `zhiyi` command."""
import sys

from zhiyi.cli.main import main

if __name__ == "__main__":
    sys.argv[0] = "zhiyi"
    main()
