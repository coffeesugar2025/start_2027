"""分词、停用词、轻量词形还原与 2-gram 短语。"""
from __future__ import annotations

import re
from pathlib import Path

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'’\-]*|[\u4e00-\u9fff]+")
HAN_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_RE = re.compile(r"[A-Za-z]")

EN_STOPWORDS = frozenset(
    """
    a an the and or but if then than that this these those there here of in on at to for from by with
    without within into onto over under about above below between among through during before after
    since until while as because so although though however therefore thus also just only even still
    almost nearly quite very too more most less least much many few some any all each every either
    neither both other another such same own per via etc
    i me my mine myself we us our ours ourselves you your yours yourself he him his himself she her
    hers herself it its itself they them their theirs themselves who whom whose which what where when
    why how whoever whatever
    am is are was were be been being do does did doing done have has had having will would shall
    should can could may might must ought need
    get gets got getting make makes made making take takes took taken give gives gave go goes went
    gone going come comes came say says said tell tells told see sees saw know knows knew think
    thinks thought look looks looked want wants wanted use uses used find finds found put put
    keep keeps kept let lets seem seems seemed feel feels felt become becomes became leave leaves
    left mean means meant show shows showed shown call calls called try tries tried turn turns
    work works worked play plays played seem remain include includes included
    add adds added report reports reported according cnbc make mr ms mrs dr inc
    one two three four five six seven eight nine ten first second third next last new old
    day days week weeks month months year years time times today yesterday tomorrow
    way ways thing things people person man men woman women child children
    really actually probably perhaps maybe often always never usually sometimes ever
    yes no not nor none nothing anything something someone anyone everyone
    like likely unlike such well better best worse worst good bad great little big
    """.split()
)

CN_STOPWORDS = frozenset(
    """
    的 了 着 是 在 和 与 及 或 也 都 就 而 但 却 把 被 给 让 从 向 对 为 以 于 上 下 中 内 外 前 后
    时 时候 已 已经 还 再 又 很 太 更 最 非常 这个 那个 这些 那些 这里 那里 这种 那种 一个 一些 一下
    一样 一直 一定 可能 可以 应该 需要 没有 不是 不会 不要 我们 你们 他们 她们 它们 自己 大家 别人
    什么 怎么 为什么 哪 哪个 哪里 谁 几 多少 因为 所以 如果 虽然 但是 不过 而且 然后 于是 以及 并且
    其实 目前 现在 今天 昨天 明天 年 月 日 说 说道 表示 认为 觉得 看到 知道 发现 出现 进行 通过
    成为 包括 具有 关于 根据 按照 例如 比如 另外 同时 首先 其次 最后 总之 这样 那样 之类 等等
    一点 一种 一项 一次 一位 一名 这 那 其 之 者 所 里 间 方面 情况 问题 方式 方法 原因 结果
    内容 部分 相关 有关 我 你 他 她 它 咱 您 啊 吧 呢 吗 呀 哦 嗯 哈 呗 嘛 啦 哇 呃 唉
    """.split()
)

# 词形还原保护词：这些词以 s 结尾但不应去掉 s
KEEP_S = frozenset(
    """
    business status analysis basis crisis thesis series species news always less plus focus gas
    this its us as is was has yes class process access success address press witness unless
    savings earnings winnings holdings means remains contents pants glasses
    """.split()
)

# 以 -ie / -ee 结尾的词直接加 s，不能被通用 ies→y 规则误伤
IRREGULAR_PLURALS = {
    "cookies": "cookie", "movies": "movie", "calories": "calorie",
    "brownies": "brownie", "zombies": "zombie", "newbies": "newbie",
    "goalies": "goalie", "smoothies": "smoothie", "selfies": "selfie",
}


def load_wordset(path) -> set[str]:
    """path 可以是单个文件，也可以是文件路径列表。"""
    if not path:
        return set()
    paths = list(path) if isinstance(path, (list, tuple, set)) else [path]
    words = set()
    for item in paths:
        if not item or not Path(item).exists():
            continue
        for raw in Path(item).read_text(encoding="utf-8").splitlines():
            w = raw.strip().lower()
            if w and not w.startswith("#"):
                words.add(w)
    return words


def normalize(word: str, use_lemma: bool = True) -> str:
    """小写化 + 保守的英文复数/第三人称还原。"""
    w = word.lower().replace("\u2019", "'").replace("\u2018", "'").strip("-'’ ")
    if not use_lemma or not w.isascii() or len(w) < 4 or w in KEEP_S:
        return w
    if w in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[w]
    if w.endswith("'s") or w.endswith("’s"):
        return w[:-2]
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("ees"):                       # employees -> employee
        return w[:-1]
    if re.search(r"(ches|shes|sses|xes|zes)$", w):
        return w[:-2]
    if w.endswith("s") and not w.endswith(("ss", "us", "is", "os", "as")):
        return w[:-1]
    return w


def detect_lang(text: str) -> str:
    han = len(HAN_RE.findall(text))
    latin = len(LATIN_RE.findall(text))
    return "zh" if han >= 8 and han > latin * 0.2 else "en"


class Tokenizer:
    def __init__(
        self,
        lang: str = "auto",
        extra_stopwords_en=None,
        extra_stopwords_zh=None,
        use_lemma: bool = True,
    ):
        self.lang = lang
        self.use_lemma = use_lemma
        self.en_stop = set(EN_STOPWORDS) | load_wordset(extra_stopwords_en)
        self.zh_stop = set(CN_STOPWORDS) | load_wordset(extra_stopwords_zh)
        self._jieba = None
        if lang in ("auto", "zh"):
            try:
                import jieba

                jieba.setLogLevel(60)
                self._jieba = jieba
            except ImportError:
                self._jieba = None

    def _cut_zh(self, text: str) -> list[str]:
        if self._jieba is not None:
            raw = [w.strip().lower() for w in self._jieba.cut(text)]
            return [w for w in raw if HAN_RE.search(w)]
        # 降级：连续汉字串切成 2-gram
        out: list[str] = []
        for chunk in re.findall(r"[\u4e00-\u9fff]+", text):
            if len(chunk) == 1:
                continue
            out.extend(chunk[i : i + 2] for i in range(len(chunk) - 1))
        return out

    def cut(self, text: str) -> list[str]:
        lang = self.lang if self.lang != "auto" else detect_lang(text)
        if lang == "zh":
            raw = self._cut_zh(text)
            stop = self.zh_stop
            keep = lambda w: len(w) >= 2 and w not in stop and not w.isdigit()
        else:
            raw = [normalize(w, self.use_lemma) for w in TOKEN_RE.findall(text)]
            stop = self.en_stop
            keep = lambda w: len(w) >= 2 and w not in stop and not w.isdigit() and not w.startswith("'")
        return [w for w in raw if keep(w)]

    def phrases(self, tokens: list[str]) -> list[str]:
        """抽取相邻 2-gram，跳过含停用词/过短词的组合。"""
        stop = self.en_stop | self.zh_stop
        out = []
        for a, b in zip(tokens, tokens[1:]):
            if a in stop or b in stop or len(a) < 2 or len(b) < 2:
                continue
            out.append(f"{a} {b}")
        return out
