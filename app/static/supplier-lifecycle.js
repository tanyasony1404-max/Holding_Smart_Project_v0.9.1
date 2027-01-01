/* Supplier lifecycle UI. Loaded after app.js and reuses its authenticated API helpers. */
(() => {
  const $ = (selector) => document.querySelector(selector);
  const supplierForm = $("#supplier-form");
  const supplierList = $("#suppliers-list");
  if (!supplierForm || !supplierList) return;


  // Candidate176: guided CSV/XLSX preview and controlled supplier import.
  const importPanel=document.createElement("section");
  importPanel.id="supplier-import-panel";
  importPanel.className="panel supplier-import-panel";
  importPanel.innerHTML=
    '<div class="panel-heading"><div><h2>واردسازی کنترل‌شده فهرست تأمین‌کنندگان</h2>' +
    '<p class="muted">ابتدا پیش‌نمایش بدون ثبت را بررسی کنید؛ ثبت نهایی پس از تصمیم‌گیری درباره موارد مشابه انجام می‌شود.</p></div></div>' +
    '<form id="supplier-csv-import-form" class="form-grid">' +
    '<label class="wide">فایل CSV (UTF-8) یا Excel (.xlsx)<input name="file" type="file" accept=".csv,text/csv,.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" required></label>' +
    '<p class="muted wide">حداکثر ۲ مگابایت و ۵۰۰ ردیف؛ فایل Excel باید یک کاربرگ قابل‌مشاهده و بدون فرمول داشته باشد. ستون‌های الزامی: کد تأمین‌کننده و نام. برای شناسه‌های دارای صفر ابتدایی، سلول Excel را از قبل Text کنید. فایل اصلی رمزگذاری‌شده نگهداری می‌شود.</p>' +
    '<button class="primary wide" type="submit">بارگذاری و پیش‌نمایش</button></form>' +
    '<p id="supplier-import-status" class="muted" role="status" aria-live="polite">فایلی انتخاب نشده است.</p>' +
    '<div id="supplier-import-preview" class="supplier-import-preview" aria-live="polite"></div>';
  supplierForm.after(importPanel);
  const importForm=document.querySelector("#supplier-csv-import-form");
  const importStatus=document.querySelector("#supplier-import-status");
  const importPreview=document.querySelector("#supplier-import-preview");
  let currentImportBatch=null;
  let importBusy=false;

  function importCompanyId(){return (supplierForm.elements.company_id.value||"").trim();}
  function unresolvedImportDuplicates(batch){
    return (batch.rows||[]).filter(row=>row.duplicate_kind&&!row.latest_decision).length;
  }
  function renderSupplierImportBatch(batch){
    currentImportBatch=batch;
    const summary=batch.summary||{};
    const terminal=batch.status!=="previewed";
    const rows=(batch.rows||[]).map(row=>{
      const number=Number(row.row_number);
      const values=row.values||{};
      const errors=Array.isArray(row.validation_errors)?row.validation_errors:[];
      const duplicate=row.duplicate_kind;
      const matches=Array.isArray(row.duplicate_matches)?row.duplicate_matches:[];
      const matchText=matches.map(match=>match.source==="existing"
        ? "رکورد موجود #"+Number(match.entity_id)
        : "ردیف فایل #"+Number(match.row_number)).join("، ");
      const latest=row.latest_decision&&row.latest_decision.decision||"";
      let decision="<span class='muted'>آماده پس از کنترل نهایی</span>";
      if(errors.length){decision="<span class='supplier-import-invalid'>نیازمند اصلاح فایل</span>";}
      else if(duplicate&&terminal){decision=latest==="skip"?"رد شد":latest==="create"?"ثبت مجاز شد":"بدون تصمیم";}
      else if(duplicate==="supplier_code"){
        decision='<label class="supplier-import-decision"><span>تصمیم</span><select data-import-decision data-row-number="'+number+'"><option value="" disabled '+(latest?"":"selected")+'>انتخاب کنید</option><option value="skip" '+(latest==="skip"?"selected":"")+'>رد این ردیف</option></select></label>';
      }else if(duplicate==="national_id"){
        decision='<label class="supplier-import-decision"><span>تصمیم انسانی</span><select data-import-decision data-row-number="'+number+'"><option value="" disabled '+(latest?"":"selected")+'>انتخاب کنید</option><option value="create" '+(latest==="create"?"selected":"")+'>ثبت به‌عنوان رکورد مستقل</option><option value="skip" '+(latest==="skip"?"selected":"")+'>رد این ردیف</option></select></label>';
      }
      let state;
      if(errors.length){
        state='<span class="supplier-import-invalid">'+errors.map(escapeHtml).join("، ")+'</span>';
      }else if(duplicate){
        state='<span class="supplier-import-duplicate">'+(duplicate==="supplier_code"?"کد تأمین‌کننده تکراری":"شناسه ملی مشابه")+(matchText?" · "+escapeHtml(matchText):"")+'</span>';
      }else{
        state="<span class='supplier-import-valid'>بدون تعارض شناخته‌شده</span>";
      }
      return "<tr><td>"+number+"</td><td>"+escapeHtml(values.supplier_code||"")+"</td><td>"+
        escapeHtml(values.name||"")+"</td><td>"+state+"</td><td>"+decision+"</td></tr>";
    }).join("");
    const unresolved=unresolvedImportDuplicates(batch);
    const results=Array.isArray(batch.results)?batch.results:[];
    const resultHtml=results.length
      ? '<div class="table-wrap supplier-import-results"><h3>نتیجهٔ ثبت ردیف‌ها</h3><table><thead><tr><th>ردیف</th><th>نتیجه</th><th>شناسه رکورد</th><th>کد خطا</th></tr></thead><tbody>'+
        results.map(result=>"<tr><td>"+Number(result.row_number)+"</td><td>"+escapeHtml(result.outcome)+"</td><td>"+escapeHtml(result.entity_id||"—")+"</td><td>"+escapeHtml(result.error_code||"—")+"</td></tr>").join("")+
        "</tbody></table></div>"
      : "";
    importPreview.innerHTML=
      '<div class="supplier-import-summary"><span>کل ردیف‌ها: <strong>'+Number(summary.total_rows||0)+'</strong></span>'+
      '<span>معتبر: <strong>'+Number(summary.valid_rows||0)+'</strong></span>'+
      '<span>دارای خطا: <strong>'+Number(summary.invalid_rows||0)+'</strong></span>'+
      '<span>تکراری/مشابه: <strong>'+Number(summary.duplicate_rows||0)+'</strong></span></div>'+
      '<p class="muted supplier-import-provenance">فایل: '+escapeHtml(batch.source_filename||"")+' · SHA-256: <code>'+escapeHtml(batch.source_sha256||"")+'</code></p>'+
      '<div class="table-wrap"><table><thead><tr><th>ردیف</th><th>کد</th><th>نام</th><th>کنترل تکرار/خطا</th><th>تصمیم</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
      '<div class="supplier-import-actions"><button type="button" id="supplier-import-download-source">دریافت فایل اصلی</button>'+
      (terminal?"":'<button type="button" id="supplier-import-save-decisions">ثبت تصمیم‌های انتخاب‌شده</button>'+
      '<button type="button" class="primary" id="supplier-import-commit" '+(unresolved?"disabled":"")+'>ثبت نهایی ردیف‌های مجاز</button>'+
      '<button type="button" id="supplier-import-cancel">لغو بسته</button>')+'</div>'+
      (unresolved&&!terminal?'<p class="supplier-import-warning">برای '+unresolved+' ردیف مشابه هنوز تصمیم لازم ثبت نشده است.</p>':"")+
      (terminal?'<p class="supplier-import-terminal">وضعیت بسته: '+(batch.status==="committed"?"ثبت نهایی‌شده":"لغوشده")+'؛ این بسته دیگر قابل تغییر نیست.</p>':"")+
      resultHtml;
    document.querySelector("#supplier-import-download-source")?.addEventListener("click",downloadImportSource);
    document.querySelector("#supplier-import-save-decisions")?.addEventListener("click",saveImportDecisions);
    document.querySelector("#supplier-import-commit")?.addEventListener("click",commitImportBatch);
    document.querySelector("#supplier-import-cancel")?.addEventListener("click",cancelImportBatch);
  }

  async function refreshImportBatch(){
    if(!currentImportBatch)return;
    const batch=await request("/api/imports/batches/"+encodeURIComponent(currentImportBatch.batch_id)+
      "?company_id="+encodeURIComponent(importCompanyId()));
    renderSupplierImportBatch(batch);
  }

  async function downloadImportSource(){
    if(!currentImportBatch||importBusy)return;
    try{
      const headers={};
      if(typeof sessionToken!=="undefined"&&sessionToken)headers.Authorization="Bearer "+sessionToken;
      const response=await fetch("/api/imports/batches/"+encodeURIComponent(currentImportBatch.batch_id)+
        "/source?company_id="+encodeURIComponent(importCompanyId()),{headers});
      if(!response.ok){
        const body=await response.json().catch(()=>({}));
        throw new Error(body.detail||"دریافت فایل اصلی ناموفق بود");
      }
      const blob=await response.blob();
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");
      link.href=url;link.download=(currentImportBatch.source_filename||"").toLowerCase().endsWith(".xlsx")?currentImportBatch.source_filename:"supplier-import-source.csv";link.rel="noopener";
      document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(error){toast(error.message);}
  }

  async function saveImportDecisions(){
    if(!currentImportBatch||importBusy||currentImportBatch.status!=="previewed")return;
    const decisions=[...importPreview.querySelectorAll("select[data-import-decision]")]
      .map(select=>({row_number:Number(select.dataset.rowNumber),decision:select.value}))
      .filter(item=>item.decision);
    if(!decisions.length){toast("ابتدا حداقل یک تصمیم درباره موارد مشابه انتخاب کنید.");return;}
    importBusy=true;
    const button=document.querySelector("#supplier-import-save-decisions");
    if(button)button.disabled=true;
    try{
      const result=await request("/api/imports/batches/"+encodeURIComponent(currentImportBatch.batch_id)+
        "/decisions?company_id="+encodeURIComponent(importCompanyId()),
        {method:"POST",body:JSON.stringify({decisions})});
      renderSupplierImportBatch(result);
      toast("تصمیم‌های انتخاب‌شده ثبت شد.");
    }catch(error){toast(error.message);}
    finally{importBusy=false;if(button&&button.isConnected)button.disabled=false;}
  }

  async function commitImportBatch(){
    if(!currentImportBatch||importBusy||currentImportBatch.status!=="previewed")return;
    if(unresolvedImportDuplicates(currentImportBatch)){
      toast("پیش از ثبت نهایی، درباره همه موارد مشابه تصمیم بگیرید.");return;
    }
    importBusy=true;
    const button=document.querySelector("#supplier-import-commit");
    if(button)button.disabled=true;
    try{
      const result=await request("/api/imports/batches/"+encodeURIComponent(currentImportBatch.batch_id)+
        "/commit?company_id="+encodeURIComponent(importCompanyId()),{
          method:"POST",
          body:JSON.stringify({expected_source_sha256:currentImportBatch.source_sha256,
            expected_row_count:currentImportBatch.row_count})
        });
      renderSupplierImportBatch(result);
      await loadSuppliers();
      toast("نتیجه واردسازی ثبت شد؛ ردیف‌های موفق و ناموفق را بررسی کنید.");
    }catch(error){
      toast(error.message);
      await refreshImportBatch().catch(()=>{});
    }finally{importBusy=false;if(button&&button.isConnected)button.disabled=false;}
  }

  async function cancelImportBatch(){
    if(!currentImportBatch||importBusy||currentImportBatch.status!=="previewed")return;
    if(!window.confirm("این بسته واردسازی لغو شود؟ تاریخچه و فایل رمزگذاری‌شده حفظ می‌شود."))return;
    importBusy=true;
    const button=document.querySelector("#supplier-import-cancel");
    if(button)button.disabled=true;
    try{
      const result=await request("/api/imports/batches/"+encodeURIComponent(currentImportBatch.batch_id)+
        "/cancel?company_id="+encodeURIComponent(importCompanyId()),{method:"POST",body:JSON.stringify({})});
      renderSupplierImportBatch(result);
      toast("بسته لغو شد؛ منبع و تاریخچه حذف نشده‌اند.");
    }catch(error){toast(error.message);}
    finally{importBusy=false;if(button&&button.isConnected)button.disabled=false;}
  }

  importForm.addEventListener("submit",async event=>{
    event.preventDefault();
    if(importBusy)return;
    const company=importCompanyId();
    const file=importForm.elements.file.files?.[0];
    if(!company||!file){toast("شرکت و فایل CSV یا XLSX را انتخاب کنید.");return;}
    if(file.size===0||file.size>2*1024*1024){toast("حجم فایل باید بیشتر از صفر و حداکثر ۲ مگابایت باشد.");return;}
    const extension=file.name.toLowerCase().split(".").pop();
    if(!["csv","xlsx"].includes(extension)){toast("فقط فایل CSV یا Excel با پسوند XLSX پذیرفته می‌شود؛ XLS قدیمی پشتیبانی نمی‌شود.");return;}
    importBusy=true;
    const button=importForm.querySelector("button[type=submit]");
    if(button)button.disabled=true;
    importStatus.textContent="فایل در حال پیش‌بررسی است؛ هنوز هیچ تأمین‌کننده‌ای ثبت نمی‌شود.";
    importPreview.replaceChildren();
    try{
      const payload=new FormData();payload.append("file",file,file.name);
      const endpoint=extension==="xlsx"?"supplier-xlsx":"supplier-csv";
      const batch=await request("/api/imports/"+endpoint+"?company_id="+encodeURIComponent(company),
        {method:"POST",body:payload});
      importForm.reset();renderSupplierImportBatch(batch);
      importStatus.textContent="پیش‌نمایش آماده است. موارد مشابه و خطاها را بررسی کنید.";
    }catch(error){importStatus.textContent=error.message;toast(error.message);}
    finally{importBusy=false;if(button)button.disabled=false;}
  });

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
      const rows = await window.requestAllCommercial("/api/commercial/suppliers", company);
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
