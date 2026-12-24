# open-book

**Answers questions about a rule book of 1,105 pages, and shows the rule behind every answer.**

The ADN is the law for carrying dangerous goods on the Danube, the Rhine and other inland waterways. You ask a question in German. The answer comes with its proof: the paragraph, quoted word for word, or the row of the substance table. Code checks that the quote is real. Without a real quote the assistant shows no answer and leaves the decision to a person.

**[Open the live demo](https://za9oruiko.github.io/open-book/)** (a whole exam paper with every answer, the wrong one included)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/demo-dark.png">
  <img src="docs/demo-light.png" alt="Two states of the page. Asked for the limited quantity of ethanol, the assistant asks back for the packing group. One click later it answers with one litre and shows row 1 of 2 of table A, page 395, as proof.">
</picture>

## How good is it?

Captains have to pass an official exam on these rules, with the book open. The questions are public, so the assistant sat the same exam: two papers, 59 different questions.

| | Right from memory | Right with the rules open | Papers passed | Answers with proof |
| --- | ---: | ---: | ---: | ---: |
| Claude Haiku 5.5 | 46 of 59 | **57 of 59** | 2 of 2 | 46, all right |
| Qwen3.5 4B, on a laptop | 37 of 59 | 50 of 59 | 1 of 2 | 40, of which 35 right |

In the exam every question needs an answer. In daily use only the answers with proof are shown. With Claude Haiku the other 13 would go to a person. [All results, and how to repeat them](docs/results.md)

## How it works

```mermaid
flowchart TB
    subgraph before[Before the model]
        direction LR
        Q[Question] --> D([Is a detail missing?]) -->|no| S[Search the rules]
        D -->|yes, ask back| Q
    end
    subgraph after[After the model]
        direction LR
        M[Answer with quotes] --> C([Are the quotes really there?]) -->|yes| A[Show it with proof]
        C -->|no| P[A person decides]
    end
    before --> after
```

- **The model cannot invent a source.** Code looks up every quote, word for word, in the paragraph it is said to come from.
- **It asks back.** "What is the limited quantity for ethanol?" has two answers, 1 L or 5 L. The code sees this in the table and asks for the packing group. The model has no say in it.
- **The rules are cut where the law cuts them,** paragraph by paragraph. The search then finds the right one for 84% of 428 exam questions. With the usual pieces of 1,000 characters it is 79%.
- **Tables are looked up, not searched.** If a question names a substance, the code takes its rows from the table.

[How it works in detail](docs/how-it-works.md)

## Run it

```sh
docker compose up --build      # http://127.0.0.1:8000
```

The first start downloads the official PDFs and the search model, 150 MB in all. Search and questions back work without a key. For answers, copy `.env.example` to `.env` and enter an [OpenRouter](https://openrouter.ai) key, or the address of a model on your own machine.

## Tests

211 tests run on every push. They compare the text with the official PDFs, letter by letter, and go through all 2,354 UN numbers of the substance table. They also calculate the published results again from the recorded answers.

## Limits

- **Not legal advice.** A dangerous goods safety adviser makes the final decision.
- **59 questions are a small sample,** and an exam uses the words of the law. Everyday words find less.
- **Text only, German only, the 2025 edition.** Pictures and drawings are not read.
- **The check proves that a quote is real,** not that it settles the question.

## Built with

Python 3.12, PostgreSQL with pgvector, FastAPI, and no framework for the model calls. [MIT license](LICENSE). The rules belong to the CCNR, are not in this repository and are downloaded from its site.
