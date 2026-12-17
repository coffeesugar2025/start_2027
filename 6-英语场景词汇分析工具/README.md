# 场景词汇分析工具

从 **Word（.docx）/ 字幕（.srt）/ 纯文本（.txt、.md）** 中提取高频词汇，并按「场景」分组，输出可直接查看的 CSV / JSON / Markdown 报告。

典型用途：整理一批访谈字幕或行业文章，得到「全局高频词」以及「每个场景里真正有辨识度的词汇」，用于词库建设、内容分析、教学素材整理。

---

## 一、它做什么

1. **解析输入**
   - `.docx`：读取正文段落与表格；自动识别 `<1>,标题` / `$<1>$ , 标题` 这类编号分篇（一份文档里含多篇文章时很常见）。
   - `.srt`：去掉序号、时间轴、`<i>` 等标签；可按时间窗口把字幕切成「场景 01 / 场景 02 …」。
   - `.txt` / `.md`：按行读取，同样支持编号分篇。
   - 内置**噪音过滤规则**，可剔除 Cookie 声明、课程广告、订阅引导等与正文无关的段落。
2. **分词与词频**
   - 英文：小写化、轻量词形还原（companies → company）、内置停用词表；可选抽取 2-gram 短语。
   - 中文：优先用 jieba 分词，未安装时降级为二元切分；内置中文停用词表。
3. **场景归类**（三种模式）
   - `keywords`（默认）：用 `配置/场景词典.json` 里的关键词给每个段落/字幕条打分，归入得分最高的场景；单段未命中时参考整篇文章按「命中密度」算出的主题，且该主题需明显领先第二名才沿用，否则进「其他场景」。
   - `file`：直接以文章标题 / 文件名 / 字幕时间场景作为场景名，适合「一个文件就是一个场景」。
   - `hybrid`：关键词命中则归场景，未命中时回落到文章标题 / 文件名。
4. **输出**
   - `高频词汇.csv`：全局词频、出现该词的段落数。
   - `场景分组词汇.csv`：每个场景内按「场景得分」排序的代表词（含场景内频次、全局频次、区分度 lift）。
   - `场景短语.csv`：每个场景的代表性 2-gram 短语。
   - `场景分组结果.json`：完整结构化结果，便于二次开发。
   - `分析报告.md`：中文汇总报告，含每个场景的 Top 词、来源片段示例。

> 「场景得分」= 场景内频次 × √lift，lift = (场景内频次+1) / (该词全局频次 × 该场景词量占比 + 1)。  
> 它同时奖励「出现得多」和「只在这个场景出现」，避免把 the / said / company 这类通用词当成场景词。

---

## 二、目录结构

```
场景词汇分析工具/
├── main.py                     # 命令行入口
├── pyproject.toml / requirements.txt
├── README.md
├── 配置/
│   ├── 场景词典.json            # 场景定义（可自由增删改）
│   ├── 停用词_英文.txt
│   ├── 停用词_中文.txt
│   └── 噪音过滤规则.txt         # 行级正则，命中的段落被丢弃
├── scenelex/
│   ├── loaders.py              # docx / srt / txt 读取
│   ├── textclean.py            # 清洗、编号分篇、噪音过滤
│   ├── tokenize.py             # 分词、还原、停用词、短语
│   ├── scenes.py               # 场景词典与分类器
│   ├── analyze.py              # 词频统计与场景词汇计算
│   ├── report.py               # CSV / JSON / Markdown 输出
│   └── cli.py                  # 参数解析
├── 示例输入/                   # 一份 docx、一份 srt、一份中文 txt
├── 示例输出/                   # 用示例输入跑出来的报告
└── tests/                      # unittest 单元测试
```

---

## 三、安装

```bash
cd 场景词汇分析工具
python -m pip install -r requirements.txt
```

依赖只有 `python-docx`（读 Word）和 `jieba`（中文分词，可选，缺失时自动降级）。其余全部使用标准库。

也可以安装成命令：

```bash
python -m pip install -e .
scenelex analyze 你的文档目录 -o 输出目录
```

---

## 四、快速开始

```bash
# 分析整个目录（自动递归找 .docx / .srt / .txt / .md）
python main.py analyze /path/to/文档目录 -o output

# 每个场景保留 25 个词，全局保留 100 个词，并抽取短语
python main.py analyze /path/to/文档目录 -o output --top 25 --global-top 100 --phrases

# 字幕按 90 秒一个镜头切场景，一个镜头就是一个场景
python main.py analyze 访谈.srt -o output --srt-window 90 --scene-mode file --phrases

# 使用自己的场景词典 / 停用词表
python main.py analyze docs -o output --scenes 我的场景.json --stopwords 我的停用词.txt

# 中文资料
python main.py analyze 中文资料 -o output --lang zh

# 关闭词形还原 / 关闭编号分篇
python main.py analyze docs -o output --no-lemma --no-article-split
```

### 常用参数

| 参数 | 说明 | 默认值 |
|---|---|---|
| `input` | 文件或目录 | 必填 |
| `-o, --output` | 输出目录 | `output` |
| `--top` | 每个场景输出的词/短语数 | 30 |
| `--global-top` | 全局高频词数量 | 100 |
| `--phrases` / `--no-phrases` | 是否抽取 2-gram 短语 | 开启 |
| `--scene-mode` | `keywords` / `file` / `hybrid` | `keywords` |
| `--srt-window` | SRT 按多少秒切一个场景，0 表示不切 | 0 |
| `--lang` | `auto` / `en` / `zh` | `auto` |
| `--scenes` | 自定义场景词典 JSON | 内置 |
| `--stopwords` | 追加停用词文件（每行一个） | 无 |
| `--noise-rules` | 自定义噪音过滤规则 | 内置 |
| `--min-score` | 关键词判定阈值，调低更容易命中 | 0.35 |
| `--no-lemma` | 关闭英文词形还原 | 关闭 |
| `--no-article-split` | 不按 `<1>,` 拆分文章 | 关闭 |

---

## 五、自定义场景

编辑 `配置/场景词典.json`：

```json
{
  "settings": { "min_score": 0.35, "fallback": "其他场景" },
  "scenes": [
    {
      "name": "求职与面试",
      "description": "招聘、面试、内推相关",
      "weight": 1.0,
      "keywords": ["interview", "recruiter", "candidate", "hiring", "resume", "referral"],
      "phrases": ["coffee chat", "job hunt"]
    }
  ]
}
```

- `keywords`：写小写、单数形式即可，程序会做同样的归一化。
- `weight`：场景整体权重，某类文章总是抢不到归属时可适当调高。
- `phrases`：2-gram 短语，命中一次按 2 个关键词计。
- `settings.fallback`：未被任何场景命中时的归类名。
- `settings.min_score`：归一化后的最低得分；段落越短、命中越少越容易低于阈值。

**场景数量没有限制**，也可以完全替换成你自己的领域（例如「机场 / 餐厅 / 医院 / 面试」这类英语教学场景）。若只想按文件分组，直接用 `--scene-mode file`，不需要改词典。

---

## 六、噪音过滤

`配置/噪音过滤规则.txt` 每行写一个正则表达式（不区分大小写），命中该行的段落会被丢弃，`#` 开头为注释。默认已处理 CNBC 类稿件里常见的 Cookie 声明、课程推广、通讯订阅引导。你可以按自己稿源增删。

---

## 七、输出示例

`示例输出/` 是用 `示例输入/` 跑出来的结果，可直接打开看格式。命令行结束时也会打印简版摘要：

```
共解析 3 个文件 / 42 个片段 / 2,918 个词，归入 6 个场景
[求职与面试] 18 段 | interview:12, candidate:9, recruiter:7, referral:5 ...
```

---

## 八、测试

```bash
python -m unittest discover -s tests -v
```

---

## 九、已知限制

- 场景判定是**基于关键词的规则打分**，不是主题模型；需要更细的语义场景时，请扩充场景词典或改用 `--scene-mode file` 按来源分组。
- 英文词形还原是轻量规则（不做词库查表），对不规则复数/派生词可能不完美，可用 `--no-lemma` 关闭。
- 中文分词质量依赖 jieba；未安装时降级为二元切分，仍能统计但可读性下降。
- 单个段落只归入一个场景；需要多标签可在 `SceneClassifier.classify` 里返回得分列表后自行扩展。
