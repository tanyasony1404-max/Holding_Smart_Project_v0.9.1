/* Supplier lifecycle UI. Loaded after app.js and reuses its authenticated API helpers. */
(() => {
  const $ = (selector) => document.querySelector(selector);
  const supplierForm = $("#supplier-form");
  const supplierList = $("#suppliers-list");
  if (!supplierForm || !supplierList) return;

  if (!supplierForm.elements.national_id) {
    const label = document.createElement("label");
    label.textContent = "شناسه ملی / ثبت";
    const input = document.createElement("input");
    input.name = "national_id";
    input.maxLength = 80;
    label.append(input);
    supplierForm.querySelector("button[type=submit],button.primary")?.before(label);
  }

  const editor = document.createElement("section");
  editor.id = "supplier-editor-panel";
  editor.className = "panel hidden";
  editor.innerHTML = `
    <div class="panel-heading"><h2>ویرایش تأمین‌کننده</h2><button id="supplier-edit-close" type="button">بستن</button></div>
    <form id="supplier-edit-form" class="form-grid">
      <input type="hidden" name="company_id"><input type="hidden" name="supplier_id">
      <label class="wide">نام تأمین‌کننده<input name="name" required maxlength="240"></label>
      <label>شناسه ملی / ثبت<input name="national_id" maxlength="80"></label>
      <label>نام رابط<input name="contact_name" maxlength="160"></label>
      <label>تلفن<input name="phone" maxlength="40"></label>
      <label>ایمیل<input name="email" type="email" maxlength="254"></label>
      <label>وضعیت<select name="status"><option value="active">فعال</option><option value="inactive">غیرفعال</option></select></label>
      <p class="muted wide">کد تأمین‌کننده و شناسه شرکت تغییرناپذیر هستند تا ارجاعات سفارش و استعلام حفظ شوند.</p>
      <div class="supplier-editor-actions wide"><button class="primary" type="submit">ذخیره تغییرات</button><button type="button" id="supplier-edit-cancel">انصراف</button></div>
    </form>`;
  $("#view-suppliers").append(editor);

  let supplierRows = [];
  let supplierLoadGeneration = 0;

  async function loadSuppliers() {
    const generation = ++supplierLoadGeneration;
    const company = (supplierForm.elements.company_id.value || "company-demo").trim();
    try {
      const rows = await request("/api/commercial/suppliers?company_id=" + encodeURIComponent(company));
      if (generation !== supplierLoadGeneration) return;
      supplierRows = rows;
      supplierList.innerHTML = rows.length ? rows.map((supplier) => `
        <article class="supplier-card">
          <div class="supplier-card-main">
            <strong>${escapeHtml(supplier.name)}</strong>
            <span>${escapeHtml(supplier.supplier_code)} · <span class="supplier-status ${supplier.status === "inactive" ? "inactive" : ""}">${supplier.status === "inactive" ? "غیرفعال" : "فعال"}</span></span>
            <small>${escapeHtml(supplier.national_id || "شناسه ثبت نشده")} · ${escapeHtml(supplier.contact_name || "بدون رابط")} · ${escapeHtml(supplier.phone || "بدون تلفن")} · ${escapeHtml(supplier.email || "بدون ایمیل")}</small>
          </div>
          <div class="supplier-card-actions">
            <button type="button" data-supplier-action="edit" data-supplier-id="${supplier.id}">ویرایش</button>
            <button type="button" data-supplier-action="status" data-next-status="${supplier.status === "active" ? "inactive" : "active"}" data-supplier-id="${supplier.id}">${supplier.status === "active" ? "غیرفعال‌سازی" : "فعال‌سازی"}</button>
          </div>
        </article>`).join("") : "<p class='muted'>تأمین‌کننده‌ای ثبت نشده است.</p>";
    } catch (error) {
      toast(error.message);
    }
  }

  function closeEditor() {
    editor.classList.add("hidden");
    $("#supplier-edit-form").reset();
  }

  function openEditor(id) {
    const supplier = supplierRows.find((row) => Number(row.id) === Number(id));
    if (!supplier) { toast("تأمین‌کننده در فهرست جاری یافت نشد"); return; }
    const form = $("#supplier-edit-form");
    for (const key of ["company_id", "name", "national_id", "contact_name", "phone", "email", "status"]) {
      form.elements[key].value = supplier[key] ?? "";
    }
    form.elements.supplier_id.value = String(supplier.id);
    editor.classList.remove("hidden");
    editor.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // Existing dashboard listeners call this global function to refresh the register.
  window.loadSuppliers = loadSuppliers;
  loadSuppliers();
  // Replace the legacy button node (and its listener) before registering the lifecycle renderer.
  const refreshButton = $("#refresh-suppliers");
  if (refreshButton) {
    const lifecycleRefreshButton = refreshButton.cloneNode(true);
    refreshButton.replaceWith(lifecycleRefreshButton);
    lifecycleRefreshButton.addEventListener("click", loadSuppliers);
  }
  supplierList.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-supplier-action]");
    if (!button) return;
    const id = Number(button.dataset.supplierId);
    if (button.dataset.supplierAction === "edit") { openEditor(id); return; }
    const nextStatus = button.dataset.nextStatus;
    if (nextStatus === "inactive" && !window.confirm("تأمین‌کننده غیرفعال شود؟ سوابق قبلی حفظ می‌شوند و سفارش یا پیشنهاد جدید نمی‌پذیرد.")) return;
    try {
      await request(`/api/commercial/suppliers/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ company_id: supplierForm.elements.company_id.value, status: nextStatus }),
      });
      toast(nextStatus === "inactive" ? "تأمین‌کننده غیرفعال شد" : "تأمین‌کننده فعال شد");
      await loadSuppliers();
    } catch (error) { toast(error.message); }
  });

  $("#supplier-edit-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = formData(form);
    const id = Number(data.supplier_id);
    delete data.supplier_id;
    try {
      await request(`/api/commercial/suppliers/${id}`, { method: "PATCH", body: JSON.stringify(data) });
      toast("اطلاعات تأمین‌کننده بروزرسانی شد");
      closeEditor();
      await loadSuppliers();
    } catch (error) { toast(error.message); }
  });
  $("#supplier-edit-close").addEventListener("click", closeEditor);
  $("#supplier-edit-cancel").addEventListener("click", closeEditor);
})();
