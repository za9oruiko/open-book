# How it works

**The rules are cut where the law cuts them.** Each numbered paragraph is one passage, each definition and each special provision too. Only the ones over 1,500 characters are split, if possible between two sentences. With the same room for text, the search finds the right paragraph for 84% of 428 exam questions. The usual way, pieces of 1,000 characters, finds it for 79%. And only a passage that is a paragraph can be cited as one.

**Nothing gets lost on the way in.** Tests compare the text with the official PDFs. No letter is missing or read twice. Outside the tables of substances, every line with content ends up in a paragraph or a title, except one heading whose only paragraph is deleted. The file stores "≤" as a code without a meaning, and it still arrives as "≤". 10⁶ does not turn into 106. A footnote moves from the foot of the page to the paragraph it belongs to.

**Table rows are looked up, not searched.** Two tables with 3,624 rows hold the numbers for each substance. When a question names a substance, by its UN number (101 exam questions do) or by the name the table prints, the assistant takes the rows that fit, up to twelve, and hands them to the model in words, not as a grid. The table also names the paragraph that explains a column. If the question is about the blue cones, for example, 7.1.5 comes along.

**It asks back, and the model has no say in it.** "What is the limited quantity for ethanol?" has two answers, 1 L or 5 L, depending on the packing group. For sulphuric acid it depends on which of four UN numbers is meant. The code compares the rows of table A and asks for the detail that tells them apart. Tests go through all 2,354 UN numbers and 1,661 names, with nine columns each. Whenever the rows disagree it asks, and every possible reply ends in one value. The only exception is UN 2037: nine gas cartridges that differ in nothing but the code the question asks for.

**The model cannot invent a source.** It points at a passage and quotes it. The code looks the quote up there, in one piece. Only spaces, capitals and the kind of dash or quotation mark may differ. Then it adds paragraph and page. The quote on the page is the text of the rules, not what the model typed. In a table row the model may skip cells, but the page shows the whole row, written out as text. A paragraph number that the model was never shown counts as a mistake too. The model gets one chance to correct itself. After that nothing of the answer is shown, only the closest paragraphs.

## Limits

- **Not legal advice.** A dangerous goods safety adviser makes the final decision, and the page says so.
- **A right letter is not a right reason.** The exam is multiple choice. That is why the table also shows how many answers came with a checked quote. The check proves that the quote is real, not that it settles the question. Of the small model's 40 answers with proof, five are wrong. And asked for the packing group of ethanol, it says II, although the rows it quotes say II and III. Claude Haiku names both.
- **The exam uses the words of the rules, people do not.** "Darf man an Bord rauchen?" finds the ban on smoking. "Darf an Deck geraucht werden, wenn gefährliche Güter an Bord sind?" misses it, and the page shows the closest paragraphs instead of an answer.
- **It reads text only.** 29 questions come with a picture, almost always a danger label, and the assistant does not see it. Drawings, charts and small tables inside a paragraph arrive as loose words. One "≥", on page 64, is printed as an underlined ">" and is read as ">".
- **A name has to be the one the table prints.** "Benzin" brings the rows of UN 1203. "Diesel" brings none, because the table says "Dieselkraftstoff".
- **It asks back for table A only.** Table C, for tank vessels, often has more than one row per substance too. There the model gets the rows and has to say what the answer depends on.
- **German only.** Rules, questions and search are in German.
- **The 2025 edition.** The database can hold several editions side by side, but only this one has been tested.
- **The rules are not in this repository.** The PDFs belong to the CCNR and are downloaded from its site with checked hashes.
