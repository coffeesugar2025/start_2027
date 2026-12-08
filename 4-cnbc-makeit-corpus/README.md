# CNBC Make It Personal English Corpus V2

本项目在本地处理 CNBC Make It 的 SRT 字幕和 DOCX 文章，使用 SQLite 保存可追溯的语料数据，并生成 CSV 分析报告。

## V2 主要改进

- 原始文件、逻辑文档、文章、段落/字幕片段分层保存。
- DOCX 按标题样式和分隔规则拆分文章；无法可靠拆分时保留为单篇，不擅自制造文章边界。
- 保留原始词形；不使用简单后缀裁剪伪造 lemma。
- 可选 spaCy `en_core_web_sm` 词形还原；未安装时使用保守模式。
- N-gram 从原始连续 token 序列生成，避免删停用词后拼接出原文不存在的短语。
- 保存词汇出现位置、来源、文章、片段和 SRT 时间戳。
- 主题分类支持多标签，并保存匹配证据。
- 支持重复文件检测、质量问题记录、数据库完整性检查。
- 支持重复运行：以文件 SHA-256 去重；`--force` 可重新导入。
- 生成 summary、documents、articles、word frequency、phrase frequency、category、contexts 等 CSV。

## 环境

建议 Python 3.10+。

```powershell
cd cnbc_makeit_corpus_v2
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

可选：启用 spaCy 词形还原（建议安装）

```powershell
pip install ".[nlp]"
python -m spacy download en_core_web_sm
```

未安装 spaCy 时程序仍可完整运行，lemma 会保守回退为小写 surface form；不会用错误规则截断单词。

## 放置数据

将原始文件复制到：

```text
data/
  srt/       # 所有 .srt 文件，可有子目录
  docx/      # 所有 .docx 文件，可有子目录
```

原始数据不会被修改。建议先备份 V1 数据库和 output。

## 运行

首次运行：

```powershell
python -m cnbc_corpus.cli ingest
python -m cnbc_corpus.cli analyze
python -m cnbc_corpus.cli export
python -m cnbc_corpus.cli check
```

也可以一键执行：

```powershell
python -m cnbc_corpus.cli run
```

指定目录：

```powershell
python -m cnbc_corpus.cli run --srt-dir "D:\English\SRT" --docx-dir "D:\English\DOCX" --db-path "output\cnbc_v2.sqlite3" --out-dir "output\reports"
```

强制重新导入（会重建导入数据，先备份数据库）：

```powershell
python -m cnbc_corpus.cli ingest --force
```

如果使用 `python -m`，请从项目根目录执行。安装为 editable 后也可用 `cnbc-corpus run`。

## 目录结构

```text
cnbc_makeit_corpus_v2/
├── data/
│   ├── srt/
│   └── docx/
├── output/
│   └── reports/
├── src/cnbc_corpus/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── database.py
│   ├── ingest.py
│   ├── text.py
│   ├── analyze.py
│   ├── reports.py
│   └── quality.py
├── tests/
├── schema.sql
├── pyproject.toml
└── requirements.txt
```

## 重要口径说明

- `token_count` 是解析得到的英文 token 数，不等于词汇量。
- `lemma` 在 spaCy 不可用时退化为小写原词，不能把它当作已完成词形归并的词元。
- `phrase_frequency` 统计连续 token 序列中出现的 2–4 gram；它们不全是固定搭配。
- `category` 是基于词典/短语规则的自动标签，不等于人工确认的语义分类。
- 语料出现次数不代表个人掌握程度。
- DOCX 拆分依赖标题样式、显式分隔线及文本结构。导入后请查看 `articles.csv` 与 `quality_issues.csv`，确认文章数是否与原始文件一致。
- V2 从原始 SRT/DOCX 重新处理，不直接继承 V1 的错误 lemma 或短语。

## 测试

```powershell
pip install -e ".[test]"
pytest -q
```

测试覆盖 tokenization、连续短语、SRT 时间戳解析、DOCX 文章切分、数据库外键与完整性等关键逻辑。

## Advanced candidate reports (V2-compatible algorithm upgrade)

The export stage now creates two additional files without changing the SQLite schema:

- `advanced_word_candidates.csv`
- `advanced_phrase_candidates.csv`

These are **ranked candidates**, not a claim that every item is unknown to the learner or formally certified as CEFR C1/C2. Ranking combines lexical form, a curated academic/domain vocabulary signal, corpus recurrence, and document dispersion. Phrase ranking also requires at least two content words and suppresses known website/source boilerplate. Raw `word_frequency.csv` and `phrase_frequency.csv` remain available for auditability.

Scores are transparent heuristics. Always inspect the attached context before adding an item to a personal learning list. The algorithm does not infer learner knowledge, and it does not use an external CEFR dictionary or POS tagger. The current phrase CSV alone does not contain the marginal token frequencies needed for statistically valid PMI/log-likelihood collocation scoring.

### New output files

| File | Purpose |
|---|---|
| `advanced_word_candidates.csv` | Candidate single words, score, frequency, document/article spread, and reasons |
| `advanced_phrase_candidates.csv` | Candidate expressions with the same evidence plus n-gram length |

The existing V2 import, analysis, database, and report outputs are retained.
