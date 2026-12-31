// Filter the event list while typing.
const search = document.getElementById("search");
if (search) {
  const items = [...document.querySelectorAll(".events li")];
  search.addEventListener("input", () => {
    const term = search.value.trim().toLowerCase();
    for (const item of items) {
      item.hidden = !item.textContent.toLowerCase().includes(term);
    }
    document.getElementById("no-results").hidden = items.some((item) => !item.hidden);
  });
}

// Prevent a double click from submitting a form twice.
for (const form of document.querySelectorAll("form")) {
  form.addEventListener("submit", () => {
    form.querySelector("button").disabled = true;
  });
}
// Re-enable buttons when the browser restores the page with Back.
window.addEventListener("pageshow", () => {
  for (const button of document.querySelectorAll("form button")) button.disabled = false;
});
