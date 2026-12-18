const display = document.getElementById("display");
const errorBox = document.getElementById("error");
const historyList = document.getElementById("history");

async function loadHistory() {
  const res = await fetch("/api/history");
  if (!res.ok) return;
  const items = await res.json();
  historyList.replaceChildren(
    ...items.map((item) => {
      const li = document.createElement("li");
      li.textContent = `${item.expression} = ${item.result}`;
      return li;
    })
  );
}

async function evaluate() {
  errorBox.textContent = "";
  const res = await fetch("/api/calculate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expression: display.value }),
  });
  const body = await res.json();
  if (!res.ok) {
    errorBox.textContent = typeof body.detail === "string" ? body.detail : "入力内容を確認してください";
    return;
  }
  display.value = body.result;
  await loadHistory();
}

document.querySelectorAll("[data-key]").forEach((btn) =>
  btn.addEventListener("click", () => { display.value += btn.dataset.key; })
);
document.getElementById("btn-clear").addEventListener("click", () => {
  display.value = "";
  errorBox.textContent = "";
});
document.getElementById("btn-equals").addEventListener("click", evaluate);
display.addEventListener("keydown", (e) => { if (e.key === "Enter") evaluate(); });

fetch("/health").then((r) => r.json()).then((h) => {
  document.getElementById("version").textContent = `version: ${h.version}`;
});
loadHistory();
