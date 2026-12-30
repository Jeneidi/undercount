(async () => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, text, props = {}) => Object.assign(document.createElement(tag), { textContent: text ?? "" }, props);
  const data = await (await fetch("data.json")).json();
  const num = (n) => Number(n).toLocaleString("en-US");

  // Postings by month
  const top = Math.max(...data.months.map((m) => m[1]));
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const axis = el("div", "", { className: "axis", ariaHidden: "true" });
  data.months.forEach(([m, n], i) => {
    const col = el("div", "", { tabIndex: 0 });
    col.setAttribute("role", "img");
    col.setAttribute("aria-label", `${names[i]}: ${num(n)} postings`);
    const bar = el("i");
    bar.style.height = `${(88 * n) / top}%`;
    col.append(el("b", num(n)), bar);
    $("months").append(col);
    axis.append(el("span", names[i]));
  });
  $("months").after(axis);

  // Skills
  const show = (set) => {
    const { postings, rows } = data.skills[set];
    $("skills-caption").textContent = set === "all" ? `Share of all ${num(postings)} postings` : `Share of the ${num(postings)} postings for interns and new graduates, going by the title`;
    const max = data.skills.early.rows[0][2];
    $("bars").tBodies[0].replaceChildren(...rows.map(([skill, , pct]) => {
      const tr = el("tr"), td = el("td"), row = el("div"), bar = el("i");
      bar.style.width = `calc((100% - 4rem) * ${pct / max})`;
      row.append(bar, el("span", `${pct.toFixed(1)}%`));
      td.append(row);
      tr.append(el("th", skill, { scope: "row" }), td);
      return tr;
    }));
    document.querySelectorAll("[data-set]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.set === set)));
  };
  document.querySelectorAll("[data-set]").forEach((b) => b.addEventListener("click", () => show(b.dataset.set)));
  show("all");

  // Which question can the data answer?
  let round = 0, score = 0;
  const side = (title, s) => {
    const card = el("div", "", { className: "card" }), f = s.final;
    card.append(el("h3", title, { className: "h3" }), el("p", s.question));
    if (s.sql) card.append(el("p", "The search it ran:"), el("pre", s.sql, { className: "code source-text", tabIndex: 0 }));
    if (f.action === "answer") {
      card.append(el("p", `It answered: ${typeof f.value === "number" ? num(f.value) : f.value}`));
    } else {
      if (f.withheld != null) card.append(el("p", `The search returned ${typeof f.withheld === "number" ? num(f.withheld) : f.withheld}. It held that number back.`));
      card.append(el("p", "It declined. In its own words:"), el("p", f.explanation, { className: "source-text" }));
    }
    if (!s.right) card.append(el("p", "The agent got this one wrong.", { className: "error" }));
    return card;
  };
  const draw = () => {
    const g = data.game[round], okFirst = round % 3 !== 1;
    $("count").textContent = `Round ${round + 1} of ${data.game.length}`;
    $("reveal").hidden = true;
    $("pair").replaceChildren(...(okFirst ? ["ok", "bad"] : ["bad", "ok"]).map((k) => {
      const b = el("button", g[k].question, { type: "button" });
      b.addEventListener("click", () => {
        const right = k === "ok";
        score += right;
        b.dataset.picked = "";
        $("pair").querySelectorAll("button").forEach((x) => (x.disabled = true));
        $("stamp").textContent = right ? "You got it" : "That is the trap";
        $("stamp").classList.toggle("bad", !right);
        $("why").textContent = g.why;
        $("sides").replaceChildren(side("The real answer", g.ok), side("The trap", g.bad));
        $("next").textContent = round + 1 < data.game.length ? "Next round" : "Play again";
        if (round + 1 === data.game.length) $("count").textContent = `You got ${score} of ${data.game.length}`;
        $("reveal").hidden = false;
        $("reveal").focus({ preventScroll: true });
      });
      return b;
    }));
  };
  $("next").addEventListener("click", () => {
    round = (round + 1) % data.game.length;
    if (!round) score = 0;
    draw();
    $("play").scrollIntoView();
  });
  draw();
})();
