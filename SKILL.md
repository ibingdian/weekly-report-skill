---
name: weekly-report
description: Generate a detailed, generic Markdown weekly report from the current git repository's current git user's non-remote-tracking-merge commits for the current week, using an AI synthesis pass over commit subjects, changed paths, and git patch evidence. Use when the user asks for 周报, weekly report, git-based status summaries, patch-aware work summaries, or writing a Markdown report from this week's git history.
---

# Weekly Report

## Quick Start

Use `scripts/generate_weekly_report.py` to collect a Markdown evidence packet from git history, commit subjects, changed paths, and patch content. Then use AI reasoning to write the final weekly report from that evidence.

Run from the target repository unless the user provides another repo path:

```powershell
python "<skill-dir>\scripts\generate_weekly_report.py" --repo . --evidence-only
```

The script writes `weekly-report-evidence-YYYY-MM-DD_to_YYYY-MM-DD.md` in the repository root and prints the evidence path. Read that file, then write the final AI-synthesized report as `weekly-report-YYYY-MM-DD_to_YYYY-MM-DD.md` unless the user asks for another output path.

## Workflow

1. Confirm the working directory is the intended git repository. If the user gives a path, pass it with `--repo`.
2. Run the script with `--evidence-only`. It:
   - uses the current ISO week, starting Monday 00:00 local time and ending now;
   - filters commits to the current git user, preferring `git config user.email`, then `git config user.name`;
   - excludes commits whose subject starts with `Merge remote-tracking branch` from the statistics by default;
   - reads each matching commit with `git show --numstat` and `git show --patch`;
   - writes an AI-ready evidence packet containing metadata, commit subjects, changed paths, extracted identifiers, and concise patch excerpts.
3. Read the evidence packet. Do not treat the script's heuristic report mode as final unless the user explicitly asks for a mechanical report.
4. Use AI synthesis to write the final Markdown report:
   - Start with the same title and metadata: date range, repo, branch, author filter, effective commit count, excluded merge count, and total change scale.
   - Create `## 本周工作总结`.
   - Group related commits into real work themes after reading all evidence; theme count should follow the content, not a fixed category list.
   - For each theme, write 1 detailed paragraph or 2-4 bullets covering: completed work, important implementation or logic changes, user/business impact when supported by evidence, and patch signals that justify the summary.
   - Use professional Chinese and avoid copying informal commit wording directly.
   - Do not invent facts beyond the evidence packet.
5. Write the final report to `weekly-report-YYYY-MM-DD_to_YYYY-MM-DD.md` or the user-provided output path. Tell the user where it was written, plus effective commit count and excluded merge count.

## Options

- `--repo <path>`: target git repository; defaults to the current directory.
- `--output <path>`: Markdown output path; defaults to `weekly-report-YYYY-MM-DD_to_YYYY-MM-DD.md` in the repo root.
- `--since <date-or-datetime>` and `--until <date-or-datetime>`: override the default current-week window. Date-only `--until` values include the full day.
- `--author <pattern>`: override the git log `--author` filter.
- `--all-authors`: include all authors instead of filtering to the current git user.
- `--include-remote-tracking-merges`: include commits whose subject starts with `Merge remote-tracking branch`; default is to exclude them.
- `--patch-lines-per-file <n>`: limit how many added/deleted lines are captured from each file patch; defaults to `120`.
- `--evidence-per-topic <n>`: limit patch evidence snippets per dynamic topic; defaults to `4`.
- `--evidence-per-category <n>`: deprecated alias for `--evidence-per-topic`.
- `--evidence-per-commit <n>`: limit patch evidence snippets per commit in the AI evidence packet; defaults to `12`.
- `--evidence-output <path>`: write the AI evidence packet to a specific Markdown path.
- `--evidence-only`: write only the AI evidence packet; recommended for normal skill use.
- `--no-patch-evidence`: omit patch evidence snippets for a shorter report.
- `--dry-run`: print Markdown to stdout without writing a file.

## Report Expectations

- Prefer an AI-written `本周工作总结` based on the evidence packet over raw commit lists or the script's heuristic report mode.
- Do not add a commit-detail table to the report unless the user explicitly asks for it.
- Do not list "重点文件" or generate a "变更文件" section unless the user explicitly asks for file-level details.
- Do not generate a separate "今日工作摘要" unless the user explicitly asks for today's work.
- Do not count routine `Merge remote-tracking branch...` commits unless the user explicitly asks to include them.
- Treat commit subjects as hints, not as the whole report. Ground summaries in changed paths, hunk context, patch identifiers, and concise code evidence.
- Keep the skill generic. Do not hard-code project-specific category maps, action maps, subject rewrite rules, package names, product names, team names, or domain vocabularies.
- Make the summary detailed enough to explain what changed, how it changed, and what code signals support it, while keeping snippets short.

## Handling Edge Cases

- If the repository has no matching commits, still produce the Markdown file with a clear "no commits" note.
- If `git config user.email` and `git config user.name` are both missing, include all authors and state that in the generated report.
- If git is unavailable or the path is not a git repository, stop and ask the user for a valid repository path.
- If a patch is very large, rely on `--patch-lines-per-file` and `--evidence-per-category` to keep the report readable.
- Keep the report grounded in commit subjects, changed paths, patch evidence, and file statistics. Do not infer completed work that is not visible in git history unless the user provides extra context.
