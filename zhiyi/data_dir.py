"""外面（臨時，2026-11-19，Opus 寫）

做什麼：回答一個問題——harness 外面那個放資料和紀錄的資料夾在哪。路徑寫在旁邊的 外面.json，這支只讀它、交出路徑。
原意：kai 11/19「The harness is the place they will work on and modify their own. But like, there should be also a folder outside of harness
  that work for them to save and central collecting their own data and record.」「if it's not separated well, it will be difficult to separate
  in the future.」做成臨時工具：「just make a temporary tool of this」。
不做什麼：不建資料夾、不搬檔、不猜預設的位置、不管資料夾裡面怎麼排；設定檔不在、沒填、填的資料夾不存在，就停下來說哪裡不對。
誰用：每一支會讀寫資料和紀錄的程式（import 外面，再叫 外面.where()）；Opus、kai 在指令列打 python3 實驗/外面.py 看現在指到哪。
"""
import json
import os
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# 使用者自己的設定，跟模型卡一樣在 harness 裡改。#15 搬家後新位置是 zhiyi/外面.json；
# 舊位置 tools/judge1/core/外面.json 仍然讀得到，既有的本機設定不會失效。
_SETTING_CANDIDATES = (_HERE / "外面.json", _HERE.parent / "tools" / "judge1" / "core" / "外面.json")
SETTING = next((p for p in _SETTING_CANDIDATES if p.exists()), _SETTING_CANDIDATES[0])


def _msg(en, zh):
    from zhiyi.config import msg
    return msg(en, zh)


def where():
    env_dir = os.environ.get("ZHIYI_DATA_DIR", "").strip()
    if env_dir:
        folder = Path(env_dir).expanduser()
        if not folder.is_dir():
            raise ValueError(_msg("data dir: ZHIYI_DATA_DIR does not point to an existing folder: ",
                                  "外面：ZHIYI_DATA_DIR 指向的不是存在的資料夾：") + str(folder))
        return folder
    try:
        from zhiyi import config as zhiyi_config  # noqa: E402
        cfg_dir = zhiyi_config.get_data_dir()
        if cfg_dir is not None:
            if not cfg_dir.is_dir():
                raise ValueError(_msg("data dir: zhiyi.toml [zhiyi].data_dir is not an existing folder: ",
                                      "外面：zhiyi.toml [zhiyi].data_dir 不是一個存在的資料夾：") + str(cfg_dir))
            return cfg_dir
    except ValueError:
        raise
    except Exception:
        pass
    if not SETTING.exists():
        raise ValueError(_msg("data dir: not set. Set [zhiyi].data_dir in zhiyi.toml or ZHIYI_DATA_DIR to an existing folder "
                              "(zhiyi doctor). No legacy setting file either: ",
                              "外面：找不到設定檔 ") + str(SETTING))
    setting = json.loads(SETTING.read_text(encoding="utf-8"))
    text = setting.get("外面", "")
    if text == "":
        raise ValueError(_msg("data dir: the \"外面\" field in {} is empty", "外面：{} 的「外面」還沒填").format(SETTING))
    folder = Path(text).expanduser()
    if not folder.is_dir():
        raise ValueError(_msg("data dir: {} is not an existing folder", "外面：{} 不是一個存在的資料夾").format(folder))
    return folder


def main():
    print(where())


if __name__ == "__main__":
    main()
