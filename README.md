# open-book

An assistant for the ADN, the rules for carrying dangerous goods on the Danube, the Rhine and other inland waterways. Every answer comes with its proof: the paragraph, quoted word for word, or the row of the substance table. Without proof it gives no answer, and a person decides.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/demo-dark.png">
  <img src="docs/demo-light.png" alt="Two states of the page. Asked for the limited quantity of ethanol, the assistant asks back for the packing group. One click later it answers with one litre and shows row 1 of 2 of table A, page 395, as proof.">
</picture>

How good is it? Whoever commands a vessel with dangerous goods [has to pass an official exam](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_2025de.pdf#page=840), and [may keep the rule book open](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_2025de.pdf#page=920) while doing it. The question catalogue is public and gives the right answers, so the assistant sits the same exam.

| Right answers | From memory | With the search | With the official paragraph |
| --- | ---: | ---: | ---: |
| qwen3.5-4b | 37 of 59 (63%) | 50 of 59 (85%) | 42 of 46 (91%) |

| With the search | Papers passed | Answers with proof | Right among these | Proof is the official paragraph | Seconds | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| qwen3.5-4b | 1 of 2 | 40 of 59 (68%) | 35 of 40 (88%) | 34 of 37 (92%) | 46 | $0.00 |

This is a trial with a small free model on a laptop, Qwen3.5 with 4 billion parameters (`Q4_K_M`, llama.cpp b13678, temperature 0). It sat one paper for dry cargo and one for tank vessels, drawn by the official rule, 59 different questions in all. A paper has 30 questions, and 25 right answers pass it.

- **With the rules open it passes one of the two.** It gets 27 right for dry cargo and 23 for tank vessels. From memory it fails both, with 18 and 20.
- **In daily use it would say less.** The exam counts every letter. A user only sees an answer whose quotes were found in the rules. That leaves 35 of the 50 right ones, 21 for dry cargo and 14 for tank vessels. The rest goes to a person.
- **The last column skips the search.** The model gets the paragraph that the catalogue names, which is possible for 46 of the questions. On these 46 it gets 42 right this way, 38 with the search and 25 from memory.
- **59 questions are a small sample.** The true share with the search lies between 73% and 92% (95% interval).

[The paper for dry cargo](https://13i4notbih-rgb.github.io/open-book/) can be read question by question, wrong answers included.

## How it works

```mermaid
flowchart LR
    Q[Question] --> D{Does the answer<br/>depend on a detail<br/>that is missing?}
    D -->|yes| B[Ask back]
    D -->|no| S[Look up:<br/>table rows, rules they name,<br/>search by words and meaning]
    S --> M[Language model<br/>answers and quotes]
    M --> C{Is each quote word for word<br/>in its paragraph?}
    C -->|yes| A[Answer with proof]
    C -->|no, twice| P[A person decides]
```

**The rules are cut where the law cuts them.** Each numbered paragraph is one passage, each definition and each special provision too. Only the ones over 1,500 characters are split, if possible between two sentences. With the same room for text, the search finds the right paragraph for 84% of 428 exam questions. The usual way, pieces of 1,000 characters, finds it for 78%. And only a passage that is a paragraph can be cited as one.

**Nothing gets lost on the way in.** Tests compare the text with the official PDFs. No letter is missing or read twice. Outside the tables of substances, every line with content ends up in a paragraph or a title, except one heading whose only paragraph is deleted. The file stores "≤" as a code without a meaning, and it still arrives as "≤". 10⁶ does not turn into 106. A footnote moves from the foot of the page to the paragraph it belongs to.

**Table rows are looked up, not searched.** Two tables with 3,624 rows hold the numbers for each substance. When a question names a substance, by its UN number (101 exam questions do) or by the name the table prints, the assistant takes the rows that fit, up to twelve, and hands them to the model in words, not as a grid. The table also names the paragraph that explains a column. If the question is about the blue cones, for example, 7.1.5 comes along.

**It asks back, and the model has no say in it.** "What is the limited quantity for ethanol?" has two answers, 1 L or 5 L, depending on the packing group. For sulphuric acid it depends on which of four UN numbers is meant. The code compares the rows of table A and asks for the detail that tells them apart. Tests go through all 2,354 UN numbers and 1,661 names, with nine columns each. Whenever the rows disagree it asks, and every possible reply ends in one value. The only exception is UN 2037: nine gas cartridges that differ in nothing but the code the question asks for.

**The model cannot invent a source.** It points at a passage and quotes it. The code looks the quote up there, in one piece. Only spaces, capitals and the kind of dash or quotation mark may differ. Then it adds paragraph and page. The quote on the page is the text of the rules, not what the model typed. In a table row the model may skip cells, but the page shows the whole row, written out as text. A paragraph number that the model was never shown counts as a mistake too. The model gets one chance to correct itself. After that nothing of the answer is shown, only the closest paragraphs.

## Try it

You need Docker. The first start downloads the official PDFs and the search model, 150 MB in all, and takes a few minutes.

```sh
docker compose up --build      # http://127.0.0.1:8000
```

Search and questions back work without any key. For answers, copy `.env.example` to `.env` and enter an [OpenRouter](https://openrouter.ai) key, or the address of a model on your own machine.

## Measure it yourself

You need [uv](https://docs.astral.sh/uv/) and a PostgreSQL with pgvector. Its address goes into `.env` too, see `.env.example`.

```sh
alias openbook="uv run --env-file .env python -m openbook"
openbook load
openbook compare                    # the search, on official sources
openbook exam search --papers       # two exam papers, about 60 questions
openbook exam search --limit 1.00   # all 691 questions, no new one after a dollar
openbook score
```

The questions come from the [official catalogue](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_Fragenkatalog_2025_Allgemein_de.pdf). It holds 731 numbers, 40 of them withdrawn. The answers of each run are in [`results/`](results).

The search is measured on the 428 questions for which the catalogue names narrow sources, at most twelve passages each.

| Same room for text, 10,000 characters | By words | By meaning | Both |
| --- | ---: | ---: | ---: |
| Cut by paragraph | 78% | 78% | **84%** |
| Cut every 1,000 characters, 200 overlap | 78% | 63% | 78% |

Question by question, with both searches: 47 are found only when the rules are cut by paragraph, 24 only when they are cut by length. The model gets 16 paragraphs. For 395 of the 428 questions (92%) the right one is among them.

Search by words is BM25 in plain SQL. Search by meaning uses multilingual-e5-small, which runs on your own machine. The model is quantized, so on another processor these numbers can move by a point or two.

## Limits

- **Not legal advice.** A dangerous goods safety adviser makes the final decision, and the page says so.
- **A right letter is not a right reason.** The exam is multiple choice. That is why the table also shows how many answers came with a checked quote. The check proves that the quote is real, not that it settles the question. Five of the 40 answers with proof are wrong. And asked for the packing group of ethanol, the small model says II, although the rows it quotes say II and III.
- **The exam uses the words of the rules, people do not.** "Darf man an Bord rauchen?" finds the ban on smoking. "Darf an Deck geraucht werden, wenn gefährliche Güter an Bord sind?" misses it, and the page shows the closest paragraphs instead of an answer.
- **It reads text only.** 29 questions come with a picture, almost always a danger label, and the assistant does not see it. Drawings, charts and small tables inside a paragraph arrive as loose words. One "≥", on page 64, is printed as an underlined ">" and is read as ">".
- **A name has to be the one the table prints.** "Benzin" brings the rows of UN 1203. "Diesel" brings none, because the table says "Dieselkraftstoff".
- **It asks back for table A only.** Table C, for tank vessels, often has more than one row per substance too. There the model gets the rows and has to say what the answer depends on.
- **German only.** Rules, questions and search are in German.
- **The 2025 edition.** The database can hold several editions side by side, but only this one has been tested.
- **The rules are not in this repository.** The PDFs belong to the CCNR and are downloaded from its site with checked hashes.

## Code

Python 3.12, PostgreSQL with pgvector, FastAPI, no framework for the model calls.

| File | What it does |
| --- | --- |
| [`pdf.py`](openbook/pdf.py), [`rules.py`](openbook/rules.py), [`tables.py`](openbook/tables.py), [`exam.py`](openbook/exam.py) | Read the official PDFs |
| [`search.py`](openbook/search.py), [`assistant.py`](openbook/assistant.py) | Find what belongs to a question |
| [`details.py`](openbook/details.py) | Pick the table rows, decide whether to ask back |
| [`answer.py`](openbook/answer.py), [`check.py`](openbook/check.py) | Get an answer, check its quotes |
| [`sit.py`](openbook/sit.py), [`score.py`](openbook/score.py), [`measure.py`](openbook/measure.py) | Sit the exam and count |

```sh
uv run playwright install chromium && uv run python -m pytest
```

MIT license for the code.
