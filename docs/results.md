# Results

Whoever commands a vessel with dangerous goods [has to pass an official exam](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_2025de.pdf#page=840), and [may keep the rule book open](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_2025de.pdf#page=920) while doing it. The question catalogue is public and gives the right answers, so the assistant sits the same exam.

| Right answers | From memory | With the search | With the official paragraph |
| --- | ---: | ---: | ---: |
| claude-haiku-5.5 | 46 of 59 (78%) | 57 of 59 (97%) | 45 of 46 (98%) |
| qwen3.5-4b | 37 of 59 (63%) | 50 of 59 (85%) | 42 of 46 (91%) |

| With the search | Papers passed | Answers with proof | Right among these | Proof is the official paragraph | Seconds | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| claude-haiku-5.5 | 2 of 2 | 46 of 59 (78%) | 46 of 46 (100%) | 43 of 43 (100%) | 2 | $0.07 |
| qwen3.5-4b | 1 of 2 | 40 of 59 (68%) | 35 of 40 (88%) | 35 of 37 (95%) | 46 | $0.00 |

Two models sat the same two papers, one for dry cargo and one for tank vessels, drawn by the official rule, 59 different questions in all. Claude Haiku 5.5 answered through OpenRouter. Qwen3.5 with 4 billion parameters is free and ran on a laptop (`Q4_K_M`, llama.cpp b13678, temperature 0). A paper has 30 questions, and 25 right answers pass it.

- **With the rules open, Claude Haiku passes both papers, with 29 of 30 each.** From memory it fails the one for dry cargo with 22 and just passes the one for tank vessels with 25. The small model passes one paper of two, with 27 and 23, and fails both from memory.
- **All 46 answers of Claude Haiku that came with proof were right.** In daily use nobody would see the other 13, they go to a person. Seven of these ask for general knowledge that is not in the rules, such as the meaning of ppm. The two wrong answers are among the 13 as well. One is about a picture that the assistant does not see.
- **The last column skips the search.** The model gets the paragraph that the catalogue names, which is possible for 46 of the questions. On these 46 Claude Haiku gets 45 right this way, 44 with the search and 34 from memory.
- **59 questions are a small sample.** The true share with the search lies between 88% and 99% for Claude Haiku and between 73% and 92% for the small model (95% interval). The other 632 questions of the catalogue have not been asked yet.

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

The questions come from the [official catalogue](https://www.ccr-zkr.org/sites/default/files/2025-03/ADN_Fragenkatalog_2025_Allgemein_de.pdf). It holds 731 numbers, 40 of them withdrawn. The answers of each run are in [`results/`](../results).

The search is measured on the 428 questions for which the catalogue names narrow sources, at most twelve passages each.

| Same room for text, 10,000 characters | By words | By meaning | Both |
| --- | ---: | ---: | ---: |
| Cut by paragraph | 78% | 78% | **84%** |
| Cut every 1,000 characters, 200 overlap | 78% | 63% | 79% |

Question by question, with both searches: 41 are found only when the rules are cut by paragraph, 23 only when they are cut by length. The model gets 16 paragraphs. For 395 of the 428 questions (92%) the right one is among them.

Search by words is BM25 in plain SQL. Search by meaning uses multilingual-e5-small, which runs on your own machine. The model is quantized, so on another processor these numbers can move by a point or two.
