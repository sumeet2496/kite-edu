// Runs in the form page, only when the student clicks "Fill this page" in the Kite popup.
// It fills EMPTY fields it recognises, attaches the student's own uploaded documents to matching
// file inputs, highlights everything it touched for checking, and stops there. It never touches
// password, OTP, captcha, payment or Aadhaar-number fields, never clicks buttons and never submits.
(() => {
  const NEVER = /pass(word)?|otp|captcha|cvv|card ?n|upi|security.?(answer|question)|aadha+r ?(no|num)|\bpin\b(?!\s*code)|mpin|transaction/i;
  const norm = (s) => (s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

  function describe(el) {
    // everything a person would read to know what the field is for
    const bits = [el.getAttribute("aria-label"), el.placeholder, el.name, el.id, el.title];
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) bits.push(l.textContent); }
    const wrap = el.closest("label"); if (wrap) bits.push(wrap.textContent);
    const cell = el.closest("td, .form-group, .col, div"); // government portals often put the label in the previous table cell
    const prev = el.closest("td")?.previousElementSibling; if (prev) bits.push(prev.textContent);
    if (cell && cell.previousElementSibling && !prev) bits.push(cell.previousElementSibling.textContent?.slice(0, 80));
    const lb = el.getAttribute("aria-labelledby"); if (lb) lb.split(/\s+/).forEach((id) => bits.push(document.getElementById(id)?.textContent));
    return norm(bits.filter(Boolean).join(" "));
  }
  const blocked = (el, text) => el.type === "password" || el.type === "submit" || el.type === "button" || el.disabled || el.readOnly || NEVER.test(text);

  function setValue(el, value) {
    if (el.type === "date") { const m = String(value).match(/^(\d{2})\/(\d{2})\/(\d{4})$/); if (m) value = `${m[3]}-${m[2]}-${m[1]}`; }
    const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value")?.set;
    setter ? setter.call(el, value) : (el.value = value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new Event("blur", { bubbles: true }));
  }
  function pickOption(el, value) {
    const want = norm(value);
    const opts = [...el.options];
    const o = opts.find((x) => norm(x.value) === want || norm(x.text) === want) || opts.find((x) => want && norm(x.text).startsWith(want))
      || opts.find((x) => want.length > 2 && norm(x.text).includes(want));
    if (!o) return false;
    el.value = o.value; el.dispatchEvent(new Event("change", { bubbles: true })); return true;
  }
  function mark(el, label) { el.style.outline = "3px solid #ef6f53"; el.style.outlineOffset = "1px"; el.title = `Filled by Kite (${label}): please check`; }

  window.__kiteScan = function (fileSpecs) {
    const want = new Set();
    for (const el of document.querySelectorAll("input[type=file]")) {
      const t = describe(el);
      const hit = fileSpecs.find((f) => f.keywords.some((k) => t.includes(norm(k))));
      if (hit && !el.files.length) want.add(hit.doc_type);
    }
    return [...want];
  };

  window.__kiteFill = function (mapFields, fields, fileSpecs, files) {
    const filled = [], skipped = [], used = new Set();
    // 1. portal field maps (exact selectors) first
    for (const f of mapFields || []) {
      const el = document.querySelector(f.selector);
      if (!el || f.value == null || f.value === "") continue;
      if (blocked(el, describe(el))) { skipped.push(f.label + " (blocked)"); continue; }
      if (el.tagName === "SELECT" ? pickOption(el, f.value) : (setValue(el, f.value), true)) { mark(el, f.label); filled.push(f.label); used.add(el); }
    }
    // 2. smart fill: match every empty, visible field by what its label says
    const radiosDone = new Set();
    for (const el of document.querySelectorAll("input, select, textarea")) {
      if (used.has(el) || el.type === "hidden" || el.type === "file" || el.type === "checkbox" || el.offsetParent === null) continue;
      const text = describe(el);
      if (!text || blocked(el, text)) continue;
      if (el.type === "radio") {
        if (radiosDone.has(el.name)) continue;
        const group = [...document.querySelectorAll(`input[type=radio][name="${CSS.escape(el.name)}"]`)];
        if (group.some((r) => r.checked)) { radiosDone.add(el.name); continue; }
        const groupText = norm(el.name + " " + (el.closest("tr, fieldset, .form-group, div")?.textContent || "").slice(0, 120));
        const f = fields.find((x) => x.value && x.keywords.some((k) => groupText.includes(norm(k))));
        if (!f) continue;
        const r = group.find((x) => norm(x.value) === norm(f.value) || describe(x).split(" ").includes(norm(f.value)) || norm(x.closest("label")?.textContent || x.nextSibling?.textContent || "") === norm(f.value));
        radiosDone.add(el.name);
        if (r) { r.click(); mark(r, f.label); filled.push(f.label); }
        continue;
      }
      if (el.tagName !== "SELECT" && el.value) continue;            // never overwrite what's already typed
      const f = fields.find((x) => x.keywords.some((k) => text.includes(norm(k))));
      if (!f) continue;
      if (f.value == null || f.value === "") { if (!skipped.includes(f.label + " (add it in Kite)")) skipped.push(f.label + " (add it in Kite)"); continue; }
      if (el.tagName === "SELECT") { if (el.selectedIndex > 0) continue; if (!pickOption(el, f.value)) { skipped.push(f.label + " (no matching option)"); continue; } }
      else setValue(el, f.value);
      mark(el, f.label); filled.push(f.label);
    }
    // 3. attach the student's own documents to matching file inputs
    for (const el of document.querySelectorAll("input[type=file]")) {
      if (el.files.length) continue;
      const t = describe(el);
      const spec = (fileSpecs || []).find((f) => f.keywords.some((k) => t.includes(norm(k))));
      const file = spec && (files || {})[spec.doc_type];
      if (!file) continue;
      try {
        const bytes = Uint8Array.from(atob(file.b64), (c) => c.charCodeAt(0));
        const dt = new DataTransfer();
        dt.items.add(new File([bytes], file.name, { type: file.type }));
        el.files = dt.files;
        el.dispatchEvent(new Event("change", { bubbles: true }));
        mark(el, spec.doc_type); filled.push(`${spec.doc_type.replace(/_/g, " ")} (file)`);
      } catch (e) { skipped.push(spec.doc_type + " (attach it yourself)"); }
    }
    return { filled, skipped };
  };
})();
