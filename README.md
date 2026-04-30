# weekly-report

## 用途

`weekly-report` 用于从当前 Git 项目本周当前 Git 用户的提交记录中生成 Markdown 周报。它会读取 commit 说明、变更路径和 patch 证据，排除常规 `Merge remote-tracking branch...` 合并提交，再由 AI 对本周工作进行分类总结。

## 使用提示词示例

```text
用 $weekly-report 生成这个项目本周周报
```

```text
用 $weekly-report 根据当前仓库本周提交生成周报
```

```text
用 $weekly-report 生成当前项目本周工作总结，并输出到 Markdown 文件
```

```text
用 $weekly-report 统计当前 git 用户本周提交，并生成详细周报
```
