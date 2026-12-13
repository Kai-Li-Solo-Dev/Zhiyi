# Zhiyi 和其他「先寫 spec」的工具

> [English](comparison.md) | **繁體中文**

## Zhiyi 和 Spec Kit、Kiro、Tessl 有什麼不同

[GitHub Spec Kit](https://github.github.com/spec-kit/)、[Kiro](https://kiro.dev/) 和 [Tessl](https://tessl.io/) 也都是先寫 spec 再寫程式，也都把程式碼視為從 spec 衍生的產物。Zhiyi 的出發點和它們一樣，多出來的是「分權」與「強制執行」：

- **關卡是程式，不是 prompt。**每個關鍵點都是確定性的檢查，沒過就停；代理沒辦法用說的繞過去。
- **Builder 是盲的。**它一次只寫一個函式，永遠看不到評分用的測試案例。
- **Auditor 是冷的。**由另一個沒有任何對話紀錄的模型呼叫，在寫任何程式碼之前先檢查文件有沒有矛盾。
- **下游不准補洞。**失敗會被退回給造成問題的角色，而不是在原地修掉。

評價 Zhiyi 時請看這幾點。如果你已經在用上面其中一個工具，Zhiyi 是更嚴格、更慢的選項。
