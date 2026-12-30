const chart = document.querySelector("#digitized-tree");
const tree = chart.querySelector("[data-tree]");
const editor = chart.querySelector("details");
const form = chart.querySelector("form");
const fields = form.elements;
const feedback = chart.querySelector("[role=status]");
const storageKey = "keng-elder-family-tree-v1";
const source = new URL("family-tree.json?v=3", import.meta.url);

const response = await fetch(source);
if (!response.ok) throw new Error("Could not load the family tree transcript.");
const transcript = await response.json();
let people = transcript;
try {
  const saved = JSON.parse(localStorage.getItem(storageKey));
  if (Array.isArray(saved)) {
    const savedById = new Map(saved.map((person) => [person.id, person]));
    people = transcript.map((person) => ({
      ...person,
      ...savedById.get(person.id),
      candidateReading: person.candidateReading,
      researchNote: person.researchNote,
    }));
  }
} catch {
  // The published transcription remains available when local storage is unavailable.
}

function personLabel(person) {
  return person.rank ? `${person.rank} · ${person.name}` : person.name;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function renderBranch(parent) {
  const list = document.createElement("ul");

  for (const person of people.filter((entry) => entry.parent === parent)) {
    const item = document.createElement("li");
    const name = element("strong", personLabel(person));
    name.lang = "zh-Hans";
    item.append(name);

    if (person.nameUnclear) item.append(element("span", "Name unclear", "tree-flag"));
    if (person.linkUnclear) item.append(element("span", "Relationship unclear", "tree-flag"));

    if (person.notes) {
      const note = element("div", person.notes, "tree-note");
      note.lang = "zh-Hans";
      item.append(note);
    }
    if (person.candidateReading) {
      const reading = element("strong", person.candidateReading);
      reading.lang = "zh-Hans";
      const candidate = element("p", "Possible reading ", "tree-candidate");
      candidate.append(reading);
      item.append(candidate, element("p", person.researchNote, "tree-note"));
    }
    if (people.some((entry) => entry.parent === person.id)) item.append(renderBranch(person.id));
    list.append(item);
  }
  return list;
}

function descendsFrom(person, ancestor) {
  for (let entry = person; entry; entry = people.find(({ id }) => id === entry.parent)) {
    if (entry.id === ancestor) return true;
  }
  return false;
}

function loadEntry() {
  const person = people.find(({ id }) => id === fields.person.value);
  fields.name.value = person.name;
  fields.rank.value = person.rank;
  fields.parent.replaceChildren(new Option("No parent shown", ""));
  for (const candidate of people) {
    if (!descendsFrom(candidate, person.id)) {
      fields.parent.add(new Option(personLabel(candidate), candidate.id));
    }
  }
  fields.parent.value = person.parent ?? "";
  fields.notes.value = person.notes;
  fields.nameUnclear.checked = person.nameUnclear;
  fields.linkUnclear.checked = person.linkUnclear;
}

function render(selected = people[0].id) {
  tree.replaceChildren(renderBranch(null));
  fields.person.replaceChildren(...people.map((person) => new Option(personLabel(person), person.id)));
  fields.person.value = selected;
  loadEntry();
}

fields.person.addEventListener("change", loadEntry);
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const id = fields.person.value;
  const name = fields.name.value.trim();
  if (!name) {
    feedback.textContent = "Enter a name or use □ for unreadable characters.";
    fields.name.focus();
    return;
  }

  const person = people.find((entry) => entry.id === id);
  Object.assign(person, {
    name,
    rank: fields.rank.value.trim(),
    parent: fields.parent.value || null,
    notes: fields.notes.value.trim(),
    nameUnclear: fields.nameUnclear.checked,
    linkUnclear: fields.linkUnclear.checked,
  });
  let message = "Saved in this browser.";
  try {
    localStorage.setItem(storageKey, JSON.stringify(people));
  } catch {
    message = "Updated for this visit. Download your copy to keep the changes.";
  }
  render(id);
  feedback.textContent = message;
});

chart.querySelector("[data-export]").addEventListener("click", () => {
  const file = new Blob([JSON.stringify(people, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = "keng-elder-family-tree.json";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
});

render();
editor.hidden = false;
