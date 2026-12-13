"""關鍵點（薄轉發門面）：將四道檢查點拆分於 kp_prep / kp_design / kp_precheck / kp_build，維持 100% 向下相容。"""
import sys
from pathlib import Path

from zhiyi import data_dir  # noqa: F401
from zhiyi.config import msg
from zhiyi.metrics import complexity  # noqa: F401
from zhiyi.pipeline import exam, function_list, passed_functions  # noqa: F401
from zhiyi.pipeline.kp_build import *  # noqa: F401,F403
from zhiyi.pipeline.kp_design import *  # noqa: F401,F403
from zhiyi.pipeline.kp_precheck import *  # noqa: F401,F403
from zhiyi.pipeline.kp_prep import *  # noqa: F401,F403

THIS_DIR = Path(__file__).resolve().parent


def main():
    if len(sys.argv) < 3:
        sys.exit(
            msg("usage:\n", "用法：\n") +
            msg("  python3 -m zhiyi.pipeline.keypoints check-prep <folder>\n"
                "  python3 -m zhiyi.pipeline.keypoints compare-save <folder> <function> <draft A> <draft B>\n"
                "  python3 -m zhiyi.pipeline.keypoints scaffold-prompts <folder>\n"
                "  python3 -m zhiyi.pipeline.keypoints check-design <folder>\n"
                "  python3 -m zhiyi.pipeline.keypoints check-send <prompt file> <cases file>\n"
                "  python3 -m zhiyi.pipeline.keypoints check-build <folder>\n"
                "  python3 -m zhiyi.pipeline.keypoints precheck-all <folder>\n"
                "  python3 -m zhiyi.pipeline.keypoints post-check <folder>",
                "  python3 -m zhiyi.pipeline.keypoints check-prep <資料夾>\n"
                "  python3 -m zhiyi.pipeline.keypoints compare-save <資料夾> <函式名> <草稿A> <草稿B>\n"
                "  python3 -m zhiyi.pipeline.keypoints scaffold-prompts <資料夾>\n"
                "  python3 -m zhiyi.pipeline.keypoints check-design <資料夾>\n"
                "  python3 -m zhiyi.pipeline.keypoints check-send <prompt檔> <cases檔>\n"
                "  python3 -m zhiyi.pipeline.keypoints check-build <資料夾>\n"
                "  python3 -m zhiyi.pipeline.keypoints precheck-all <資料夾>\n"
                "  python3 -m zhiyi.pipeline.keypoints post-check <資料夾>")
        )
    cmd = sys.argv[1]
    try:
        if cmd == "check-prep":
            print(check_prep(sys.argv[2]))
        elif cmd == "compare-save":
            if len(sys.argv) != 6:
                sys.exit(msg("usage: python3 -m zhiyi.pipeline.keypoints compare-save <folder> <function> <draft A> <draft B>",
                             "用法：python3 -m zhiyi.pipeline.keypoints compare-save <資料夾> <函式名> <草稿A> <草稿B>"))
            print(compare_save(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]))
        elif cmd == "scaffold-prompts":
            print(scaffold_prompts(sys.argv[2]))
        elif cmd == "check-design":
            print(check_design(sys.argv[2]))
        elif cmd == "check-send":
            if len(sys.argv) != 4:
                sys.exit(msg("usage: python3 -m zhiyi.pipeline.keypoints check-send <prompt file> <cases file>",
                             "用法：python3 -m zhiyi.pipeline.keypoints check-send <prompt檔> <cases檔>"))
            print(check_single_send(sys.argv[2], sys.argv[3]))
        elif cmd == "check-build":
            print(check_ready_to_build(sys.argv[2]))
        elif cmd == "needs-rebuild":
            for fn_name in list_needs_rebuild(sys.argv[2]):
                print(fn_name)
        elif cmd == "precheck-all":
            print(precheck_all(sys.argv[2]))
        elif cmd == "post-check":
            info = check_post_drift(sys.argv[2])
            for l in info["lines"]:
                print(l)
            if info["over_limit"]:
                print(diagnose_failure(sys.argv[2], [], info))
                sys.exit(1)
            print(msg("PASS post-check (everything within the simplicity limits)", "PASS post-check（全數在簡單分數線內）"))
        else:
            sys.exit(msg("Unknown subcommand: {}", "不認得的子指令：{}").format(cmd))
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
