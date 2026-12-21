import {
  analyzeInquiry,
  ApiError,
  getBusinessProfile,
  getInquiries,
  getInquiry,
  importInquiriesCsv,
  updateBusinessProfile,
} from "./api.js";

const state = { inquiries: [], selectedInquiryId: null, activePage: "inquiries" };
const elements = {
  inquiryList: document.querySelector("#inquiry-list"),
  detailPanel: document.querySelector("#detail-panel"),
  listCaption: document.querySelector("#list-caption"),
  navCount: document.querySelector("#nav-count"),
  toast: document.querySelector("#toast"),
  profileForm: document.querySelector("#profile-form"),
  profileMessage: document.querySelector("#profile-message"),
  saveProfileButton: document.querySelector("#save-profile-button"),
  csvFileInput: document.querySelector("#csv-file-input"),
  csvImportButton: document.querySelector("#csv-import-button"),
  csvImportReport: document.querySelector("#csv-import-report"),
};

const dateFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
});
const fullDateFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const statusLabels = { new: "Новое", analyzed: "Проанализировано", completed: "Завершено" };
const priorityLabels = { low: "Низкий", medium: "Средний", high: "Высокий" };
const categoryLabels = {
  complaint: "Жалоба",
  delivery: "Доставка",
  order_status: "Статус заказа",
  refund: "Возврат",
  consultation: "Консультация",
};
let toastTimer;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function showToast(message, isError = false) {
  elements.toast.textContent = message;
  elements.toast.classList.toggle("is-error", isError);
  elements.toast.classList.add("is-visible");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => elements.toast.classList.remove("is-visible"), 3600);
}

function formatDate(value, formatter = dateFormatter) {
  if (!value) return "Дата не указана";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Дата не указана" : formatter.format(date);
}

function formatCategory(category) {
  if (typeof category !== "string") return category;
  const normalizedCategory = category.trim().toLowerCase().replace(/[\s-]+/g, "_");
  return Object.hasOwn(categoryLabels, normalizedCategory)
    ? categoryLabels[normalizedCategory]
    : category;
}

function setLoading(container, message) {
  container.replaceChildren();
  const loading = node("div", "loading-state");
  loading.append(node("span", "spinner"), node("span", "", message));
  container.append(loading);
}

function updateStats() {
  const inquiries = state.inquiries;
  document.querySelector("#stat-total").textContent = String(inquiries.length);
  document.querySelector("#stat-new").textContent = String(inquiries.filter((item) => item.status === "new").length);
  document.querySelector("#stat-analyzed").textContent = String(inquiries.filter((item) => item.status === "analyzed").length);
  document.querySelector("#stat-high").textContent = String(inquiries.filter((item) => item.priority === "high").length);
  elements.navCount.textContent = String(inquiries.length);
  elements.listCaption.textContent = inquiries.length
    ? `${inquiries.length} ${pluralize(inquiries.length, "обращение", "обращения", "обращений")}`
    : "Пока нет обращений";
}

function pluralize(number, one, few, many) {
  const mod10 = number % 10;
  const mod100 = number % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

function badge(text, modifier) {
  return node("span", `status-badge ${modifier}`, text);
}

function renderInquiryList() {
  elements.inquiryList.replaceChildren();
  if (state.inquiries.length === 0) {
    const empty = node("div", "empty-list");
    empty.append(node("h3", "", "Здесь пока тихо"));
    empty.append(node("p", "", "Когда появятся клиентские обращения, они отобразятся в этом списке."));
    elements.inquiryList.append(empty);
    return;
  }

  for (const inquiry of state.inquiries) {
    const row = node("button", "inquiry-row");
    row.type = "button";
    row.classList.toggle("is-selected", inquiry.id === state.selectedInquiryId);
    row.setAttribute("aria-label", `Открыть обращение ${inquiry.id}`);
    row.addEventListener("click", () => openInquiry(inquiry.id));

    const main = node("span", "row-main");
    const title = node("span", "row-title-line");
    title.append(node("span", "row-customer", inquiry.customer_name || "Клиент"));
    title.append(node("span", "row-id", `#${inquiry.id}`));
    main.append(title);
    main.append(node("span", "row-snippet", inquiry.message || "Без текста обращения"));
    const meta = node("span", "row-meta");
    if (inquiry.category) {
      meta.append(node("span", "category-chip", formatCategory(inquiry.category)));
    }
    const statusClass = `status-${inquiry.status in statusLabels ? inquiry.status : "new"}`;
    meta.append(badge(statusLabels[inquiry.status] || inquiry.status || "Статус не указан", statusClass));
    main.append(meta);

    const side = node("span", "row-side");
    const priority = inquiry.priority;
    const priorityClass = priorityLabels[priority] ? `priority-${priority}` : "priority-unknown";
    side.append(node("span", `priority-badge ${priorityClass}`, priorityLabels[priority] || "Без приоритета"));
    side.append(node("span", "row-date", formatDate(inquiry.created_at)));
    row.append(main, side);
    elements.inquiryList.append(row);
  }
}

function renderDetailEmpty() {
  const empty = node("div", "detail-empty");
  const illustration = node("div", "empty-illustration");
  illustration.setAttribute("aria-hidden", "true");
  illustration.textContent = "✦";
  empty.append(illustration, node("h3", "", "Выберите обращение"));
  empty.append(node("p", "", "Откройте запрос из списка, чтобы посмотреть детали и запустить AI-анализ."));
  elements.detailPanel.replaceChildren(empty);
}

function appendDetailField(grid, label, value, priority = false) {
  const cell = node("div", "analysis-cell");
  cell.append(node("span", "", label));
  if (priority && value) {
    const key = String(value).toLowerCase();
    const priorityValue = node("strong", `priority-badge ${priorityLabels[key] ? `priority-${key}` : "priority-unknown"}`, priorityLabels[key] || String(value));
    cell.append(priorityValue);
  } else {
    cell.append(node("strong", "", value || "Пока нет данных"));
  }
  grid.append(cell);
}

function renderInquiryDetail(inquiry) {
  elements.detailPanel.replaceChildren();
  const content = node("div", "detail-content");
  const top = node("div", "detail-topline");
  const heading = node("div");
  heading.append(node("div", "detail-kicker", `ОБРАЩЕНИЕ #${inquiry.id}`));
  heading.append(node("h2", "", inquiry.customer_name || "Обращение клиента"));
  heading.append(node("div", "detail-date", formatDate(inquiry.created_at, fullDateFormatter)));
  top.append(heading);

  const actions = node("div", "detail-actions");
  const analyzeButton = node("button", "button button-primary analyze-button");
  analyzeButton.type = "button";
  analyzeButton.append(node("span", "", inquiry.status === "analyzed" ? "Обновить анализ" : "Проанализировать"));
  analyzeButton.addEventListener("click", () => runAnalysis(inquiry.id, analyzeButton));
  actions.append(analyzeButton);
  top.append(actions);
  content.append(top);

  const originalSection = node("section", "detail-section");
  originalSection.append(node("div", "detail-section-title", "Оригинальное сообщение"));
  originalSection.append(node("div", "original-message", inquiry.message));
  content.append(originalSection);

  const analysisSection = node("section", "detail-section");
  analysisSection.append(node("div", "detail-section-title", "Результат анализа"));
  const grid = node("div", "analysis-grid");
  appendDetailField(grid, "Категория", formatCategory(inquiry.category));
  appendDetailField(grid, "Приоритет", inquiry.priority, true);
  appendDetailField(grid, "Статус", statusLabels[inquiry.status] || inquiry.status || "Не указан");
  appendDetailField(grid, "Краткое содержание", inquiry.summary);
  analysisSection.append(grid);
  content.append(analysisSection);

  const draftSection = node("section", "detail-section");
  const draft = node("div", "draft-card");
  draft.append(node("div", "draft-label", "Черновик ответа"));
  draft.append(node("p", "draft-text", inquiry.draft_response || "Черновик появится после AI-анализа обращения."));
  if (inquiry.draft_response) {
    const copyButton = node("button", "copy-button", "Копировать текст");
    copyButton.type = "button";
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(inquiry.draft_response);
        showToast("Черновик скопирован в буфер обмена.");
      } catch {
        showToast("Не удалось скопировать текст. Выделите и скопируйте его вручную.", true);
      }
    });
    draft.append(copyButton);
  }
  draftSection.append(draft);
  const note = node("div", "human-note");
  note.append(node("span", "", "ⓘ"), node("span", "", "Черновик — рекомендация AI. Проверьте и отредактируйте его перед использованием."));
  draftSection.append(note);
  content.append(draftSection);
  elements.detailPanel.append(content);
}

async function loadInquiries({ keepSelection = true } = {}) {
  setLoading(elements.inquiryList, "Загружаем обращения");
  document.querySelector("#refresh-button").disabled = true;
  try {
    const items = await getInquiries();
    state.inquiries = Array.isArray(items) ? items : [];
    updateStats();
    renderInquiryList();
    const selectedExists = state.inquiries.some((item) => item.id === state.selectedInquiryId);
    if (keepSelection && selectedExists) await openInquiry(state.selectedInquiryId, { refresh: false });
    else {
      state.selectedInquiryId = null;
      renderDetailEmpty();
    }
  } catch (error) {
    elements.inquiryList.replaceChildren();
    const errorState = node("div", "error-state", error.message || "Не удалось загрузить обращения.");
    const retry = node("button", "button button-secondary", "Повторить");
    retry.type = "button";
    retry.addEventListener("click", () => loadInquiries());
    errorState.append(retry);
    elements.inquiryList.append(errorState);
    elements.listCaption.textContent = "Не удалось получить данные";
    showToast(error.message || "Не удалось загрузить обращения.", true);
  } finally {
    document.querySelector("#refresh-button").disabled = false;
  }
}

function renderCsvImportReport(result) {
  const report = elements.csvImportReport;
  report.replaceChildren();
  report.classList.remove("is-hidden", "is-error");
  report.append(
    node(
      "div",
      "",
      `Импортировано: ${result.imported_count}. Пропущено: ${result.skipped_count}.`,
    ),
  );
  if (result.errors.length) {
    const list = node("ul");
    for (const error of result.errors) {
      list.append(node("li", "", `Строка ${error.row_number}: ${error.reason}`));
    }
    report.append(list);
  }
}

async function handleCsvImport() {
  const file = elements.csvFileInput.files?.[0];
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".csv")) {
    elements.csvImportReport.replaceChildren(node("span", "", "Выберите файл с расширением .csv."));
    elements.csvImportReport.classList.remove("is-hidden");
    elements.csvImportReport.classList.add("is-error");
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    elements.csvImportReport.replaceChildren(node("span", "", "Размер файла не должен превышать 5 МБ."));
    elements.csvImportReport.classList.remove("is-hidden");
    elements.csvImportReport.classList.add("is-error");
    return;
  }

  elements.csvImportButton.disabled = true;
  elements.csvImportButton.textContent = "Импортируем…";
  elements.csvImportReport.classList.add("is-hidden");
  try {
    const result = await importInquiriesCsv(file);
    renderCsvImportReport(result);
    await loadInquiries();
  } catch (error) {
    elements.csvImportReport.replaceChildren(
      node("span", "", error.message || "Не удалось импортировать CSV-файл."),
    );
    elements.csvImportReport.classList.remove("is-hidden");
    elements.csvImportReport.classList.add("is-error");
  } finally {
    elements.csvImportButton.disabled = false;
    elements.csvImportButton.textContent = "Импорт CSV";
    elements.csvFileInput.value = "";
  }
}

async function openInquiry(inquiryId, { refresh = true } = {}) {
  state.selectedInquiryId = inquiryId;
  renderInquiryList();
  if (!refresh) {
    const selected = state.inquiries.find((item) => item.id === inquiryId);
    if (selected) renderInquiryDetail(selected);
    return;
  }
  setLoading(elements.detailPanel, "Загружаем обращение");
  try {
    const inquiry = await getInquiry(inquiryId);
    state.inquiries = state.inquiries.map((item) => item.id === inquiry.id ? inquiry : item);
    updateStats();
    renderInquiryList();
    renderInquiryDetail(inquiry);
  } catch (error) {
    const errorState = node("div", "error-state", error.message || "Не удалось открыть обращение.");
    elements.detailPanel.replaceChildren(errorState);
    showToast(error.message || "Не удалось открыть обращение.", true);
  }
}

async function runAnalysis(inquiryId, button) {
  const originalLabel = button.textContent;
  button.disabled = true;
  button.replaceChildren(node("span", "spinner"), node("span", "", "Анализируем…"));
  try {
    const updatedInquiry = await analyzeInquiry(inquiryId);
    state.inquiries = state.inquiries.map((item) => item.id === updatedInquiry.id ? updatedInquiry : item);
    updateStats();
    renderInquiryList();
    renderInquiryDetail(updatedInquiry);
    showToast("Анализ готов. Проверьте результат перед использованием.");
  } catch (error) {
    showToast(error.message || "Не удалось выполнить анализ.", true);
    button.disabled = false;
    button.textContent = originalLabel;
  }
}

function setFormValue(form, name, value) {
  const field = form.elements.namedItem(name);
  if (field) field.value = value || "";
}

async function loadBusinessProfile() {
  elements.profileMessage.textContent = "Загружаем профиль…";
  elements.profileMessage.classList.remove("is-error");
  try {
    const profile = await getBusinessProfile();
    for (const [key, value] of Object.entries(profile)) setFormValue(elements.profileForm, key, value);
    elements.profileMessage.textContent = "";
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      elements.profileForm.reset();
      elements.profileMessage.textContent = "Заполните данные компании, чтобы создать профиль.";
      return;
    }
    elements.profileMessage.textContent = error.message || "Не удалось загрузить профиль.";
    elements.profileMessage.classList.add("is-error");
  }
}

async function saveBusinessProfile(event) {
  event.preventDefault();
  const formData = new FormData(elements.profileForm);
  const payload = Object.fromEntries(formData.entries());
  for (const key of Object.keys(payload)) {
    if (key !== "company_name" && payload[key] === "") payload[key] = null;
  }
  elements.saveProfileButton.disabled = true;
  elements.profileMessage.textContent = "Сохраняем изменения…";
  elements.profileMessage.classList.remove("is-error");
  try {
    const savedProfile = await updateBusinessProfile(payload);
    for (const [key, value] of Object.entries(savedProfile)) setFormValue(elements.profileForm, key, value);
    elements.profileMessage.textContent = "Профиль компании сохранён.";
    showToast("Профиль компании сохранён.");
  } catch (error) {
    elements.profileMessage.textContent = error.message || "Не удалось сохранить профиль.";
    elements.profileMessage.classList.add("is-error");
  } finally {
    elements.saveProfileButton.disabled = false;
  }
}

function switchPage(page) {
  state.activePage = page;
  const isInquiries = page === "inquiries";
  document.querySelector("#inquiries-page").classList.toggle("is-hidden", !isInquiries);
  document.querySelector("#profile-page").classList.toggle("is-hidden", isInquiries);
  document.querySelector("#breadcrumb-current").textContent = isInquiries ? "Обращения" : "Профиль компании";
  document.title = `AI Business Desk — ${isInquiries ? "Обращения" : "Профиль компании"}`;
  for (const link of document.querySelectorAll(".nav-link")) {
    link.classList.toggle("is-active", link.dataset.page === page);
  }
  document.querySelector("#sidebar").classList.remove("is-open");
  if (!isInquiries) loadBusinessProfile();
}

function initialize() {
  const today = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" });
  document.querySelector("#today-label").textContent = today.format(new Date());
  document.querySelector("#refresh-button").addEventListener("click", () => loadInquiries());
  elements.csvImportButton.addEventListener("click", () => elements.csvFileInput.click());
  elements.csvFileInput.addEventListener("change", handleCsvImport);
  document.querySelectorAll(".nav-link").forEach((link) => {
    link.addEventListener("click", () => switchPage(link.dataset.page));
  });
  elements.profileForm.addEventListener("submit", saveBusinessProfile);
  document.querySelector("#mobile-menu").addEventListener("click", () => {
    document.querySelector("#sidebar").classList.toggle("is-open");
  });
  document.addEventListener("click", (event) => {
    const sidebar = document.querySelector("#sidebar");
    if (window.innerWidth <= 680 && sidebar.classList.contains("is-open") && !sidebar.contains(event.target) && !event.target.closest("#mobile-menu")) {
      sidebar.classList.remove("is-open");
    }
  });
  loadInquiries({ keepSelection: false });
}

initialize();
