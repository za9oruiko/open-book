// Pieces that the live page and the static demo share. Text always goes in as text, never as HTML.

export function element(name, text = "", kind = "") {
  const made = document.createElement(name);
  if (text) made.textContent = text;
  if (kind) made.className = kind;
  return made;
}

export function proof({ rule, quote, page, link }) {
  const box = element("figure", "", "proof");
  const caption = element("figcaption");
  const source = element("a", `page ${page} of the official PDF`);
  source.href = link;
  caption.append(element("span", rule, "plate"), source);
  if (rule.includes("Tabelle")) caption.append(element("span", "table row, written out as text"));
  box.append(caption);
  if (quote) box.append(element("blockquote", quote));
  return box;
}
