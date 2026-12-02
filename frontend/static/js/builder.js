"use strict";

const builder = document.querySelector("[data-builder]");
const form = builder.querySelector("[data-builder-form]");
const resetButton = builder.querySelector("[data-reset]");
const saveButton = builder.querySelector("[data-save-quote]");
const canSaveQuote = builder.dataset.quotePermitted === "true";
const openQuote = builder.querySelector("[data-open-quote]");
const quoteFeedback = builder.querySelector("[data-quote-feedback]");
const catalogNotice = builder.querySelector("[data-catalog-notice]");
const catalogMessage = builder.querySelector("[data-catalog-message]");
const retryButton = builder.querySelector("[data-catalog-retry]");
const buildStatus = builder.querySelector("[data-build-status]");
const summaryIssues = builder.querySelector("[data-summary-issues]");
const selectionCount = builder.querySelector("[data-selection-count]");
const power = builder.querySelector("[data-power]");
const subtotal = builder.querySelector("[data-subtotal]");
const assembly = builder.querySelector("[data-assembly]");
const total = builder.querySelector("[data-total]");
const signInLink = builder.querySelector("[data-builder-sign-in]");
const pendingBuildKey = "nexatech-pending-build";

signInLink?.addEventListener("click", () => {
    try {
        sessionStorage.setItem(pendingBuildKey, JSON.stringify(selectionsFromForm()));
    } catch {
        // Storage can be disabled by browser settings.
    }
});

const cards = Array.from(form.querySelectorAll("[data-part]"), (element) => ({
    element,
    category: element.dataset.part,
    label: element.dataset.label,
    select: element.querySelector("select"),
    availability: element.querySelector("[data-availability]"),
    details: element.querySelector("[data-details]"),
    mode: element.querySelector("[data-detail-mode]"),
    name: element.querySelector("[data-part-name]"),
    specs: element.querySelector("[data-part-specs]"),
    stock: element.querySelector("[data-stock]"),
    price: element.querySelector("[data-part-price]"),
    issue: element.querySelector("[data-part-issue]"),
    summary: form.querySelector("[data-summary-part='" + element.dataset.part + "']"),
    options: [],
}));

const numberFormat = new Intl.NumberFormat("en-KE");
const interfaceLabels = { m2_nvme: "M.2 NVMe", m2_sata: "M.2 SATA", sata: "SATA" };
let activeCheck = null;
let catalogBusy = false;
let reviewedPriceVersion = null;
let saving = false;
let quotationSaved = false;

class ApiError extends Error {
    constructor(status, data) {
        super("Request failed with HTTP " + status);
        this.status = status;
        this.data = data;
    }
}

async function requestJson(url, { selections, priceVersion, signal } = {}) {
    const options = { signal, headers: { Accept: "application/json" } };
    if (selections !== undefined) {
        options.method = "POST";
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify({ selections, price_version: priceVersion });
    }

    const response = await fetch(url, options);
    const data = await response.json().catch((error) => {
        if (error.name === "AbortError") throw error;
        return null;
    });
    if (!response.ok || data === null) throw new ApiError(response.status, data);
    return data;
}

function describeSpecifications(part) {
    const spec = part.specifications;
    const watts = spec.power_draw_w ? spec.power_draw_w + " W draw" : null;
    const specs = {
        cpu: [spec.socket, watts],
        motherboard: [spec.socket, spec.memory_type, spec.max_memory_capacity_gb && "Up to " + spec.max_memory_capacity_gb + " GB"],
        ram: [spec.memory_type, spec.memory_capacity_gb && spec.memory_capacity_gb + " GB"],
        storage: [interfaceLabels[spec.storage_interface], spec.storage_capacity_gb && numberFormat.format(spec.storage_capacity_gb) + " GB"],
        gpu: [watts],
        psu: [spec.power_capacity_w && spec.power_capacity_w + " W capacity"],
    };
    return specs[part.category].filter(Boolean).join(" · ");
}

function selectedPart(card) {
    return card.options.find((part) => String(part.id) === card.select.value);
}

function optionLabel(part) {
    return part.name + (part.in_stock ? "" : " · Out of stock");
}

function updateSelectedPart(card, part, changes) {
    Object.assign(part, changes);
    card.select.selectedOptions[0].textContent = optionLabel(part);
    updateCard(card);
}

function updateCard(card) {
    const selection = selectedPart(card);
    const display = selection || card.options.find((part) => part.in_stock) || card.options[0];
    card.element.dataset.selected = String(Boolean(selection));
    card.summary.textContent = selection ? selection.name : "Not selected";
    card.details.hidden = !display;
    if (!display) return;

    card.mode.textContent = selection ? "Selected" : "Catalog preview";
    card.name.textContent = display.name;
    card.specs.textContent = describeSpecifications(display);
    card.price.textContent = display.price_display;
    card.stock.textContent = display.in_stock ? display.quantity_on_hand + " in stock" : "Out of stock";
    card.stock.dataset.out = String(!display.in_stock);
}

function setCatalogNotice(message, tone, retry = false) {
    catalogMessage.textContent = message;
    catalogNotice.dataset.tone = tone;
    catalogNotice.hidden = !message;
    retryButton.hidden = !retry;
}

function updateAvailability(card) {
    const available = card.options.filter((part) => part.in_stock).length;
    card.availability.textContent = card.options.length ? available + " options in stock" : "No options available";
}

function populateCatalog(options) {
    for (const card of cards) {
        card.options = options.filter((part) => part.category === card.category);
        updateAvailability(card);
        const placeholder = new Option(card.options.length ? "Choose " + card.label.toLowerCase() : "No components listed", "");
        const entries = card.options.map((part) => new Option(optionLabel(part), String(part.id)));
        card.select.replaceChildren(placeholder, ...entries);
        card.select.disabled = card.options.length === 0;
        updateCard(card);
    }
}

async function loadCatalog() {
    if (catalogBusy) return;
    catalogBusy = true;
    setCatalogNotice("Loading hardware catalog…", "busy");
    try {
        const data = await requestJson(builder.dataset.catalogUrl);
        if (!Array.isArray(data.components)) throw new Error("Invalid catalog response");
        populateCatalog(data.components);
        try {
            const pending = JSON.parse(sessionStorage.getItem(pendingBuildKey) ?? "null");
            if (pending) {
                for (const card of cards) {
                    if (card.options.some((part) => part.id === pending[card.category])) {
                        card.select.value = String(pending[card.category]);
                    }
                }
                sessionStorage.removeItem(pendingBuildKey);
            }
        } catch {
            // Continue with the catalog when storage is unavailable.
        }
        if (data.components.length) {
            setCatalogNotice("", "neutral");
        } else {
            setCatalogNotice("The hardware catalog is empty.", "neutral", true);
            setBuildStatus("Build options will appear when the catalog has parts.", "neutral");
        }
    } catch {
        populateCatalog([]);
        setCatalogNotice("Could not load the hardware catalog. Try again.", "error", true);
        setBuildStatus("The catalog must load before you can build a PC.", "error");
    } finally {
        catalogBusy = false;
    }
    if (cards.some((card) => card.options.length)) await refreshBuild();
}

function selectionsFromForm() {
    return Object.fromEntries(
        cards.filter((card) => card.select.value).map((card) => [card.category, Number(card.select.value)])
    );
}

function setBuildStatus(message, tone) {
    buildStatus.dataset.tone = tone;
    buildStatus.textContent = message;
}

function showIssues(errors = []) {
    const issues = errors.filter((issue) => issue.code !== "missing_component");
    summaryIssues.replaceChildren(...issues.map(({ message }) => {
        const entry = document.createElement("li");
        entry.textContent = message;
        return entry;
    }));
    summaryIssues.hidden = issues.length === 0;
    for (const card of cards) {
        const messages = issues.filter((issue) => issue.category === card.category).map((issue) => issue.message);
        card.issue.textContent = messages.join(" ");
        card.issue.hidden = messages.length === 0;
        card.element.dataset.invalid = String(messages.length > 0);
        if (messages.length) card.select.setAttribute("aria-invalid", "true");
        else card.select.removeAttribute("aria-invalid");
    }
    return issues.length;
}

function showQuoteFeedback(message = "", tone = "success") {
    quoteFeedback.textContent = message;
    quoteFeedback.dataset.tone = tone;
    quoteFeedback.hidden = !message;
}

function renderPrice(price) {
    reviewedPriceVersion = price?.price_version ?? null;
    subtotal.textContent = price?.display.subtotal ?? "—";
    assembly.textContent = price?.display.assembly_charge ?? "—";
    total.textContent = price?.display.total ?? "—";

    if (!price) return;
    for (const card of cards) {
        const part = selectedPart(card);
        const line = price.items.find((item) => item.component_id === part?.id);
        if (part && line) updateSelectedPart(card, part, { name: line.name, price_display: line.price_display });
    }
}

function renderValidation(validation) {
    const errors = validation.errors ?? [];
    for (const card of cards) {
        const part = selectedPart(card);
        if (!part) continue;

        let quantity = validation.stock?.[card.category];
        if (quantity === undefined && errors.some((issue) => issue.category === card.category && issue.code === "out_of_stock")) {
            quantity = 0;
        }
        if (Number.isInteger(quantity) && part.quantity_on_hand !== quantity) {
            updateSelectedPart(card, part, { quantity_on_hand: quantity, in_stock: quantity > 0 });
            updateAvailability(card);
        }
    }
    const count = showIssues(errors);
    if (validation.power) power.textContent = numberFormat.format(validation.power.estimated_watts) + " W";
    if (count > 0) {
        setBuildStatus(count === 1 ? "Review 1 build issue." : "Review " + count + " build issues.", "error");
    } else if (!validation.complete) {
        setBuildStatus("Add the remaining components to see your total.", "neutral");
    }
}

async function refreshBuild() {
    activeCheck?.abort();
    const controller = new AbortController();
    activeCheck = controller;
    const { signal } = controller;
    quotationSaved = false;
    saveButton.disabled = true;
    openQuote.hidden = true;
    openQuote.removeAttribute("href");
    showQuoteFeedback();
    showIssues();
    renderPrice();
    power.textContent = "—";

    for (const card of cards) updateCard(card);
    const selections = selectionsFromForm();
    const count = Object.keys(selections).length;
    selectionCount.textContent = count + " of " + cards.length + " selected";
    resetButton.disabled = count === 0;

    if (count === 0) {
        setBuildStatus("Select six components to check your build.", "neutral");
        return;
    }

    setBuildStatus("Checking hardware compatibility…", "busy");
    try {
        const validation = await requestJson(builder.dataset.validationUrl, { selections, signal });
        if (signal.aborted) return;
        renderValidation(validation);
        if (!validation.valid) return;

        setBuildStatus("Build compatible. Calculating price…", "busy");
        const price = await requestJson(builder.dataset.priceUrl, { selections, signal });
        if (signal.aborted) return;
        renderPrice(price);
        saveButton.disabled = !canSaveQuote || !reviewedPriceVersion;
        setBuildStatus("Compatible build. Your price is ready.", "success");
    } catch (error) {
        if (signal.aborted) return;
        if (error.status === 422 && Array.isArray(error.data?.errors)) {
            renderValidation(error.data);
        } else {
            setBuildStatus("Could not check your build. Change a selection to try again.", "error");
        }
    }
}

form.addEventListener("change", (event) => {
    if (event.target.matches("select")) void refreshBuild();
});

resetButton.addEventListener("click", () => {
    for (const card of cards) card.select.value = "";
    void refreshBuild();
    cards.find((card) => !card.select.disabled)?.select.focus();
});

retryButton.addEventListener("click", () => void loadCatalog());

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!canSaveQuote || !reviewedPriceVersion || saving || quotationSaved) return;

    saving = true;
    saveButton.disabled = true;
    resetButton.disabled = true;
    for (const card of cards) card.select.disabled = true;
    showQuoteFeedback("Saving quotation…");

    try {
        const quote = await requestJson(builder.dataset.quotationUrl, {
            selections: selectionsFromForm(), priceVersion: reviewedPriceVersion,
        });
        const url = new URL(quote.quotation_url, window.location.href);
        if (url.origin !== window.location.origin || !quote.reference) throw new Error("Invalid quotation response");
        quotationSaved = true;
        renderPrice(quote.pricing);
        openQuote.href = url.href;
        openQuote.hidden = false;
        showQuoteFeedback("Quotation " + quote.reference + " saved.");
        openQuote.focus();
    } catch (error) {
        if ((error.status === 401 || error.status === 403) && error.data?.errors?.[0]) {
            showQuoteFeedback(error.data.errors[0].message, "error");
        } else if (error.status === 409 && error.data?.pricing) {
            renderPrice(error.data.pricing);
            showQuoteFeedback(error.data.errors[0].message, "error");
        } else if (error.status === 422 && Array.isArray(error.data?.errors)) {
            renderValidation(error.data);
            renderPrice();
            showQuoteFeedback("The build changed. Review the validation messages.", "error");
        } else {
            showQuoteFeedback("Could not save the quotation. Try again.", "error");
        }
    } finally {
        saving = false;
        saveButton.disabled = !canSaveQuote || !reviewedPriceVersion || quotationSaved;
        resetButton.disabled = false;
        for (const card of cards) card.select.disabled = card.options.length === 0;
    }
});

void loadCatalog();
