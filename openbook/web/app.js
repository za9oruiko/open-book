import { proof, element } from "./parts.js";

const form = document.querySelector("#form");
const field = document.querySelector("#question");
const wait = document.querySelector("#wait");
const card = document.querySelector("#answer");
const button = form.querySelector("button");

const HEADINGS = {
  answered: "Answer",
  needs_detail: "One detail is missing",
  no_proof: "No answer with proof, please read the rules yourself",
  no_model: "No language model is set up, so here is what the search found",
};

function show(asked, reply) {
  card.replaceChildren(element("h2", HEADINGS[reply.status]));
  if (reply.text) card.append(element("p", reply.text, "big"));
  if (reply.reason) card.append(element("p", reply.reason));
  const choices = Object.entries(reply.choices);
  if (choices.length) {
    const list = element("div", "", "choices");
    for (const [detail, value] of choices) {
      const choice = element("button");
      choice.type = "button";
      choice.append(element("strong", detail), element("span", value || "no entry"));
      choice.addEventListener("click", () => {
        field.value = `${asked} ${detail}`;
        form.requestSubmit();
      });
      list.append(choice);
    }
    card.append(list);
  }
  if (reply.rules.length) {
    if (reply.status !== "no_model") {
      card.append(element("h3", reply.status === "answered" ? "Proof" : "Closest paragraphs"));
    }
    card.append(...reply.rules.map(proof));
  }
  card.hidden = false;
}

async function ask() {
  const asked = field.value.trim();
  button.disabled = true;
  card.hidden = true;
  wait.textContent = "Reading the rules …";
  try {
    const reply = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: asked }),
    });
    const body = await reply.json();
    if (!reply.ok) throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${reply.status}`);
    show(asked, body);
    wait.textContent = "";
  } catch (error) {
    wait.textContent = `No answer: ${error.message}`;
  } finally {
    button.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  ask();
});
document.querySelector(".examples").addEventListener("click", (event) => {
  if (event.target.tagName !== "BUTTON") return;
  field.value = event.target.textContent;
  form.requestSubmit();
});
