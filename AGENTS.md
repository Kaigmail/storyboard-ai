## 项目看板与认领规矩

- 看板：https://github.com/users/Kaigmail/projects/1 （VibeCoding 项目看板）。一个 spec 一张卡，标题格式 `项目 · 事项`。
- 开工前：在看板上找到对应 Issue；没有就先请 Kai 建卡。把「执行者」字段填成自己（Grok-Bot / Dot / Codex / Hermes / Kai / Muse），Status 改为「进行中」，并在 Issue 下评论：分支名 + Agent 链接。由 Grok-Bot 拉起的 cloud agent 把「执行者」设为 Grok-Bot。
- 交付：PR 描述写 `Closes #<Issue 编号>`，附验证方式与测试结果；PR 开出后 Status 改为「待验收」。
- 合并：只有 Kai 确认后才合并进 main（本仓库默认分支为 master），禁止强推和跳过 hook；合并后卡片进入「已完成」。
- 「进行中」同时不超过 3 张。

## 看板操作速查（gh CLI）

前提：`gh` 已登录 Kaigmail，且有 `project` 权限（没有就先跑 `gh auth refresh -s project`）。

**自动化已经处理的**：新卡片加入看板会自动进「待做」；issue 关闭或 PR 合并会自动进「已完成」。
**Agent 只需要手动改两次**：开工时把「执行者」设成自己、Status 设为「进行中」；交付时把 Status 设为「待验收」。

| 项 | ID |
|---|---|
| Project（owner `Kaigmail`，number `1`） | `PVT_kwHODIaYQ84Bus_6` |
| Status 字段 | `PVTSSF_lAHODIaYQ84Bus_6zhswMms` |
| ↳ 待做 / 进行中 / 待验收 / 已完成 | `741e8d38` / `4bda8a22` / `c2032fbf` / `d57f9046` |
| 执行者 字段 | `PVTSSF_lAHODIaYQ84Bus_6zhswYVA` |
| ↳ Grok-Bot / Dot / Codex / Hermes / Kai / Muse | `9c3500e8` / `8f1f2b03` / `57a2f61f` / `fb8b7526` / `74ccf4a4` / `d1aa3ad3` |
| 优先级 字段 | `PVTSSF_lAHODIaYQ84Bus_6zhswYVI` |
| ↳ P0 / P1 / P2 | `e69eade3` / `4db3f431` / `494efaaf` |
| Spec 字段（文本） | `PVTF_lAHODIaYQ84Bus_6zhswYVE` |

常用命令：

```bash
# 1. 找卡片的 item ID（PVTI_…）：在输出里找 content.url 等于 issue 链接的那一项，取它的 id
gh project item-list 1 --owner Kaigmail --format json --limit 100

# 2. 把 issue 加到看板（输出里的 id 就是 item ID）
gh project item-add 1 --owner Kaigmail --url https://github.com/Kaigmail/<repo>/issues/<N> --format json

# 3. 改单选字段（Status / 执行者 / 优先级）
gh project item-edit --project-id PVT_kwHODIaYQ84Bus_6 --id <PVTI_…> \
  --field-id <字段 ID> --single-select-option-id <选项 ID>

# 4. 改 Spec 文本字段
gh project item-edit --project-id PVT_kwHODIaYQ84Bus_6 --id <PVTI_…> \
  --field-id PVTF_lAHODIaYQ84Bus_6zhswYVE --text 001
```

Windows PowerShell 5.1 会弄乱带中文、空格或引号的参数：上面命令只用 ID，可以直接跑；要传中文时先放进变量或文件，或改用 Git Bash。字段或选项改名后 ID 不变，但新增选项会有新 ID，以 `gh project field-list 1 --owner Kaigmail --format json` 为准。
