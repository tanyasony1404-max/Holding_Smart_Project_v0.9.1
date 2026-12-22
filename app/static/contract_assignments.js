(() => {
  const $ = (selector) => document.querySelector(selector);
  const register = $("#contract-obligation-register");
  if (!register || typeof request !== "function") return;
  if (!$("#contract-obligation-assignment-panel")) {
    register.insertAdjacentHTML("afterend", `
      <section id="contract-obligation-assignment-panel" class="panel" aria-labelledby="contract-obligation-assignment-title">
        <div class="panel-heading"><div><h2 id="contract-obligation-assignment-title">تخصیص مسئول و کارهای من</h2><p class="muted">تخصیص فقط به عضو فعال همین شرکت؛ صندوق شخصی نیازمند ورود کاربر است.</p></div><button type="button" id="refresh-obligation-assignment">بروزرسانی</button></div>
        <form id="obligation-assignment-form" class="form-grid">
          <label>تعهد باز / در حال انجام<select name="obligation_id" required><option value="">ابتدا بروزرسانی کنید</option></select></label>
          <label>عضو مسئول<select name="assigned_user_id"><option value="">بدون مسئول حسابی / رفع تخصیص</option></select></label>
          <button class="primary wide" type="submit">ذخیره تخصیص مسئول</button>
        </form>
        <div id="obligation-assignment-result" class="result" aria-live="polite"></div>
        <h3>صندوق کارهای تخصیص‌یافته به من</h3>
        <div class="table-wrap"><table><thead><tr><th>قرارداد</th><th>تعهد</th><th>سررسید</th><th>یادآوری</th><th>وضعیت</th></tr></thead><tbody id="my-contract-obligations-table"><tr><td colspan="5">برای مشاهده وارد سامانه شوید.</td></tr></tbody></table></div>
        <p class="muted">این صندوق داخلی است و به‌تنهایی پیامک، ایمیل یا اعلان خارج از سامانه ارسال نمی‌کند.</p>
      </section>`);
  }
  const form = $("#obligation-assignment-form");
  const result = $("#obligation-assignment-result");

  const statusLabels = {open:"باز", in_progress:"در حال انجام"};
  const dueLabels = {overdue:"معوق", due_today:"سررسید امروز", reminder_due:"موعد یادآوری", upcoming:"در آینده"};
  const state = {company:"", obligations:[], assignees:[]};

  function currentCompany() {
    return String($("#contract-form [name=company_id]")?.value || "company-demo").trim();
  }

  function setMessage(message, isError=false) {
    result.textContent = message;
    result.classList.toggle("error", isError);
  }

  async function loadMine(company) {
    const target = $("#my-contract-obligations-table");
    try {
      const rows = await request("/api/contract-obligations/mine?company_id=" + encodeURIComponent(company));
      target.innerHTML = rows.length ? rows.map(row =>
        "<tr><td>" + escapeHtml(row.contract_number) + "</td><td>" + escapeHtml(row.title) +
        "</td><td>" + escapeHtml(row.due_date) + "</td><td>" + escapeHtml(row.reminder_date || "—") +
        "</td><td>" + escapeHtml(dueLabels[row.due_state] || row.due_state) + " · " +
        escapeHtml(statusLabels[row.status] || row.status) + "</td></tr>"
      ).join("") : "<tr><td colspan='5'>در حال حاضر تعهد باز تخصیص‌یافته‌ای به حساب شما وجود ندارد.</td></tr>";
    } catch (error) {
      target.innerHTML = "<tr><td colspan='5'>" + escapeHtml(error.message) + "</td></tr>";
    }
  }

  async function refresh() {
    const company = currentCompany();
    state.company = company;
    const obligationSelect = form.elements.obligation_id;
    const assigneeSelect = form.elements.assigned_user_id;
    obligationSelect.innerHTML = "<option value=''>در حال دریافت تعهدها...</option>";
    assigneeSelect.innerHTML = "<option value=''>بدون مسئول حسابی / رفع تخصیص</option>";
    try {
      const [allRows, members] = await Promise.all([
        request("/api/contract-obligations?company_id=" + encodeURIComponent(company) + "&limit=500"),
        request("/api/contract-obligations/assignees?company_id=" + encodeURIComponent(company))
      ]);
      state.obligations = allRows.filter(row => ["open", "in_progress"].includes(row.status));
      state.assignees = members;
      obligationSelect.innerHTML = "<option value=''>انتخاب تعهد</option>" + state.obligations.map(row =>
        "<option value='" + Number(row.id) + "'>" + escapeHtml(row.contract_number) + " — " +
        escapeHtml(row.title) + (row.responsible_person ? " (" + escapeHtml(row.responsible_person) + ")" : "") + "</option>"
      ).join("");
      assigneeSelect.innerHTML = "<option value=''>بدون مسئول حسابی / رفع تخصیص</option>" + members.map(member =>
        "<option value='" + Number(member.user_id) + "'>" + escapeHtml(member.full_name) + "</option>"
      ).join("");
      setMessage("فهرست تعهدها و اعضای فعال شرکت بارگذاری شد.");
    } catch (error) {
      obligationSelect.innerHTML = "<option value=''>فهرست تعهدها در دسترس نیست</option>";
      assigneeSelect.innerHTML = "<option value=''>فهرست اعضا در دسترس نیست</option>";
      setMessage(error.message, true);
    }
    await loadMine(company);
  }

  const ASSIGNMENT_PENDING_PREFIX="holdingSmart.contractObligationAssignment.pending.v1:";
  const assignmentPendingFallback={};
  async function assignmentIdempotencyKey(scope,fingerprintPayload){
    const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(fingerprintPayload)));
    const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
    const storageKey=ASSIGNMENT_PENDING_PREFIX+scope;
    let pending=null;
    try{pending=JSON.parse(sessionStorage.getItem(storageKey)||"null")}catch{}
    if(!pending)pending=assignmentPendingFallback[storageKey];
    if(!pending||pending.fingerprint!==fingerprint){
      const randomBytes=new Uint8Array(24);
      crypto.getRandomValues(randomBytes);
      const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
      pending={fingerprint,key:"contract-obligation-assignment-ui-"+token};
      assignmentPendingFallback[storageKey]=pending;
      try{sessionStorage.setItem(storageKey,JSON.stringify(pending))}catch{}
    }
    return pending.key;
  }
  function clearAssignmentIdempotencyKey(scope){
    const storageKey=ASSIGNMENT_PENDING_PREFIX+scope;
    delete assignmentPendingFallback[storageKey];
    try{sessionStorage.removeItem(storageKey)}catch{}
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const submit=form.querySelector('button[type="submit"],button:not([type])');
    if(submit?.disabled)return;
    const obligationId = Number(form.elements.obligation_id.value);
    if (!obligationId) return setMessage("ابتدا یک تعهد باز یا در حال انجام انتخاب کنید.", true);
    const selected = state.obligations.find(row => Number(row.id) === obligationId);
    if (!selected) return setMessage("تعهد انتخاب‌شده دیگر در فهرست جاری نیست؛ فهرست را بروزرسانی کنید.", true);
    const rawId = String(form.elements.assigned_user_id.value || "").trim();
    const assignedUserId = rawId ? Number(rawId) : null;
    const payload={assigned_user_id:assignedUserId};
    const scope=state.company+":"+Number(selected.contract_id)+":"+obligationId;
    if(submit)submit.disabled=true;
    try {
      const idempotencyKey=await assignmentIdempotencyKey(scope,{
        company_id:state.company,contract_id:Number(selected.contract_id),
        obligation_id:obligationId,payload
      });
      await request("/api/contracts/" + Number(selected.contract_id) + "/obligations/" + obligationId +
        "/assignee?company_id=" + encodeURIComponent(state.company), {
          method:"PUT",
          headers:{"Idempotency-Key":idempotencyKey},
          body:JSON.stringify(payload)
        });
      clearAssignmentIdempotencyKey(scope);
      setMessage(assignedUserId === null ? "تخصیص حسابی تعهد برداشته شد." : "تعهد به عضو انتخاب‌شده تخصیص یافت.");
      await refresh();
      if(typeof window.loadSelectedContractObligations==="function"){
        await window.loadSelectedContractObligations();
      }
    } catch (error) {
      setMessage(error.message, true);
    } finally {
      if(submit)submit.disabled=false;
    }
  });

  form.elements.obligation_id.addEventListener("change", () => {
    const row = state.obligations.find(item => Number(item.id) === Number(form.elements.obligation_id.value));
    form.elements.assigned_user_id.value = row?.assigned_user_id ? String(row.assigned_user_id) : "";
  });

  // Reuse this established company-scoped assignment form from a selected contract row.
  window.openContractObligationAssignment = async (contractId, obligationId) => {
    const company = currentCompany();
    if (state.company !== company || !state.obligations.length) await refresh();
    else await refresh();
    const row = state.obligations.find(item =>
      Number(item.id) === Number(obligationId) &&
      Number(item.contract_id) === Number(contractId)
    );
    if (!row) throw new Error("تعهد انتخاب‌شده در شرکت جاری یافت نشد یا قابل تخصیص نیست");
    form.elements.obligation_id.value = String(row.id);
    form.elements.obligation_id.dispatchEvent(new Event("change", { bubbles: true }));
    form.elements.assigned_user_id.value = row.assigned_user_id ? String(row.assigned_user_id) : "";
    setMessage("تعهد مربوط به قرارداد انتخاب‌شده بارگذاری شد؛ عضو فعال شرکت را انتخاب کنید.");
    $("#contract-obligation-assignment-panel").scrollIntoView({ behavior: "smooth", block: "start" });
  };

  $("#refresh-obligation-assignment").addEventListener("click", refresh);
  $("#contract-form [name=company_id]")?.addEventListener("change", refresh);
  $(".nav-item[data-view=contracts]")?.addEventListener("click", refresh);
  refresh();
})();