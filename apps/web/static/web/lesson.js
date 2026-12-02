/* Страница урока: табы упражнений, подсказка/проверка/решение, интерактивный тест. */
(function () {
  const { bi, el, post } = App;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  /* ---------- Навигация по секциям урока ---------- */
  const navLinks = $$(".lesson-nav__item[data-section-link]");
  if (navLinks.length) {
    const setActiveNav = (id) => {
      navLinks.forEach((link) => link.classList.toggle("is-active", link.dataset.sectionLink === id));
    };
    navLinks.forEach((link) => link.addEventListener("click", () => setActiveNav(link.dataset.sectionLink)));
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        const visible = entries.filter((en) => en.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible.length) setActiveNav(visible[0].target.id);
      }, { rootMargin: "-20% 0px -65% 0px", threshold: 0 });
      navLinks.forEach((link) => {
        const target = document.getElementById(link.dataset.sectionLink);
        if (target) io.observe(target);
      });
    }
  }

  const MSG = {
    login: ["Войдите в систему, чтобы продолжить.", "Dawam etiw ushın sistemaǵa kiriń."],
    ok: ["✅ Все проверки пройдены!", "✅ Barlıq tekseriwler ótti!"],
    fail: ["❌ Проверка не пройдена.", "❌ Tekseriw ótpedi."],
    timeout: ["⏱ Время выполнения истекло (5 с).", "⏱ Orınlaw waqtı pitti (5 s)."],
    disabled: ["Автопроверка на этом сервере отключена. Сравните свой код с решением.", "Bul serverde avtomat tekseriw óshirilgen. Kodıńızdı sheshim menen salıstırıń."],
    empty: ["Сначала напишите код.", "Aldın kod jazıń."],
    error: ["Ошибка. Попробуйте ещё раз.", "Qátelik. Qaytadan urınıp kóriń."],
  };
  const m = (k) => bi(MSG[k][0], MSG[k][1]);

  function show(box, cls, nodes) {
    box.hidden = false;
    box.className = "out " + cls;
    box.replaceChildren(...nodes);
  }

  async function guarded(box, fn) {
    try { return await fn(); }
    catch (e) {
      show(box, "out--bad", [m(e.status === 401 ? "login" : "error")]);
      return null;
    }
  }

  /* ---------- Упражнения ---------- */
  const exercises = $("#exercises");
  if (exercises) {
    const tabs = $$(".tab", exercises);
    const panels = $$(".panel", exercises);

    tabs.forEach((tab) => tab.addEventListener("click", () => {
      tabs.forEach((t) => t.classList.toggle("is-active", t === tab));
      panels.forEach((p) => p.classList.toggle("is-active", p.dataset.panel === tab.dataset.tab));
    }));

    // Tab в редакторе вставляет 4 пробела
    $$(".editor", exercises).forEach((ta) => ta.addEventListener("keydown", (e) => {
      if (e.key !== "Tab") return;
      e.preventDefault();
      const s = ta.selectionStart;
      ta.setRangeText("    ", s, ta.selectionEnd, "end");
    }));

    panels.forEach((panel) => {
      const out = $("[data-out]", panel);
      const hintBox = $("[data-hint]", panel);
      const solBox = $("[data-solution]", panel);
      const editor = $(".editor", panel);

      panel.addEventListener("click", async (e) => {
        const btn = e.target.closest("[data-act]");
        if (!btn) return;
        const act = btn.dataset.act;

        if (act === "hint") {
          const data = await guarded(out, () => post(panel.dataset.hintUrl));
          if (!data) return;
          hintBox.hidden = false;
          hintBox.replaceChildren(bi("💡 " + data.hint.ru, "💡 " + data.hint.qq));
        }

        if (act === "solution") {
          const ask = exercises.dataset["solutionConfirm" + (App.lang() === "qq" ? "Qq" : "Ru")];
          if (!confirm(ask)) return;
          const data = await guarded(out, () => post(panel.dataset.solutionUrl));
          if (!data) return;
          solBox.hidden = false;
          solBox.innerHTML = data.code_html +
            '<div data-l="ru">' + data.explanation_html.ru + '</div>' +
            '<div data-l="qq">' + data.explanation_html.qq + '</div>';
        }

        if (act === "check") {
          if (!editor.value.trim()) { show(out, "out--info", [m("empty")]); return; }
          btn.disabled = true;
          const data = await guarded(out, () => post(panel.dataset.checkUrl, { code: editor.value }));
          btn.disabled = false;
          if (!data) return;
          if (data.disabled) { show(out, "out--info", [m("disabled")]); return; }
          if (data.ok) {
            show(out, "out--ok", [m("ok")]);
            $(`.tab[data-tab="${panel.dataset.panel}"]`, exercises).classList.add("is-solved");
          } else if (data.timeout) {
            show(out, "out--bad", [m("timeout")]);
          } else {
            const pre = document.createElement("div");
            pre.textContent = data.output || "";
            show(out, "out--bad", [m("fail"), pre]);
          }
        }
      });
    });
  }

  /* ---------- Тест ---------- */
  const quiz = $("#quiz");
  if (!quiz) return;
  const body = $("#quiz-body", quiz);
  const startBtn = $("#quiz-start", quiz);
  const LETTERS = ["A", "B", "C", "D"];
  let state = null;     // ответ сервера (вопросы на обоих языках)
  let answered = 0;

  async function startQuiz() {
    startBtn.disabled = true;
    try {
      state = await post(quiz.dataset.startUrl);
    } catch (e) {
      body.replaceChildren(el("div", "out out--bad", [m(e.status === 401 ? "login" : "error")]));
      return;
    } finally { startBtn.disabled = false; }
    render();
  }

  function render() {
    startBtn.hidden = true;
    answered = state.questions.filter((q) => q.review).length;
    const progress = el("div", "quiz__progress", [
      el("div", "muted small", [bi("Ответов: ", "Juwap berildi: "), el("strong", "", [])]),
      el("div", "bar", [el("div", "bar__fill", [])]),
    ]);
    progress.dataset.progress = "1";
    const list = state.questions.map((q, i) => renderQuestion(q, i));
    body.replaceChildren(progress, ...list, el("div", "", []));
    updateProgress();
    if (state.finished) showResult(state.score, state.passed);
  }

  function updateProgress() {
    const p = $("[data-progress]", body);
    $("strong", p).textContent = answered + "/" + state.total;
    $(".bar__fill", p).style.width = (100 * answered / state.total) + "%";
  }

  function renderQuestion(q, i) {
    const box = el("div", "q", []);
    box.dataset.qid = q.id;
    box.append(el("div", "q__title", [(i + 1) + ". ", bi(q.text.ru, q.text.qq)]));
    const opts = el("div", "q__opts", []);
    q.options.forEach((o, idx) => {
      const b = el("button", "opt", [LETTERS[idx] + ") ", bi(o.ru, o.qq)]);
      b.type = "button";
      b.addEventListener("click", () => choose(q, box, idx));
      opts.append(b);
    });
    box.append(opts);
    if (q.review) applyReview(box, q.review);
    return box;
  }

  function applyReview(box, r) {
    const btns = $$(".opt", box);
    btns.forEach((b) => (b.disabled = true));
    btns[r.correct].classList.add("is-correct");
    if (!r.is_correct && r.your !== null) btns[r.your].classList.add("is-wrong");
    $(".q__explain", box)?.remove();
    box.append(el("div", "q__explain", [
      el("strong", "", [r.is_correct ? bi("Верно! ", "Durıs! ") : bi("Неверно. ", "Nadurıs. ")]),
      bi(r.explanation.ru, r.explanation.qq),
    ]));
  }

  async function choose(q, box, idx) {
    $$(".opt", box).forEach((b) => (b.disabled = true));
    let data;
    try {
      data = await post("/api/quiz/" + state.attempt_id + "/answer/", { question_id: q.id, option: idx });
    } catch (e) {
      $$(".opt", box).forEach((b) => (b.disabled = false));
      box.append(el("div", "out out--bad", [m(e.status === 401 ? "login" : "error")]));
      return;
    }
    q.review = data.review;
    applyReview(box, data.review);
    answered += 1;
    updateProgress();
    if (data.finished) showResult(data.score, data.passed);
  }

  function showResult(score, passed) {
    $(".result", body)?.remove();
    const res = el("div", "result " + (passed ? "result--pass" : "result--fail"), [
      el("div", "result__score", [bi("Результат: ", "Nátiyje: "), score + "/" + state.total]),
      el("div", "", [passed
        ? bi("🎉 Тест сдан!", "🎉 Test tapsırıldı!")
        : bi("Тест не зачтён: нужно не менее " + state.threshold + " правильных ответов. Вопросы и варианты будут перемешаны.",
             "Test esapqa alınbadı: keminde " + state.threshold + " durıs juwap kerek. Sorawlar hám variantlar aralastırıladı.")]),
    ]);
    if (!passed) {
      const retry = el("button", "btn", [bi("🔄 Пересдать тест", "🔄 Qayta tapsırıw")]);
      retry.type = "button";
      retry.addEventListener("click", async () => {
        retry.disabled = true;
        await startQuiz();
        body.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      res.append(el("div", "", [retry]));
    }
    body.append(res);
    res.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  if (startBtn) startBtn.addEventListener("click", startQuiz);
})();
