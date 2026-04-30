#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path


FIELD_SEPARATOR = "\x1f"
IGNORED_SUBJECT_PREFIXES = ("Merge remote-tracking branch",)

GENERIC_STOPWORDS = {
    "abstract",
    "action",
    "args",
    "array",
    "base",
    "boolean",
    "build",
    "catch",
    "class",
    "code",
    "config",
    "constant",
    "context",
    "controller",
    "core",
    "data",
    "default",
    "delete",
    "dto",
    "else",
    "entity",
    "error",
    "example",
    "false",
    "final",
    "for",
    "get",
    "handler",
    "helper",
    "impl",
    "import",
    "info",
    "integer",
    "interface",
    "java",
    "list",
    "log",
    "long",
    "main",
    "manager",
    "map",
    "mapper",
    "model",
    "new",
    "null",
    "object",
    "param",
    "private",
    "protected",
    "public",
    "query",
    "request",
    "response",
    "result",
    "return",
    "service",
    "set",
    "src",
    "static",
    "string",
    "super",
    "test",
    "this",
    "true",
    "type",
    "util",
    "utils",
    "value",
    "void",
    "修改",
    "调整",
    "相关",
    "完成",
    "处理",
    "内容",
    "代码",
    "缺少的",
}


@dataclass
class FileStat:
    additions: int = 0
    deletions: int = 0
    commits: int = 0


@dataclass
class PatchFile:
    path: str = ""
    additions: list[str] = field(default_factory=list)
    deletions: list[str] = field(default_factory=list)
    hunk_headers: list[str] = field(default_factory=list)


@dataclass
class Commit:
    sha: str
    date: datetime | None
    author_name: str
    author_email: str
    subject: str
    additions: int = 0
    deletions: int = 0
    files: list[str] = field(default_factory=list)
    binary_files: int = 0
    patch_files: list[PatchFile] = field(default_factory=list)
    terms: Counter[str] = field(default_factory=Counter)
    topic: str = ""


@dataclass
class TopicAggregate:
    name: str
    commits: list[Commit] = field(default_factory=list)
    subjects: list[str] = field(default_factory=list)
    terms: Counter[str] = field(default_factory=Counter)
    samples: list[str] = field(default_factory=list)
    file_count: int = 0
    additions: int = 0
    deletions: int = 0


def run_git(repo: Path, args: list[str], *, check: bool = True) -> str:
    command = [
        "git",
        "-C",
        str(repo),
        "-c",
        "i18n.logOutputEncoding=UTF-8",
        "-c",
        "core.quotepath=false",
        *args,
    ]
    completed = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"git command failed: {' '.join(command)}\n{detail}")
    return completed.stdout.strip()


def optional_git(repo: Path, args: list[str]) -> str:
    try:
        return run_git(repo, args, check=False).strip()
    except OSError:
        return ""


def find_repo_root(repo: Path) -> Path:
    try:
        root = run_git(repo, ["rev-parse", "--show-toplevel"])
    except FileNotFoundError as exc:
        raise RuntimeError("git is not available on PATH") from exc
    return Path(root).resolve()


def parse_datetime(value: str, *, end_of_day: bool = False) -> datetime:
    local_tz = datetime.now().astimezone().tzinfo
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        parsed = datetime.fromisoformat(value)
        if end_of_day:
            parsed = parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
        return parsed.replace(tzinfo=local_tz)

    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=local_tz)
    return parsed


def default_week_window(now: datetime) -> tuple[datetime, datetime]:
    start = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return start, now


def git_time(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def display_time(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M")


def date_range_slug(since: datetime, until: datetime) -> str:
    return f"{since:%Y-%m-%d}_to_{until:%Y-%m-%d}"


def code_span(value: str) -> str:
    return value.replace("`", "'").strip()


def truncate(value: str, limit: int) -> str:
    text = " ".join(value.split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def parse_commit_date(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def is_ignored_commit_subject(subject: str) -> bool:
    normalized = subject.strip()
    return any(normalized.startswith(prefix) for prefix in IGNORED_SUBJECT_PREFIXES)


def load_current_user(repo: Path) -> tuple[str, str]:
    name = optional_git(repo, ["config", "--get", "user.name"])
    email = optional_git(repo, ["config", "--get", "user.email"])
    return name, email


def load_commits(
    repo: Path,
    since: datetime,
    until: datetime,
    author_filter: str | None,
) -> list[Commit]:
    args = [
        "log",
        "--reverse",
        f"--since={git_time(since)}",
        f"--until={git_time(until)}",
        "--date=iso-strict",
        f"--format=%H%x1f%ad%x1f%an%x1f%ae%x1f%s",
    ]
    if author_filter:
        args.insert(1, f"--author={author_filter}")

    output = run_git(repo, args)
    commits: list[Commit] = []
    if not output:
        return commits

    for line in output.splitlines():
        parts = line.split(FIELD_SEPARATOR, 4)
        if len(parts) != 5:
            continue
        sha, date_text, author_name, author_email, subject = parts
        commits.append(
            Commit(
                sha=sha,
                date=parse_commit_date(date_text),
                author_name=author_name,
                author_email=author_email,
                subject=subject,
            )
        )
    return commits


def normalize_git_path(path: str) -> str:
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path


def apply_commit_stats(repo: Path, commits: list[Commit]) -> dict[str, FileStat]:
    file_stats: dict[str, FileStat] = {}
    for commit in commits:
        output = run_git(
            repo,
            ["show", "--numstat", "--format=", "--find-renames", commit.sha],
        )
        seen_in_commit: set[str] = set()
        for line in output.splitlines():
            parts = line.split("\t", 2)
            if len(parts) != 3:
                continue
            additions_text, deletions_text, path = parts
            path = normalize_git_path(path.strip())
            if not path:
                continue

            stat = file_stats.setdefault(path, FileStat())
            if path not in seen_in_commit:
                stat.commits += 1
                seen_in_commit.add(path)

            commit.files.append(path)
            if additions_text == "-" or deletions_text == "-":
                commit.binary_files += 1
                continue

            additions = int(additions_text)
            deletions = int(deletions_text)
            stat.additions += additions
            stat.deletions += deletions
            commit.additions += additions
            commit.deletions += deletions
    return file_stats


def load_patch_files(repo: Path, sha: str, capture_limit: int) -> list[PatchFile]:
    output = run_git(
        repo,
        [
            "show",
            "--format=",
            "--find-renames",
            "--patch",
            "--unified=0",
            "--no-ext-diff",
            sha,
        ],
    )
    patch_files: list[PatchFile] = []
    current: PatchFile | None = None

    def flush_current() -> None:
        nonlocal current
        if current and current.path:
            patch_files.append(current)
        current = None

    for raw_line in output.splitlines():
        line = raw_line.rstrip()
        if line.startswith("diff --git "):
            flush_current()
            current = PatchFile()
            continue

        if current is None:
            continue

        if line.startswith("+++ "):
            path = line[4:].strip()
            if path != "/dev/null":
                current.path = normalize_git_path(path)
            continue

        if line.startswith("@@"):
            current.hunk_headers.append(truncate(line, 160))
            continue

        if line.startswith("+") and not line.startswith("+++"):
            if len(current.additions) < capture_limit:
                current.additions.append(truncate(line[1:].strip(), 240))
            continue

        if line.startswith("-") and not line.startswith("---"):
            if len(current.deletions) < capture_limit:
                current.deletions.append(truncate(line[1:].strip(), 240))
            continue

    flush_current()
    return patch_files


def clean_subject(subject: str) -> str:
    cleaned = re.sub(
        r"^(build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)"
        r"(\([^)]+\))?!?:\s*",
        "",
        subject.strip(),
        flags=re.IGNORECASE,
    )
    return cleaned or subject.strip()


def split_identifier(value: str) -> list[str]:
    tokens: list[str] = []
    for raw in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b", value):
        lowered_raw = raw.lower()
        if lowered_raw not in GENERIC_STOPWORDS and re.search(r"[A-Z_]", raw):
            tokens.append(raw)

    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    parts = re.split(r"[^A-Za-z0-9\u4e00-\u9fff]+", spaced)
    for part in parts:
        text = part.strip()
        if not text:
            continue
        if re.fullmatch(r"[A-Za-z0-9]+", text):
            lowered = text.lower()
            if len(lowered) < 3 or lowered in GENERIC_STOPWORDS:
                continue
            tokens.append(text)
            continue
        for chinese in re.findall(r"[\u4e00-\u9fff]{2,18}", text):
            if chinese in GENERIC_STOPWORDS:
                continue
            tokens.append(chinese)
    return tokens


def subject_clauses(subject: str) -> list[str]:
    text = clean_subject(subject)
    text = re.sub(r"^\s*(新增|修复|优化|调整|修改|补充|完善|删除|移除|获取|新增|处理)\s*", "", text)
    clauses = [
        clause.strip(" ，,;；:：。")
        for clause in re.split(r"[，,;；。:：、]+", text)
    ]
    return [clause for clause in clauses if len(clause) >= 2]


def is_meaningful_patch_line(line: str) -> bool:
    text = line.strip()
    if len(text) < 6:
        return False
    if text in {"{", "}", ");", "};"}:
        return False
    if text.startswith(("import ", "package ", "*", "//")):
        return False
    return True


def extract_terms_from_lines(lines: list[str]) -> Counter[str]:
    terms: Counter[str] = Counter()
    for line in lines:
        if not is_meaningful_patch_line(line):
            continue
        line_for_tokens = re.sub(r"\b(?:[a-z][a-z0-9_]*\.){2,}", "", line)

        for annotation in re.findall(r"@\w+", line_for_tokens):
            name = annotation.lstrip("@")
            if name.lower() not in GENERIC_STOPWORDS:
                terms[name] += 3

        for quoted in re.findall(r"""["']([^"']{2,64})["']""", line_for_tokens):
            if "://" in quoted:
                continue
            for token in split_identifier(quoted):
                terms[token] += 2

        for match in re.finditer(
            r"\b(?:public|private|protected|static|final|synchronized|\s)*"
            r"[\w<>\[\], ?]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
            line_for_tokens,
        ):
            name = match.group(1)
            if name.lower() not in GENERIC_STOPWORDS:
                terms[name] += 3

        for token in split_identifier(line_for_tokens):
            terms[token] += 1
    return terms


def extract_terms_from_paths(paths: list[str]) -> Counter[str]:
    terms: Counter[str] = Counter()
    for path in paths:
        parts = re.split(r"[\\/]+", path)
        for part in parts[-3:]:
            stem = Path(part).stem
            for token in split_identifier(stem):
                terms[token] += 1
    return terms


def extract_terms_from_subject(subject: str) -> Counter[str]:
    terms: Counter[str] = Counter()
    for clause in subject_clauses(subject):
        if len(clause) <= 18 and re.search(r"[\u4e00-\u9fff]", clause):
            terms[clause] += 4
        for token in split_identifier(clause):
            terms[token] += 2
    return terms


def top_terms(counter: Counter[str], limit: int) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for term, _ in counter.most_common():
        normalized = term.lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(term)
        if len(result) >= limit:
            break
    return result


def derive_topic_name(commit: Commit) -> str:
    subject_terms = extract_terms_from_subject(commit.subject)
    patch_terms = top_terms(commit.terms, 4)
    subject_candidates = top_terms(subject_terms, 2)
    if subject_candidates:
        chosen = subject_candidates[0]
        if len(chosen) <= 24:
            return chosen
    if patch_terms:
        return " / ".join(patch_terms[:2])
    path_terms = top_terms(extract_terms_from_paths(commit.files), 2)
    if path_terms:
        return " / ".join(path_terms)
    return "综合调整"


def analyze_commits(repo: Path, commits: list[Commit], patch_lines_per_file: int) -> None:
    for commit in commits:
        commit.patch_files = load_patch_files(repo, commit.sha, patch_lines_per_file)
        terms: Counter[str] = Counter()
        terms.update(extract_terms_from_subject(commit.subject))
        terms.update(extract_terms_from_paths(commit.files))
        for patch_file in commit.patch_files:
            terms.update(extract_terms_from_lines(patch_file.hunk_headers))
            terms.update(extract_terms_from_lines(patch_file.additions))
            terms.update(extract_terms_from_lines(patch_file.deletions))
        commit.terms = terms
        commit.topic = derive_topic_name(commit)


def polish_subject(subject: str) -> str:
    text = clean_subject(subject).strip(" 。；;")
    if not text:
        return "完成相关逻辑调整"

    text = text.replace("新加", "新增")
    text = re.sub(r"(?<!修)改成", "调整为", text)
    text = text.replace("不用", "避免")
    text = text.replace("没有修改成功的问题", "更新未生效问题")
    text = text.replace("为空判断", "为空场景判断")

    if text in {"测试", "校验"}:
        return f"补充{text}相关调整"
    if "问题" in text and not text.startswith(("修复", "解决")):
        return f"修复{text}"
    if not text.startswith(("新增", "修复", "优化", "调整", "补充", "完善", "处理", "移除", "更新")):
        return f"围绕{text}完成相关调整"
    return text


def collect_patch_samples(commit: Commit, limit: int) -> list[str]:
    samples: list[str] = []
    for patch_file in commit.patch_files:
        for sign, lines in (("+", patch_file.additions), ("-", patch_file.deletions)):
            for line in lines:
                if is_meaningful_patch_line(line):
                    samples.append(f"{sign} {line}")
                if len(samples) >= limit:
                    return samples
    return samples


def collect_commit_patch_samples(commit: Commit, limit: int) -> list[tuple[str, str]]:
    samples: list[tuple[str, str]] = []
    for patch_file in commit.patch_files:
        for sign, lines in (("+", patch_file.additions), ("-", patch_file.deletions)):
            for line in lines:
                if is_meaningful_patch_line(line):
                    samples.append((patch_file.path, f"{sign} {line}"))
                if len(samples) >= limit:
                    return samples
    return samples


def aggregate_topics(
    commits: list[Commit],
    evidence_per_topic: int,
) -> list[TopicAggregate]:
    topics: dict[str, TopicAggregate] = {}
    for commit in commits:
        topic = topics.setdefault(commit.topic, TopicAggregate(commit.topic))
        topic.commits.append(commit)
        topic.additions += commit.additions
        topic.deletions += commit.deletions
        topic.file_count += len(set(commit.files))
        topic.terms.update(commit.terms)
        polished = polish_subject(commit.subject)
        if polished not in topic.subjects:
            topic.subjects.append(polished)
        remaining = evidence_per_topic - len(topic.samples)
        if remaining > 0:
            for sample in collect_patch_samples(commit, remaining):
                if sample not in topic.samples:
                    topic.samples.append(sample)
                if len(topic.samples) >= evidence_per_topic:
                    break

    return sorted(
        topics.values(),
        key=lambda item: (len(item.commits), item.additions + item.deletions, item.name),
        reverse=True,
    )


def format_author(name: str, email: str) -> str:
    if name and email:
        return f"{name} <{email}>"
    return name or email or "未配置"


def format_terms(counter: Counter[str], limit: int = 8) -> str:
    terms = top_terms(counter, limit)
    if not terms:
        return "未提取到稳定标识符"
    return "、".join(f"`{code_span(term)}`" for term in terms)


def format_subjects(subjects: list[str]) -> str:
    if not subjects:
        return "本主题主要依据 patch 变更完成归纳"
    return "；".join(subjects)


def build_topic_summary(topic: TopicAggregate) -> list[str]:
    terms = format_terms(topic.terms, limit=8)
    lines = [
        f"### {topic.name}",
        "",
        f"- 工作内容：{format_subjects(topic.subjects)}。",
        f"- 变更细节：结合 patch 可见，本主题围绕 {terms} 等标识符、字段、方法或配置进行了调整；累计涉及 {len(topic.commits)} 个有效提交，变更规模为 +{topic.additions} / -{topic.deletions}，影响约 {topic.file_count} 个文件变更记录。",
    ]
    if topic.samples:
        lines.append("- 依据摘录：")
        for sample in topic.samples:
            lines.append(f"  - `{code_span(truncate(sample, 180))}`")
    lines.append("")
    return lines


def build_markdown(
    *,
    repo: Path,
    branch: str,
    user_name: str,
    user_email: str,
    author_filter: str | None,
    since: datetime,
    until: datetime,
    commits: list[Commit],
    ignored_commits_count: int,
    file_stats: dict[str, FileStat],
    evidence_per_topic: int,
) -> str:
    total_additions = sum(commit.additions for commit in commits)
    total_deletions = sum(commit.deletions for commit in commits)
    changed_files = len(file_stats)
    generated_at = datetime.now().astimezone()
    author_text = format_author(user_name, user_email)
    branch_text = branch or "unknown"
    topics = aggregate_topics(commits, evidence_per_topic=evidence_per_topic)
    main_topics = "、".join(topic.name for topic in topics[:5])

    lines: list[str] = [
        f"# 周报（{since:%Y-%m-%d} 至 {until:%Y-%m-%d}）",
        "",
        f"- 仓库: `{repo.name}`",
        f"- 路径: `{repo}`",
        f"- 分支: `{branch_text}`",
        f"- 作者: {author_text}",
        f"- 作者过滤: `{author_filter}`" if author_filter else "- 作者过滤: 未配置，已包含所有作者",
        f"- 时间范围: {display_time(since)} 至 {display_time(until)}",
        f"- 生成时间: {display_time(generated_at)}",
        f"- 有效提交数: {len(commits)}",
        f"- 排除提交: {ignored_commits_count} 个 `Merge remote-tracking branch...` 合并提交",
        f"- 变更规模: +{total_additions} / -{total_deletions}，涉及 {changed_files} 个文件",
        "",
    ]

    if not commits:
        lines.extend(
            [
                "## 工作概览",
                "",
                "本周没有找到匹配当前条件的 git 提交记录。",
                "",
            ]
        )
        return "\n".join(lines) + "\n"

    lines.extend(["## 本周工作总结", ""])
    if main_topics:
        lines.append(
            f"本周有效提交按仓库自身的 commit 说明、路径片段和 patch 标识符动态归纳为 {len(topics)} 个主题，主要集中在 {main_topics}。统计已排除 routine remote-tracking merge 提交。"
        )
        lines.append("")

    for topic in topics:
        lines.extend(build_topic_summary(topic))

    return "\n".join(lines) + "\n"


def build_evidence_markdown(
    *,
    repo: Path,
    branch: str,
    user_name: str,
    user_email: str,
    author_filter: str | None,
    since: datetime,
    until: datetime,
    commits: list[Commit],
    ignored_commits_count: int,
    file_stats: dict[str, FileStat],
    evidence_per_commit: int,
) -> str:
    total_additions = sum(commit.additions for commit in commits)
    total_deletions = sum(commit.deletions for commit in commits)
    generated_at = datetime.now().astimezone()
    author_text = format_author(user_name, user_email)
    branch_text = branch or "unknown"

    lines: list[str] = [
        f"# 周报证据包（{since:%Y-%m-%d} 至 {until:%Y-%m-%d}）",
        "",
        "此文件是给 AI 撰写周报用的证据包，不是最终周报。最终周报应由 AI 结合全部 commit 说明、patch 摘录和统计信息重新组织语言后写入 Markdown。",
        "",
        "## 汇总信息",
        "",
        f"- 仓库: `{repo.name}`",
        f"- 路径: `{repo}`",
        f"- 分支: `{branch_text}`",
        f"- 作者: {author_text}",
        f"- 作者过滤: `{author_filter}`" if author_filter else "- 作者过滤: 未配置，已包含所有作者",
        f"- 时间范围: {display_time(since)} 至 {display_time(until)}",
        f"- 生成时间: {display_time(generated_at)}",
        f"- 有效提交数: {len(commits)}",
        f"- 排除提交: {ignored_commits_count} 个 `Merge remote-tracking branch...` 合并提交",
        f"- 变更规模: +{total_additions} / -{total_deletions}，涉及 {len(file_stats)} 个文件",
        "",
        "## AI 总结要求",
        "",
        "- 阅读所有提交说明、变更路径、patch 摘录和标识符后再总结，不要只复述 commit subject。",
        "- 用正式、详细、可读的中文描述本周工作，按真实工作主题组织，主题数量由内容决定。",
        "- 每个主题说明完成了什么、为什么看得出来、涉及哪些关键逻辑或状态变化；必要时合并相近提交。",
        "- 不生成提交明细表，不生成重点文件列表，不生成变更文件列表，不单独生成今日摘要。",
        "- 可以短句引用 patch 里的字段、方法、状态或配置作为依据，但不要大段复制 patch。",
        "",
        "## 提交与 Patch 证据",
        "",
    ]

    if not commits:
        lines.extend(["本周没有找到匹配当前条件的 git 提交记录。", ""])
        return "\n".join(lines) + "\n"

    for index, commit in enumerate(commits, start=1):
        file_count = len(set(commit.files))
        terms = format_terms(commit.terms, limit=12)
        lines.extend(
            [
                f"### {index}. {clean_subject(commit.subject)}",
                "",
                f"- 提交: `{commit.sha[:7]}`",
                f"- 时间: {display_time(commit.date)}",
                f"- 作者: {format_author(commit.author_name, commit.author_email)}",
                f"- 变更规模: +{commit.additions} / -{commit.deletions}，涉及 {file_count} 个文件",
                f"- 变更路径: {', '.join(f'`{code_span(path)}`' for path in commit.files[:12]) if commit.files else '无文本文件统计'}",
                f"- 提取标识符: {terms}",
                "",
                "Patch 摘录:",
            ]
        )
        samples = collect_commit_patch_samples(commit, evidence_per_commit)
        if samples:
            for path, sample in samples:
                lines.append(f"- `{code_span(path)}`: `{code_span(truncate(sample, 220))}`")
        else:
            lines.append("- 未提取到可读 patch 摘录。")
        lines.append("")

    return "\n".join(lines) + "\n"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a detailed Markdown weekly report from git patches."
    )
    parser.add_argument("--repo", default=".", help="Target git repository. Defaults to cwd.")
    parser.add_argument("--output", help="Markdown output path.")
    parser.add_argument("--since", help="Start date/datetime. Defaults to Monday 00:00.")
    parser.add_argument("--until", help="End date/datetime. Defaults to now.")
    parser.add_argument("--author", help="Override the git log --author filter.")
    parser.add_argument(
        "--all-authors",
        action="store_true",
        help="Include all authors instead of filtering to the current git user.",
    )
    parser.add_argument(
        "--include-remote-tracking-merges",
        action="store_true",
        help="Include commits whose subject starts with 'Merge remote-tracking branch'.",
    )
    parser.add_argument(
        "--patch-lines-per-file",
        type=int,
        default=120,
        help="Maximum added/deleted lines to capture from each file patch.",
    )
    parser.add_argument(
        "--evidence-per-topic",
        type=int,
        default=4,
        help="Maximum patch evidence snippets to show for each dynamic topic.",
    )
    parser.add_argument(
        "--evidence-per-category",
        type=int,
        help="Deprecated alias for --evidence-per-topic.",
    )
    parser.add_argument(
        "--evidence-per-commit",
        type=int,
        default=12,
        help="Maximum patch evidence snippets to include for each commit in the AI evidence packet.",
    )
    parser.add_argument(
        "--evidence-output",
        help="Write an AI evidence packet to this Markdown path.",
    )
    parser.add_argument(
        "--evidence-only",
        action="store_true",
        help="Write only the AI evidence packet and do not write the heuristic report.",
    )
    parser.add_argument(
        "--no-patch-evidence",
        action="store_true",
        help="Omit patch evidence excerpts.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print Markdown to stdout without writing a file.",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    repo_input = Path(args.repo).expanduser().resolve()

    try:
        repo = find_repo_root(repo_input)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    now = datetime.now().astimezone()
    default_since, default_until = default_week_window(now)
    since = parse_datetime(args.since) if args.since else default_since
    until = parse_datetime(args.until, end_of_day=True) if args.until else default_until

    if since > until:
        print("Error: --since must be earlier than --until", file=sys.stderr)
        return 2

    user_name, user_email = load_current_user(repo)
    if args.all_authors:
        author_filter = None
    elif args.author:
        author_filter = args.author
    else:
        author_filter = user_email or user_name or None

    try:
        commits = load_commits(repo, since, until, author_filter)
        ignored_commits_count = 0
        if not args.include_remote_tracking_merges:
            ignored_commits_count = sum(
                1 for commit in commits if is_ignored_commit_subject(commit.subject)
            )
            commits = [
                commit
                for commit in commits
                if not is_ignored_commit_subject(commit.subject)
            ]
        file_stats = apply_commit_stats(repo, commits)
        analyze_commits(
            repo,
            commits,
            patch_lines_per_file=max(1, args.patch_lines_per_file),
        )
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    branch = optional_git(repo, ["branch", "--show-current"]) or optional_git(
        repo, ["rev-parse", "--short", "HEAD"]
    )
    evidence_per_topic = args.evidence_per_topic
    if args.evidence_per_category is not None:
        evidence_per_topic = args.evidence_per_category
    if args.no_patch_evidence:
        evidence_per_topic = 0

    evidence_output: Path | None = None
    if args.evidence_output:
        evidence_output = Path(args.evidence_output).expanduser()
    elif args.evidence_only:
        evidence_output = repo / f"weekly-report-evidence-{date_range_slug(since, until)}.md"

    if evidence_output is not None:
        if not evidence_output.is_absolute():
            evidence_output = repo / evidence_output
        evidence_markdown = build_evidence_markdown(
            repo=repo,
            branch=branch,
            user_name=user_name,
            user_email=user_email,
            author_filter=author_filter,
            since=since,
            until=until,
            commits=commits,
            ignored_commits_count=ignored_commits_count,
            file_stats=file_stats,
            evidence_per_commit=max(0, args.evidence_per_commit),
        )
        evidence_output.parent.mkdir(parents=True, exist_ok=True)
        evidence_output.write_text(evidence_markdown, encoding="utf-8")
        if args.evidence_only:
            print(evidence_output)
            return 0

    markdown = build_markdown(
        repo=repo,
        branch=branch,
        user_name=user_name,
        user_email=user_email,
        author_filter=author_filter,
        since=since,
        until=until,
        commits=commits,
        ignored_commits_count=ignored_commits_count,
        file_stats=file_stats,
        evidence_per_topic=max(0, evidence_per_topic),
    )

    if args.dry_run:
        print(markdown, end="")
        return 0

    output = (
        Path(args.output).expanduser()
        if args.output
        else repo / f"weekly-report-{date_range_slug(since, until)}.md"
    )
    if not output.is_absolute():
        output = repo / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(markdown, encoding="utf-8")
    if evidence_output is not None:
        print(f"Evidence: {evidence_output}")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
