// Runs in the form page. Fills only the mapped fields, highlights them for checking,
// and never touches password/OTP/captcha/payment fields or any submit button.
window.__kiteFill = function (fields) {
  const NEVER = /pass|otp|captcha|cvv|card|upi|pin\b|security.?answer/i;
  const filled = [], skipped = [];
  for (const f of fields) {
    if (f.value == null || f.value === "") { skipped.push(f.label + " (not in profile)"); continue; }
    const el = document.querySelector(f.selector);
    if (!el) { skipped.push(f.label + " (field not found)"); continue; }
    if (NEVER.test((el.name || "") + (el.id || "") + (el.type || "")) || el.type === "password" || el.type === "submit") { skipped.push(f.label + " (blocked)"); continue; }
    if (el.tagName === "SELECT") {
      const want = String(f.value).toLowerCase();
      const opt = [...el.options].find((o) => o.value.toLowerCase() === want || o.text.trim().toLowerCase() === want)
        || [...el.options].find((o) => o.text.toLowerCase().includes(want));
      if (!opt) { skipped.push(f.label + " (no matching option)"); continue; }
      el.value = opt.value;
    } else {
      const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value")?.set;
      setter ? setter.call(el, f.value) : (el.value = f.value);
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.style.outline = "3px solid #ff6b35"; el.title = "Filled by Kite — please check";
    filled.push(f.label);
  }
  return { filled, skipped };
};
