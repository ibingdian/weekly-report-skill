# weekly-report

## 用途

`weekly-report` 用于从当前 Git 项目本周当前 Git 用户的提交记录中生成 Markdown 周报。它会读取 commit 说明、变更路径和 patch 证据，排除常规 `Merge remote-tracking branch...` 合并提交，再由 AI 对本周工作进行分类总结。

## 在不同 AI 编程智能体中使用

这个 skill 的核心是 `SKILL.md` 和 `scripts/generate_weekly_report.py`，不是只能在 Codex 中使用。

- Codex：放在 `C:\Users\Administrator\.codex\skills\weekly-report`，可用 `$weekly-report` 触发。
- Claude Code：可把整个 `weekly-report` 目录复制到 Claude Code 的 skills 目录，再用对应的 skill 触发方式使用。
- Lingma：可把整个 `weekly-report` 目录复制到 Lingma 的 skills 目录，再用对应的 skill 触发方式使用。

`agents/openai.yaml` 主要是 Codex/OpenAI 侧的展示元数据，迁移到 Claude Code 或 Lingma 时，真正关键的是 `SKILL.md` 和 `scripts` 目录。

## 使用提示词示例

```text
用 $weekly-report 生成这个项目本周周报
```

```text
用 weekly-report 生成当前仓库本周周报
```

```text
请按 weekly-report skill 的流程，根据当前项目本周 git 提交生成 Markdown 周报
```

```text
请读取 weekly-report 这个 skill，统计当前 git 用户本周提交，并生成详细周报
```
