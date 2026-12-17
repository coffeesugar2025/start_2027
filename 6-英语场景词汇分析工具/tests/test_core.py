"""核心模块单元测试：python -m unittest discover -s tests -v"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scenelex.analyze import analyze
from scenelex.loaders import load_path
from scenelex.report import write_reports
from scenelex.scenes import SceneClassifier, Scene, load_scenes
from scenelex.textclean import (
    clean_line,
    group_cues,
    parse_srt,
    split_articles,
    ARTICLE_HEAD_RE,
)
from scenelex.tokenize import Tokenizer, normalize, detect_lang

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "配置"


class TestClean(unittest.TestCase):
    def test_article_head_variants(self):
        for raw, num, title in [
            ("<1>,Avoiding money conversations", "1", "Avoiding money conversations"),
            ("$<2>$  , Gen Z at work", "2", "Gen Z at work"),
            ("< 12 >,Hello world", "12", "Hello world"),
        ]:
            m = ARTICLE_HEAD_RE.match(raw)
            self.assertIsNotNone(m, raw)
            self.assertEqual(m.group(1), num)
            self.assertEqual(m.group(2).strip(), title)

    def test_clean_line_removes_tags_and_escapes(self):
        self.assertEqual(clean_line(r"<i>Hello \$621 \&amp; bye</i>".replace(r"\&amp;", "&amp;")), "Hello $621 & bye")

    def test_split_articles(self):
        lines = ["<1>,First story", "body one", "<2>,Second story", "body two"]
        arts = split_articles(lines)
        self.assertEqual([a[0] for a in arts], ["First story", "Second story"])
        self.assertEqual(arts[0][1], ["body one"])

    def test_no_split_for_single_article(self):
        arts = split_articles(["just a line", "another line"])
        self.assertEqual(len(arts), 1)


class TestSrt(unittest.TestCase):
    SAMPLE = """1
00:00:01,000 --> 00:00:03,000
Hello <i>world</i>

2
00:01:05,500 --> 00:01:08,000
Second cue here

3
00:02:30,000 --> 00:02:33,000
Third cue here
"""

    def test_parse(self):
        cues = parse_srt(self.SAMPLE)
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0]["text"], "Hello world")
        self.assertEqual(cues[0]["start"], "00:00:01,000")

    def test_window_grouping(self):
        cues = parse_srt(self.SAMPLE)
        groups = group_cues(cues, 60)
        self.assertEqual(len(groups), 3)
        self.assertTrue(groups[0][0].startswith("场景 01"))

    def test_no_window(self):
        groups = group_cues(parse_srt(self.SAMPLE), 0)
        self.assertEqual(len(groups), 1)


class TestTokenizer(unittest.TestCase):
    def test_lemma(self):
        self.assertEqual(normalize("companies"), "company")
        self.assertEqual(normalize("weddings"), "wedding")
        self.assertEqual(normalize("business"), "business")
        self.assertEqual(normalize("employees"), "employee")

    def test_stopwords_and_lemma(self):
        tk = Tokenizer(lang="en")
        tokens = tk.cut("The companies are hiring recruiters and said a candidate.")
        self.assertIn("company", tokens)
        self.assertIn("recruiter", tokens)
        self.assertIn("candidate", tokens)
        self.assertNotIn("the", tokens)
        self.assertNotIn("said", tokens)

    def test_phrases(self):
        tk = Tokenizer(lang="en")
        self.assertIn("index fund", tk.phrases(tk.cut("Buy an index fund today")))

    def test_chinese(self):
        text = "今天的面试里，招聘经理问了一个很常见的问题"
        self.assertEqual(detect_lang(text), "zh")
        tokens = Tokenizer(lang="zh").cut(text)
        self.assertTrue(len(tokens) >= 3)
        self.assertNotIn("今天", tokens)

    def test_extra_stopwords(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "extra.txt"
            p.write_text("# comment\ncandidate\n", encoding="utf-8")
            tk = Tokenizer(lang="en", extra_stopwords_en=[p])
            self.assertNotIn("candidate", tk.cut("A candidate interviewed today"))


class TestScenes(unittest.TestCase):
    def test_load_builtin_dictionary(self):
        scenes, settings = load_scenes(CONFIG / "场景词典.json")
        self.assertGreaterEqual(len(scenes), 10)
        self.assertIn("min_score", settings)

    def test_classifier_keywords(self):
        scenes = [
            Scene("求职与面试", ["interview", "recruiter", "candidate", "hiring"]),
            Scene("加密资产", ["crypto", "bitcoin", "sec", "cftc"]),
        ]
        clf = SceneClassifier(scenes, min_score=0.2)
        tk = Tokenizer(lang="en")
        tokens = tk.cut("The recruiter scheduled an interview with the candidate after hiring froze.")
        name, score, _ = clf.classify(tokens, tk.phrases(tokens), None)
        self.assertEqual(name, "求职与面试")
        self.assertGreater(score, 0)

    def test_file_mode(self):
        from scenelex.textclean import Segment

        clf = SceneClassifier([], mode="file")
        seg = Segment("whatever", "a.srt", "场景 01", 0)
        self.assertEqual(clf.classify(["word"], [], seg)[0], "场景 01")


class TestEndToEnd(unittest.TestCase):
    def test_analyze_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            doc = Path(d) / "sample.txt"
            doc.write_text(
                "<1>,Crypto regulation\n"
                "The SEC and CFTC regulate cryptocurrency trading and digital asset disclosure.\n"
                "Investors want stronger protection and clearer legislation from Congress.\n"
                "<2>,Job interviews\n"
                "A recruiter asked the candidate about the interview and the hiring process.\n"
                "Your referral note should explain why the manager should talk to you.\n",
                encoding="utf-8",
            )
            docs = load_path(doc, noise_rules=CONFIG / "噪音过滤规则.txt")
            self.assertEqual(docs[0].segments[0].article, "Crypto regulation")

            scenes, settings = load_scenes(CONFIG / "场景词典.json")
            clf = SceneClassifier(scenes, min_score=float(settings["min_score"]))
            result = analyze(
                docs, clf, Tokenizer(lang="en"), top=10, global_top=20, use_phrases=True
            )
            self.assertGreater(result["meta"]["segment_count"], 0)
            self.assertTrue(result["global_terms"])
            self.assertTrue(any(s["top_terms"] for s in result["scenes"]))

            out = Path(d) / "out"
            files = write_reports(result, out)
            self.assertEqual(len(files), 6)
            for f in files:
                self.assertTrue(f.exists(), f.name)
                if f.suffix == ".json":
                    json.loads(f.read_text(encoding="utf-8"))
                if f.suffix == ".md":
                    self.assertIn("按场景分组的词汇", f.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
