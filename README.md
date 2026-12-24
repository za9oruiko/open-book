# open-book

An assistant for the ADN, the rules for carrying dangerous goods on the Danube, the Rhine and other inland waterways. Every answer names its paragraph and quotes it word for word.

How good is it? Whoever commands a vessel with dangerous goods [has to pass an official exam](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_2025de.pdf#page=840), and [may keep the rule book open](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_2025de.pdf#page=920) while doing it. The question catalogue is public and gives the right answers, so the assistant sits the same exam.

RESULTS

## How it works

```mermaid
flowchart LR
    Q[Question] --> D{Does the answer<br/>depend on a detail<br/>that is missing?}
    D -->|yes| B[Ask back]
    D -->|no| S[Look up:<br/>table rows, rules they name,<br/>search by words and meaning]
    S --> M[Language model<br/>answers and quotes]
    M --> C{Is the quote really<br/>in that paragraph?}
    C -->|yes| A[Answer with proof]
    C -->|no, twice| P[A person decides]
```

**The rules are cut where the law cuts them.** Each numbered paragraph is one passage, each definition and each special provision too. Only the ones over 1,500 characters are split, if possible between two sentences. With the same room for text, the search finds the right paragraph for 84% of the exam questions. The usual way, pieces of 1,000 characters, finds it for 79% at best. And only a passage that is a paragraph can be cited as one.

**Nothing gets lost on the way in.** Tests on the official PDFs prove that every letter is read exactly once and that every line ends up in a paragraph or a title. The file stores "≤" as a code without a meaning, and it still arrives as "≤". 10⁶ does not turn into 106. A footnote moves from the foot of the page to the paragraph it belongs to.

**Table rows are looked up, not searched.** Two tables with 3,624 rows hold the numbers for each substance. The assistant takes the rows of the UN number in the question (101 exam questions name one) and hands them to the model in words, not as a grid. The heading of each column names the paragraph that explains it, so that paragraph comes along too.

**It asks back, and the model has no say in it.** "What is the limited quantity for UN 1170?" has two answers, 1 L or 5 L, depending on the packing group. The code compares the table rows and asks if they disagree. A test goes through all 2,354 substances and nine columns: it asks in exactly the 926 cases where it must.

**The model never writes a paragraph number.** It points at a passage and quotes it. The code checks the quote and adds number and page. If the quote is not there word for word, the model gets one chance to correct itself. After that nothing of the answer is shown, only the closest paragraphs.

## Try it

You need Docker. The first start downloads the official PDFs and the search model, 150 MB in all, and takes a few minutes.

```sh
docker compose up --build      # http://127.0.0.1:8000
```

Search and questions back work without any key. For answers, copy `.env.example` to `.env` and enter an [OpenRouter](https://openrouter.ai) key, or the address of a model on your own machine.

## Measure it yourself

```sh
uv sync && export DATABASE_URL=postgresql://...     # PostgreSQL with pgvector
python -m openbook load
python -m openbook compare                          # the search, on official sources
python -m openbook exam search --papers             # two exam papers, about 60 questions
python -m openbook exam search --limit 1.00         # all 691 questions, stops at one dollar
python -m openbook score
```

The questions come from the [official catalogue](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_Fragenkatalog_2025_Allgemein_de.pdf). It holds 731 numbers, 40 of them withdrawn. A paper has 30 questions, a fixed number per topic, and 25 right answers pass it. The answers of each run are in [`results/`](results).

The search is measured on the 428 questions for which the catalogue names a narrow source, at most twelve passages.

| Same room for text, 10,000 characters | By words | By meaning | Both |
| --- | ---: | ---: | ---: |
| Cut by paragraph | 78% | 78% | **84%** |
| Cut every 1,000 characters, 200 overlap | 79% | 62% | 78% |

The model gets 16 passages. For 393 of the 428 questions (92%) the right paragraph is among them.

Search by words is BM25 in plain SQL. Search by meaning uses multilingual-e5-small, which runs on your own machine. The model is quantized, so on another processor these numbers can move by a point or two.

## Limits

- **Not legal advice.** A dangerous goods safety adviser makes the final decision, and the page says so.
- **A right letter is not a right reason.** The exam is multiple choice. That is why the table also shows how many answers came with a checked quote.
- **It reads text only.** 28 questions show a danger label or a sign, and the assistant does not see it. Drawings and charts in the rules arrive as loose words. One "≥", on page 64, is printed as an underlined ">" and is read as ">".
- **German only.** Rules, questions and search are in German.
- **The 2025 edition.** The database can hold several editions side by side, but only this one has been tested.
- **The rules are not in this repository.** The PDFs belong to the CCNR and are downloaded from its site with checked hashes.

## Code

Python 3.12, PostgreSQL with pgvector, FastAPI, no framework for the model calls.

| File | What it does |
| --- | --- |
| [`pdf.py`](openbook/pdf.py), [`rules.py`](openbook/rules.py), [`tables.py`](openbook/tables.py), [`exam.py`](openbook/exam.py) | Read the official PDFs |
| [`search.py`](openbook/search.py), [`assistant.py`](openbook/assistant.py) | Find what belongs to a question |
| [`details.py`](openbook/details.py) | Decide whether to ask back |
| [`answer.py`](openbook/answer.py), [`check.py`](openbook/check.py) | Get an answer and check its quotes |
| [`sit.py`](openbook/sit.py), [`score.py`](openbook/score.py), [`measure.py`](openbook/measure.py) | Sit the exam and count |

```sh
.venv/bin/playwright install chromium && .venv/bin/python -m pytest
```

MIT license for the code.
