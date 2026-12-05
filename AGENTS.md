## 项目看板与认领规矩

- 看板：https://github.com/users/Kaigmail/projects/1 （VibeCoding 项目看板）。一个 spec 一张卡，标题格式 `项目 · 事项`。
- 开工前：在看板上找到对应 Issue；没有就先请 Kai 建卡。把「执行者」字段填成自己（Vibe工头 / Cloud Agent / Codex / Hermes / Kai），Status 改为「进行中」，并在 Issue 下评论：分支名 + Agent 链接。
- 交付：PR 描述写 `Closes #<Issue 编号>`，附验证方式与测试结果；PR 开出后 Status 改为「待验收」。
- 合并：只有 Kai 确认后才合并进 main（本仓库默认分支为 master），禁止强推和跳过 hook；合并后卡片进入「已完成」。
- 「进行中」同时不超过 3 张。
