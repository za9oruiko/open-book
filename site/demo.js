import { element, proof } from "./parts.js";

const list = document.querySelector("#paper");

function question({ text, options, right, choice, reason, proven, rules }, index) {
  const box = element("details");
  box.dataset.wrong = choice !== right;
  box.dataset.unproven = !proven;

  const summary = element("summary");
  const mark = choice === right ? element("span", "✓ Right", "mark good") : element("span", "✗ Wrong", "mark bad");
  summary.append(element("span", index + 1, "number"), mark, element("span", text));

  const inside = element("div", "", "inside");
  const choices = element("ul", "", "options");
  for (const [letter, option] of Object.entries(options)) {
    const line = element("li", `${letter}) ${option}`);
    if (letter === right) line.classList.add("official");
    if (letter === choice) line.classList.add("chosen");
    const notes = [letter === right && "official answer", letter === choice && "chosen"].filter(Boolean);
    if (notes.length) line.append(" ", element("small", notes.join(", ")));
    choices.append(line);
  }
  inside.append(choices, element("p", reason));
  if (text.includes("abgebildet")) {
    inside.append(element("p", "This question shows a picture. The assistant reads text only and did not see it.", "note"));
  }
  if (!proven) inside.append(element("p", "No proof: the assistant would pass this question on to a person.", "note"));
  inside.append(...rules.map(proof));

  box.append(summary, inside);
  const item = element("li");
  item.append(box);
  return item;
}

function tile(label, value, note) {
  const box = element("div");
  box.append(element("span", label), element("b", value), element("span", note));
  return box;
}

const { model, answers, pass, seconds } = await (await fetch("paper.json")).json();
const right = answers.filter((answer) => answer.choice === answer.right).length;
const proven = answers.filter((answer) => answer.proven);
document.querySelector("#score").append(
  tile("Right answers", `${right} of ${answers.length}`, `${pass} are enough to pass`),
  tile("With proof", `${proven.length} of ${answers.length}`,
    `${proven.filter((answer) => answer.choice === answer.right).length} of these are right`),
  tile("Time per question", `${seconds} s`, `${model}`),
);
list.append(...answers.map(question));
document.querySelector("#about").textContent =
  "The 30 questions were drawn by the official rule, a fixed number for each topic. Questions: CCNR question "
  + "catalogue ADN 2025. Quotes: ADN 2025, German edition of the CCNR. This is not legal advice.";

document.querySelector(".filters").addEventListener("click", ({ target }) => {
  if (target.tagName !== "BUTTON") return;
  for (const button of target.parentElement.children) button.setAttribute("aria-pressed", button === target);
  for (const box of list.querySelectorAll("details")) {
    box.parentElement.hidden = target.dataset.show !== "all" && box.dataset[target.dataset.show] !== "true";
  }
});
