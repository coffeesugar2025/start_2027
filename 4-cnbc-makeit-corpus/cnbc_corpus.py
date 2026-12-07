
# -*- coding: utf-8 -*-
"""
CNBC Make It Personal English Corpus
Version: 1.0.0

功能：
1. 批量读取 SRT 字幕
2. 批量读取 DOCX 文章
3. 建立 SQLite 个人语料库
4. 英文词频统计
5. 词形归一化（基础规则）
6. 二元词组和三元词组分析
7. 多领域词汇分类
8. 单词原始语境保存
9. CSV 报告生成
10. 重复文件识别

运行：
    python cnbc_corpus.py

指定目录：
    python cnbc_corpus.py --srt-dir data/srt --docx-dir data/docx --out-dir output
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sqlite3
import sys

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from docx import Document


VERSION = "1.0.0"


# ============================================================
# 1. 基础配置
# ============================================================

STOPWORDS = set("""
a an the and or but if while because as until although though
of at by for with about against between into through during
before after to from up down in out on off over under
is am are was were be been being have has had having
do does did doing will would shall should can could may might must
i me my mine we us our ours you your yours he him his
she her hers it its they them their theirs
this that these those what which who whom whose where when why how
not no nor only own same so than too very also just more most
much many some any all each every both few other another such
there here
""".split())


# ============================================================
# 2. 英语领域词汇分类词典
# ============================================================

CATEGORY_LEXICON = {

    "daily_life": {
        "kitchen": """
        kitchen cookware cooking recipe ingredient
        stove oven microwave refrigerator fridge freezer
        dishwasher sink faucet countertop cabinet
        saucepan skillet frying pan pot kettle
        blender toaster mixer cutting board knife
        spoon fork plate bowl cup mug glass
        dish soap detergent sponge apron
        """,

        "food_and_drink": """
        food meal breakfast lunch dinner snack
        vegetable fruit meat seafood chicken beef pork
        fish bread rice pasta noodle cheese butter
        milk yogurt cream sugar salt pepper oil
        flour sauce soup salad dessert beverage
        coffee tea juice water ingredient nutrition
        """,

        "household": """
        household furniture sofa couch table chair
        bed mattress pillow blanket wardrobe closet
        carpet curtain lamp shelf drawer appliance
        vacuum cleaner laundry washing machine dryer
        bathroom toilet shower bathtub towel
        cleaning storage decoration household
        """,

        "shopping": """
        shopping purchase buy sell customer consumer
        retailer supermarket grocery store checkout
        payment refund return exchange discount coupon
        bargain price cost expense receipt order delivery
        brand product merchandise sale promotion
        """
    },

    "business": {
        "company_operations": """
        company business corporation enterprise organization
        revenue profit loss margin shareholder stakeholder
        executive management operation strategy market
        competition competitor industry subsidiary merger
        acquisition headquarters branch expansion
        productivity efficiency performance
        """,

        "entrepreneurship": """
        entrepreneur entrepreneurship startup founder
        cofounder venture investor funding fundraising
        innovation pitch incubator accelerator
        business model prototype launch scale
        bootstrap angel investor venture capital
        """,

        "marketing": """
        marketing advertising campaign brand awareness
        customer acquisition conversion engagement
        audience promotion advertisement influencer
        social media content marketing analytics
        consumer behavior market research
        """
    },

    "finance": {
        "personal_finance": """
        budget savings saving spending expense income
        salary debt credit loan mortgage interest
        insurance tax retirement pension wealth
        financial literacy affordability cashflow
        emergency fund bank account checking account
        """,

        "investment": """
        investment investor invest investing portfolio
        stock stocks bond bonds equity dividend
        asset liability capital return risk
        cryptocurrency bitcoin index fund mutual fund
        exchange market valuation yield trading
        """,

        "banking": """
        banking bank account deposit withdrawal
        transaction balance overdraft credit card
        debit card interest rate lender borrower
        principal repayment refinance
        """
    },

    "workplace": {
        "employment": """
        employee employer employment job occupation
        career profession workplace colleague coworker
        supervisor manager director boss staff personnel
        recruitment hiring applicant candidate interview
        resignation termination unemployment
        """,

        "salary_benefits": """
        salary wage compensation bonus commission
        benefits healthcare insurance allowance
        paid leave vacation sick leave severance
        retirement contribution stock option equity
        """,

        "career_development": """
        promotion leadership skill experience training
        mentorship networking productivity motivation
        achievement responsibility accountability
        negotiation communication collaboration
        remote work hybrid work freelance
        """
    },

    "education": {
        "learning": """
        education learning teaching student teacher
        school university college degree diploma
        curriculum syllabus lesson lecture assignment
        homework examination exam assessment
        scholarship tuition classroom textbook
        academic literacy research
        """,

        "language_learning": """
        vocabulary grammar pronunciation fluency
        listening speaking reading writing
        comprehension translation expression
        phrase idiom collocation accent
        """
    },

    "technology": {
        "computing": """
        computer software hardware application
        database server network cloud platform
        programming developer coding algorithm
        artificial intelligence machine learning
        automation robotics cybersecurity
        data analytics digital transformation
        """,

        "devices": """
        smartphone mobile phone laptop desktop
        tablet screen keyboard monitor processor
        battery charger device gadget electronics
        """
    },

    "health": {
        "healthcare": """
        health healthcare medical medicine doctor
        physician hospital clinic patient treatment
        diagnosis symptom disease illness medication
        therapy surgery recovery prevention
        """,

        "nutrition_fitness": """
        nutrition diet calorie protein carbohydrate
        fat vitamin mineral metabolism fitness
        exercise workout strength endurance
        sleep stress wellness mental health
        """
    },

    "social": {
        "relationships": """
        relationship friendship family marriage
        partner spouse parent child sibling
        communication interaction community social
        colleague neighbor generation
        """,

        "psychology": """
        emotion feeling anxiety stress confidence
        motivation ambition attitude personality
        behavior happiness satisfaction depression
        resilience mindset self esteem
        """
    },

    "real_estate": {
        "housing": """
        property real estate house home apartment
        rent rental tenant landlord lease
        mortgage housing homeowner ownership
        neighborhood renovation construction
        property market down payment
        """
    },

    "travel": {
        "transportation": """
        travel trip journey vacation holiday
        flight airline airport passenger luggage
        transportation commute vehicle car train
        bus subway taxi traffic destination
        """,

        "accommodation": """
        hotel motel resort accommodation booking
        reservation guest room suite hostel
        check in check out hospitality
        """
    },

    "law_and_government": {
        "legal": """
        law legal lawyer attorney court lawsuit
        contract agreement regulation legislation
        policy compliance liability lawsuit
        rights obligation legal responsibility
        """,

        "government": """
        government administration public sector
        government agency federal state local
        legislation congress parliament election
        tax authority regulator
        """
    }
}


# ============================================================
# 3. 分类词典初始化
# ============================================================

def build_category_index():

    index = defaultdict(set)

    for main_category, subcategories in CATEGORY_LEXICON.items():

        for subcategory, words in subcategories.items():

            for word in words.split():

                index[word.lower()].add(
                    f"{main_category}/{subcategory}"
                )

    return index


CATEGORY_INDEX = build_category_index()


# ============================================================
# 4. 基础文本处理
# ============================================================

def clean_text(text):

    text = text.replace("\ufeff", " ")
    text = text.replace("\xa0", " ")

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def tokenize(text):

    return re.findall(
        r"[a-z]+(?:['’][a-z]+)?",
        text.lower()
    )


def normalize_word(word):
    """
    基础词形归一化。
    注意：这不是完整的词形还原模型。
    """

    word = word.lower()

    irregular = {
        "children": "child",
        "men": "man",
        "women": "woman",
        "people": "person",
        "mice": "mouse",
        "feet": "foot",
        "teeth": "tooth",
        "better": "good",
        "best": "good",
        "worse": "bad",
        "worst": "bad"
    }

    if word in irregular:
        return irregular[word]

    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"

    if len(word) > 5 and word.endswith("ing"):
        base = word[:-3]

        if len(base) > 2 and base[-1] == base[-2]:
            base = base[:-1]

        return base

    if len(word) > 4 and word.endswith("ed"):
        base = word[:-2]

        if base.endswith("i"):
            return base[:-1] + "y"

        if len(base) > 2 and base[-1] == base[-2]:
            base = base[:-1]

        return base

    if len(word) > 4 and word.endswith("es"):
        return word[:-2]

    if len(word) > 3 and word.endswith("s"):
        return word[:-1]

    return word


def generate_ngrams(tokens, n):

    for i in range(len(tokens) - n + 1):

        yield " ".join(tokens[i:i+n])


# ============================================================
# 5. SRT 文件解析
# ============================================================

SRT_TIME_PATTERN = re.compile(
    r"(\d{2}:\d{2}:\d{2}[,.]\d{3})"
    r"\s*-->\s*"
    r"(\d{2}:\d{2}:\d{2}[,.]\d{3})"
)


def parse_srt(path):

    raw = path.read_text(
        encoding="utf-8-sig",
        errors="replace"
    )

    blocks = re.split(
        r"\r?\n\s*\r?\n",
        raw.strip()
    )

    cues = []

    for block in blocks:

        lines = [
            line.strip()
            for line in block.splitlines()
            if line.strip()
        ]

        time_index = None

        for i, line in enumerate(lines):

            if SRT_TIME_PATTERN.search(line):
                time_index = i
                break

        if time_index is None:
            continue

        match = SRT_TIME_PATTERN.search(
            lines[time_index]
        )

        if not match:
            continue

        start_time = match.group(1)
        end_time = match.group(2)

        subtitle_lines = lines[time_index + 1:]

        subtitle = " ".join(subtitle_lines)

        subtitle = re.sub(
            r"<[^>]+>",
            "",
            subtitle
        )

        subtitle = re.sub(
            r"\{\\an\d+\}",
            "",
            subtitle
        )

        subtitle = clean_text(subtitle)

        if subtitle:

            cues.append({
                "start_time": start_time,
                "end_time": end_time,
                "text": subtitle
            })

    return cues


# ============================================================
# 6. DOCX 文件解析
# ============================================================

def parse_docx(path):

    document = Document(str(path))

    paragraphs = []

    for paragraph in document.paragraphs:

        text = clean_text(paragraph.text)

        if text:
            paragraphs.append(text)

    for table in document.tables:

        for row in table.rows:

            cells = [
                clean_text(cell.text)
                for cell in row.cells
            ]

            row_text = " | ".join(
                cell for cell in cells if cell
            )

            if row_text:
                paragraphs.append(row_text)

    return paragraphs


# ============================================================
# 7. 数据库
# ============================================================

def initialize_database(db_path):

    db_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    conn = sqlite3.connect(db_path)

    conn.executescript("""

    CREATE TABLE IF NOT EXISTS documents (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        source_type TEXT NOT NULL,

        file_name TEXT NOT NULL,

        file_path TEXT NOT NULL,

        title TEXT NOT NULL,

        content_hash TEXT NOT NULL UNIQUE,

        content TEXT NOT NULL,

        imported_at TEXT NOT NULL

    );


    CREATE TABLE IF NOT EXISTS segments (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        document_id INTEGER NOT NULL,

        segment_index INTEGER NOT NULL,

        start_time TEXT,

        end_time TEXT,

        text TEXT NOT NULL,

        FOREIGN KEY(document_id)
            REFERENCES documents(id)

    );


    CREATE TABLE IF NOT EXISTS vocabulary (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        word TEXT NOT NULL UNIQUE,

        normalized_word TEXT NOT NULL,

        total_frequency INTEGER DEFAULT 0,

        category_status TEXT DEFAULT 'classified'

    );


    CREATE TABLE IF NOT EXISTS word_occurrences (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        vocabulary_id INTEGER NOT NULL,

        document_id INTEGER NOT NULL,

        segment_id INTEGER,

        source_type TEXT NOT NULL,

        original_word TEXT NOT NULL,

        context TEXT NOT NULL,

        FOREIGN KEY(vocabulary_id)
            REFERENCES vocabulary(id),

        FOREIGN KEY(document_id)
            REFERENCES documents(id),

        FOREIGN KEY(segment_id)
            REFERENCES segments(id)

    );


    CREATE TABLE IF NOT EXISTS vocabulary_categories (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        vocabulary_id INTEGER NOT NULL,

        category TEXT NOT NULL,

        FOREIGN KEY(vocabulary_id)
            REFERENCES vocabulary(id),

        UNIQUE(vocabulary_id, category)

    );


    CREATE TABLE IF NOT EXISTS phrases (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        phrase TEXT NOT NULL UNIQUE,

        phrase_length INTEGER NOT NULL,

        frequency INTEGER DEFAULT 0

    );


    CREATE TABLE IF NOT EXISTS phrase_occurrences (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        phrase_id INTEGER NOT NULL,

        document_id INTEGER NOT NULL,

        source_type TEXT NOT NULL,

        context TEXT NOT NULL,

        FOREIGN KEY(phrase_id)
            REFERENCES phrases(id),

        FOREIGN KEY(document_id)
            REFERENCES documents(id)

    );


    CREATE INDEX IF NOT EXISTS idx_documents_source
    ON documents(source_type);


    CREATE INDEX IF NOT EXISTS idx_occurrences_word
    ON word_occurrences(vocabulary_id);


    CREATE INDEX IF NOT EXISTS idx_segments_document
    ON segments(document_id);


    """)

    conn.commit()

    return conn


# ============================================================
# 8. 文件哈希
# ============================================================

def calculate_hash(text):

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


# ============================================================
# 9. 文档导入
# ============================================================

def import_document(conn, path, source_type, segments):

    full_text = "\n".join(
        segment["text"]
        for segment in segments
    )

    digest = calculate_hash(full_text)

    cursor = conn.execute(
        """
        SELECT id
        FROM documents
        WHERE content_hash = ?
        """,
        (digest,)
    )

    if cursor.fetchone():

        print(f"[重复跳过] {path.name}")

        return None

    now = datetime.now().isoformat(
        timespec="seconds"
    )

    cursor = conn.execute(
        """
        INSERT INTO documents
        (
            source_type,
            file_name,
            file_path,
            title,
            content_hash,
            content,
            imported_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source_type,
            path.name,
            str(path.resolve()),
            path.stem,
            digest,
            full_text,
            now
        )
    )

    document_id = cursor.lastrowid

    for index, segment in enumerate(segments):

        conn.execute(
            """
            INSERT INTO segments
            (
                document_id,
                segment_index,
                start_time,
                end_time,
                text
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                document_id,
                index,
                segment.get("start_time"),
                segment.get("end_time"),
                segment["text"]
            )
        )

    conn.commit()

    return document_id


# ============================================================
# 10. 单词分类
# ============================================================

def classify_word(word):

    normalized = normalize_word(word)

    categories = set()

    # 原始形式和归一化形式都尝试匹配
    categories.update(
        CATEGORY_INDEX.get(word.lower(), set())
    )

    categories.update(
        CATEGORY_INDEX.get(normalized, set())
    )

    if not categories:

        return ["uncategorized"]

    return sorted(categories)


# ============================================================
# 11. 语料词汇分析
# ============================================================

def analyze_document(conn, document_id, source_type):

    cursor = conn.execute(
        """
        SELECT id, text
        FROM segments
        WHERE document_id = ?
        ORDER BY segment_index
        """,
        (document_id,)
    )

    segments = cursor.fetchall()

    word_counter = Counter()

    phrase_counter = Counter()

    for segment_id, text in segments:

        tokens = tokenize(text)

        for word in tokens:

            if word in STOPWORDS:
                continue

            if len(word) < 2:
                continue

            word_counter[word] += 1

            normalized = normalize_word(word)

            cursor = conn.execute(
                """
                SELECT id
                FROM vocabulary
                WHERE word = ?
                """,
                (normalized,)
            )

            result = cursor.fetchone()

            if result:

                vocabulary_id = result[0]

                conn.execute(
                    """
                    UPDATE vocabulary
                    SET total_frequency = total_frequency + 1
                    WHERE id = ?
                    """,
                    (vocabulary_id,)
                )

            else:

                cursor = conn.execute(
                    """
                    INSERT INTO vocabulary
                    (
                        word,
                        normalized_word,
                        total_frequency
                    )
                    VALUES (?, ?, 1)
                    """,
                    (
                        normalized,
                        normalized
                    )
                )

                vocabulary_id = cursor.lastrowid

                categories = classify_word(word)

                for category in categories:

                    conn.execute(
                        """
                        INSERT OR IGNORE INTO vocabulary_categories
                        (
                            vocabulary_id,
                            category
                        )
                        VALUES (?, ?)
                        """,
                        (
                            vocabulary_id,
                            category
                        )
                    )

            conn.execute(
                """
                INSERT INTO word_occurrences
                (
                    vocabulary_id,
                    document_id,
                    segment_id,
                    source_type,
                    original_word,
                    context
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    vocabulary_id,
                    document_id,
                    segment_id,
                    source_type,
                    word,
                    text
                )
            )

        # 词组统计
        content_tokens = [
            normalize_word(word)
            for word in tokens
            if word not in STOPWORDS and len(word) > 1
        ]

        for n in (2, 3):

            for phrase in generate_ngrams(
                content_tokens,
                n
            ):

                phrase_counter[phrase] += 1

                cursor = conn.execute(
                    """
                    SELECT id
                    FROM phrases
                    WHERE phrase = ?
                    """,
                    (phrase,)
                )

                result = cursor.fetchone()

                if result:

                    phrase_id = result[0]

                    conn.execute(
                        """
                        UPDATE phrases
                        SET frequency = frequency + 1
                        WHERE id = ?
                        """,
                        (phrase_id,)
                    )

                else:

                    cursor = conn.execute(
                        """
                        INSERT INTO phrases
                        (
                            phrase,
                            phrase_length,
                            frequency
                        )
                        VALUES (?, ?, 1)
                        """,
                        (phrase, n)
                    )

                    phrase_id = cursor.lastrowid

                conn.execute(
                    """
                    INSERT INTO phrase_occurrences
                    (
                        phrase_id,
                        document_id,
                        source_type,
                        context
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        phrase_id,
                        document_id,
                        source_type,
                        text
                    )
                )

    conn.commit()


# ============================================================
# 12. 批量导入 SRT
# ============================================================

def import_srt_files(conn, folder):

    files = sorted(folder.rglob("*.srt"))

    print(f"\n发现 SRT 文件：{len(files)}")

    for index, path in enumerate(files, 1):

        try:

            cues = parse_srt(path)

            segments = cues

            if not segments:

                print(f"[空字幕] {path.name}")

                continue

            document_id = import_document(
                conn,
                path,
                "srt",
                segments
            )

            if document_id is None:
                continue

            analyze_document(
                conn,
                document_id,
                "srt"
            )

            print(
                f"[SRT {index}/{len(files)}] "
                f"{path.name}"
            )

        except Exception as error:

            print(
                f"[SRT错误] {path.name}: {error}"
            )


# ============================================================
# 13. 批量导入 DOCX
# ============================================================

def import_docx_files(conn, folder):

    files = sorted(folder.rglob("*.docx"))

    print(f"\n发现 DOCX 文件：{len(files)}")

    for index, path in enumerate(files, 1):

        try:

            paragraphs = parse_docx(path)

            segments = [
                {
                    "text": paragraph
                }
                for paragraph in paragraphs
            ]

            if not segments:

                print(f"[空文章] {path.name}")

                continue

            document_id = import_document(
                conn,
                path,
                "docx",
                segments
            )

            if document_id is None:
                continue

            analyze_document(
                conn,
                document_id,
                "docx"
            )

            print(
                f"[DOCX {index}/{len(files)}] "
                f"{path.name}"
            )

        except Exception as error:

            print(
                f"[DOCX错误] {path.name}: {error}"
            )


# ============================================================
# 14. CSV 导出工具
# ============================================================

def export_csv(path, headers, rows):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with path.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.writer(file)

        writer.writerow(headers)

        writer.writerows(rows)


# ============================================================
# 15. 词频报告
# ============================================================

def export_word_frequency(conn, report_dir):

    cursor = conn.execute(
        """
        SELECT
            v.word,
            v.total_frequency,
            GROUP_CONCAT(vc.category, ';')
        FROM vocabulary v
        LEFT JOIN vocabulary_categories vc
            ON v.id = vc.vocabulary_id
        GROUP BY v.id
        ORDER BY v.total_frequency DESC
        """
    )

    export_csv(
        report_dir / "word_frequency.csv",
        [
            "word",
            "frequency",
            "categories"
        ],
        cursor.fetchall()
    )


# ============================================================
# 16. 分类词汇报告
# ============================================================

def export_category_report(conn, report_dir):

    cursor = conn.execute(
        """
        SELECT
            vc.category,
            v.word,
            v.total_frequency
        FROM vocabulary_categories vc
        JOIN vocabulary v
            ON vc.vocabulary_id = v.id
        ORDER BY
            vc.category,
            v.total_frequency DESC
        """
    )

    export_csv(
        report_dir / "vocabulary_by_category.csv",
        [
            "category",
            "word",
            "frequency"
        ],
        cursor.fetchall()
    )


# ============================================================
# 17. 词组报告
# ============================================================

def export_phrase_report(conn, report_dir):

    cursor = conn.execute(
        """
        SELECT
            phrase,
            phrase_length,
            frequency
        FROM phrases
        ORDER BY frequency DESC
        """
    )

    export_csv(
        report_dir / "phrase_frequency.csv",
        [
            "phrase",
            "phrase_length",
            "frequency"
        ],
        cursor.fetchall()
    )


# ============================================================
# 18. 文档统计报告
# ============================================================

def export_document_report(conn, report_dir):

    cursor = conn.execute(
        """
        SELECT
            d.id,
            d.source_type,
            d.file_name,
            COUNT(s.id),
            LENGTH(d.content),
            d.imported_at
        FROM documents d
        LEFT JOIN segments s
            ON d.id = s.document_id
        GROUP BY d.id
        ORDER BY d.id
        """
    )

    export_csv(
        report_dir / "document_statistics.csv",
        [
            "document_id",
            "source_type",
            "file_name",
            "segment_count",
            "character_count",
            "imported_at"
        ],
        cursor.fetchall()
    )


# ============================================================
# 19. 单词上下文报告
# ============================================================

def export_context_report(conn, report_dir):

    cursor = conn.execute(
        """
        SELECT
            v.word,
            v.total_frequency,
            o.source_type,
            o.original_word,
            o.context,
            d.file_name
        FROM word_occurrences o
        JOIN vocabulary v
            ON o.vocabulary_id = v.id
        JOIN documents d
            ON o.document_id = d.id
        ORDER BY v.total_frequency DESC
        """
    )

    export_csv(
        report_dir / "word_contexts.csv",
        [
            "normalized_word",
            "total_frequency",
            "source_type",
            "original_word",
            "context",
            "file_name"
        ],
        cursor.fetchall()
    )


# ============================================================
# 20. 综合统计报告
# ============================================================

def export_summary(conn, report_dir):

    total_documents = conn.execute(
        "SELECT COUNT(*) FROM documents"
    ).fetchone()[0]

    total_words = conn.execute(
        "SELECT SUM(total_frequency) FROM vocabulary"
    ).fetchone()[0] or 0

    unique_words = conn.execute(
        "SELECT COUNT(*) FROM vocabulary"
    ).fetchone()[0]

    total_phrases = conn.execute(
        "SELECT COUNT(*) FROM phrases"
    ).fetchone()[0]

    srt_count = conn.execute(
        """
        SELECT COUNT(*)
        FROM documents
        WHERE source_type = 'srt'
        """
    ).fetchone()[0]

    docx_count = conn.execute(
        """
        SELECT COUNT(*)
        FROM documents
        WHERE source_type = 'docx'
        """
    ).fetchone()[0]

    category_count = conn.execute(
        """
        SELECT COUNT(DISTINCT category)
        FROM vocabulary_categories
        """
    ).fetchone()[0]

    rows = [
        ["total_documents", total_documents],
        ["srt_documents", srt_count],
        ["docx_documents", docx_count],
        ["total_word_occurrences", total_words],
        ["unique_normalized_words", unique_words],
        ["unique_phrases", total_phrases],
        ["vocabulary_categories", category_count],
        ["generated_at", datetime.now().isoformat()]
    ]

    export_csv(
        report_dir / "corpus_summary.csv",
        ["metric", "value"],
        rows
    )


# ============================================================
# 21. 主程序
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="CNBC Make It English Corpus Builder"
    )

    parser.add_argument(
        "--srt-dir",
        default="data/srt"
    )

    parser.add_argument(
        "--docx-dir",
        default="data/docx"
    )

    parser.add_argument(
        "--out-dir",
        default="output"
    )

    args = parser.parse_args()

    srt_dir = Path(args.srt_dir)

    docx_dir = Path(args.docx_dir)

    out_dir = Path(args.out_dir)

    db_dir = out_dir / "database"

    report_dir = out_dir / "reports"

    db_path = db_dir / "cnbc_makeit.sqlite3"

    print("=" * 65)
    print("CNBC Make It English Corpus Builder")
    print(f"Version: {VERSION}")
    print("=" * 65)

    db_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    report_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    conn = initialize_database(db_path)

    if srt_dir.exists():

        import_srt_files(
            conn,
            srt_dir
        )

    else:

        print(f"SRT目录不存在：{srt_dir}")

    if docx_dir.exists():

        import_docx_files(
            conn,
            docx_dir
        )

    else:

        print(f"DOCX目录不存在：{docx_dir}")

    print("\n正在生成报告……")

    export_word_frequency(
        conn,
        report_dir
    )

    export_category_report(
        conn,
        report_dir
    )

    export_phrase_report(
        conn,
        report_dir
    )

    export_document_report(
        conn,
        report_dir
    )

    export_context_report(
        conn,
        report_dir
    )

    export_summary(
        conn,
        report_dir
    )

    conn.close()

    print("\n" + "=" * 65)
    print("语料库构建完成")
    print("=" * 65)

    print(f"数据库：{db_path.resolve()}")
    print(f"报告目录：{report_dir.resolve()}")

    print("\n生成的报告：")

    for file in sorted(report_dir.glob("*.csv")):

        print(" -", file.name)


if __name__ == "__main__":

    main()
