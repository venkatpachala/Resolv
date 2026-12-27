(function () {
  "use strict";
  const form = document.querySelector("form[data-brand-form]");
  if (!form) return;

  const values = () => new URLSearchParams(new FormData(form)).toString();
  const initialValues = values();
  const dirtyNotice = form.querySelector("[data-brand-dirty]");
  let dirty = form.dataset.initialDirty === "true";
  let pending = false;
  let discarding = false;
  let busyButton;
  let originalLabel;

  function updateDirtyState() {
    dirty = form.dataset.initialDirty === "true" || values() !== initialValues;
    dirtyNotice.hidden = !dirty;
  }
  form.addEventListener("input", updateDirtyState);
  form.addEventListener("change", updateDirtyState);
  form.querySelector("[data-brand-discard]").addEventListener("click", (event) => {
    if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
      discarding = true;
    }
  });
  window.addEventListener("beforeunload", (event) => {
    if (dirty && !pending && !discarding) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  const submitButtons = Array.from(form.elements).filter((control) => control.type === "submit");
  form.addEventListener("submit", (event) => {
    if (pending) {
      event.preventDefault();
      return;
    }
    pending = true;
    form.setAttribute("aria-busy", "true");
    busyButton = event.submitter && !event.submitter.hidden
      ? event.submitter : form.querySelector("button[type=submit]");
    originalLabel = busyButton.textContent;
    busyButton.textContent = "Saving…";
    // Keep the clicked button enabled until the browser includes its intent in the POST.
    setTimeout(() => submitButtons.forEach((button) => { button.disabled = true; }), 0);
  });
  window.addEventListener("pageshow", () => {
    discarding = false;
    if (!pending) return;
    pending = false;
    busyButton.textContent = originalLabel;
    form.removeAttribute("aria-busy");
    submitButtons.forEach((button) => { button.disabled = false; });
    updateDirtyState();
  });

  const preview = form.querySelector("[data-brand-preview]");
  if (!preview) return;
  const { brand_name: brandName, widget_greeting: greeting, widget_accent_colour: colour } = form.elements;
  const previewName = preview.querySelector("[data-preview-name]");
  const previewText = preview.querySelector("[data-preview-text]");
  const swatches = form.querySelectorAll("[data-brand-swatch]");
  const positions = form.querySelectorAll("input[name=widget_position]");

  function normalizedColour(value) {
    const hex = value.trim().replace(/^#/, "");
    return /^[0-9a-f]{6}$/i.test(hex) ? `#${hex.toUpperCase()}` : "";
  }
  function previewForeground(colourValue) {
    const [red, green, blue] = colourValue.slice(1).match(/../g).map((hex) => {
      const component = parseInt(hex, 16) / 255;
      return component <= 0.04045 ? component / 12.92 : ((component + 0.055) / 1.055) ** 2.4;
    });
    const luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue;
    return luminance >= 0.18 ? "#0F0F0F" : "#FFFFFF";
  }
  function paintPreview() {
    const selected = normalizedColour(colour.value) || normalizedColour(preview.dataset.baseColour) || "#DCF58F";
    preview.style.setProperty("--brand-colour", selected);
    preview.style.setProperty("--brand-foreground", previewForeground(selected));
    previewName.textContent = brandName.value.trim() || previewName.dataset.fallback;
    previewText.textContent = greeting.value.trim() || previewText.dataset.fallback;
    preview.classList.toggle("left", form.elements.widget_position.value === "bottom_left");
    positions.forEach((radio) => radio.parentElement.classList.toggle("is-active", radio.checked));
    swatches.forEach((swatch) => {
      const active = swatch.dataset.brandSwatch === selected;
      swatch.classList.toggle("is-active", active);
      swatch.setAttribute("aria-pressed", String(active));
    });
  }
  swatches.forEach((swatch) => swatch.addEventListener("click", () => {
    colour.value = swatch.dataset.brandSwatch;
    colour.dispatchEvent(new Event("input", { bubbles: true }));
  }));
  form.addEventListener("input", paintPreview);
  form.addEventListener("change", paintPreview);
  paintPreview();
})();
