const $=(selector)=>document.querySelector(selector);const $$=(selector)=>[...document.querySelectorAll(selector)];const API="";let sessionToken=null;let authRequired=false;function toast(message){const el=$("#toast");el.textContent=message;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),3200)}async function requestWithMetadata(path,options={}){
  const multipart=typeof FormData!=="undefined"&&options.body instanceof FormData;
  const headers=multipart?{}:{"Content-Type":"application/json"};
  if(sessionToken)headers.Authorization="Bearer "+sessionToken;
  Object.assign(headers,options.headers||{});
  const response=await fetch(API+path,{...options,headers});
  const body=await response.json().catch(()=>({detail:"پاسخ نامعتبر از سرور"}));
  if(!response.ok){
    const error=new Error(body.detail||"درخواست ناموفق بود");
    error.status=response.status;
    throw error;
  }
  return {body,headers:response.headers};
}
async function request(path,options={}){
  const result=await requestWithMetadata(path,options);
  return result.body;
}
async function requestAllTemplates(companyId,category=null){
  const rows=[];
  const pageSize=250;
  const maximumRows=10000;
  let offset=0;
  while(true){
    const params=new URLSearchParams({
      company_id:String(companyId),
      limit:String(pageSize),
      offset:String(offset)
    });
    if(category)params.set("category",String(category));
    const page=await requestWithMetadata("/api/templates?"+params.toString());
    if(!Array.isArray(page.body))throw new Error("ساختار پاسخ فهرست الگوها معتبر نیست.");
    rows.push(...page.body);
    const hasMore=page.headers.get("X-Has-More")==="true";
    if(!hasMore)return rows;
    if(page.body.length===0)throw new Error("صفحه‌بندی کاتالوگ الگوها پیشرفت نکرد.");
    offset+=page.body.length;
    if(offset>=maximumRows)throw new Error("تعداد الگوها از سقف بارگذاری یکپارچه بیشتر است؛ فیلتر دسته‌بندی را محدود کنید.");
  }
}
async function requestAllContracts(companyId,filters={}){
  const rows=[];
  const pageSize=250;
  const maximumRows=10000;
  let offset=0;
  while(true){
    const params=new URLSearchParams({
      company_id:String(companyId),
      limit:String(pageSize),
      offset:String(offset)
    });
    for(const key of ["q","status","contract_type"]){
      const value=filters[key];
      if(value!==undefined&&value!==null&&String(value).trim())params.set(key,String(value).trim());
    }
    const page=await requestWithMetadata("/api/contracts?"+params.toString());
    if(!Array.isArray(page.body))throw new Error("ساختار پاسخ فهرست قراردادها معتبر نیست.");
    rows.push(...page.body);
    const hasMore=page.headers.get("X-Has-More")==="true";
    if(!hasMore)return rows;
    if(page.body.length===0)throw new Error("صفحه‌بندی فهرست قراردادها پیشرفت نکرد.");
    offset+=page.body.length;
    if(offset>=maximumRows)throw new Error("تعداد قراردادها از سقف بارگذاری یکپارچه بیشتر است؛ فیلتر جست‌وجو را محدود کنید.");
  }
}
async function requestAllCommercial(path,companyId,filters={}){
  const rows=[];
  const pageSize=250;
  const maximumRows=10000;
  let offset=0;
  while(true){
    const params=new URLSearchParams({
      company_id:String(companyId),
      limit:String(pageSize),
      offset:String(offset)
    });
    for(const [key,value] of Object.entries(filters)){
      if(value!==undefined&&value!==null&&String(value).trim())params.set(key,String(value));
    }
    const page=await requestWithMetadata(path+"?"+params.toString());
    if(!Array.isArray(page.body))throw new Error("ساختار پاسخ فهرست بازرگانی معتبر نیست.");
    rows.push(...page.body);
    const hasMore=page.headers.get("X-Has-More")==="true";
    if(!hasMore)return rows;
    if(page.body.length===0)throw new Error("صفحه‌بندی فهرست بازرگانی پیشرفت نکرد.");
    offset+=page.body.length;
    if(offset>=maximumRows)throw new Error("تعداد ردیف‌های بازرگانی از سقف بارگذاری یکپارچه بیشتر است.");
  }
}
function formData(form){return Object.fromEntries(new FormData(form).entries())}
function contractPayload(data){
  const amountText=String(data.amount_minor??"").trim();
  const amount=amountText===""?null:Number(amountText);
  if(amount!==null&&(!Number.isSafeInteger(amount)||amount<0))throw new Error("مبلغ قرارداد باید عدد صحیح و نامنفی باشد.");
  return {...data,amount_minor:amount,currency:String(data.currency||"IRR").trim().toUpperCase(),start_date:data.start_date||null,end_date:data.end_date||null};
}
const contractTypeLabels={service:"خدمات",goods_purchase:"خرید کالا و تجهیزات",construction:"پیمانکاری / اجرایی",nda:"محرمانگی",amendment:"الحاقیه / اصلاحیه",other:"سایر"};
const contractStatusLabels={draft:"پیش‌نویس",review:"در بررسی",approved:"تأییدشده",archived:"بایگانی‌شده"};const contractRequestStatusLabels={submitted:"ثبت‌شده",under_review:"در بررسی اولیه",approved:"تأیید اولیه",rejected:"ردشده"};
const contractRequestPriorityLabels={normal:"عادی",high:"زیاد",urgent:"فوری"};
const contractRequestConflictLabels={not_declared:"هنوز اعلام نشده",none:"تعارضی اعلام نمی‌شود",declared:"تعارض اعلام شده"};
let contractRequestRows=[];
async function loadContractRequests(){
  const company=($("#contract-request-form [name=company_id]")?.value||activeCompanyId||"company-demo").trim();
  const params=new URLSearchParams({company_id:company});
  const q=$("#contract-requests-search")?.value?.trim()||"";
  const status=$("#contract-requests-status")?.value||"";
  const type=$("#contract-requests-type")?.value||"";
  if(q)params.set("q",q);
  if(status)params.set("status",status);
  if(type)params.set("contract_type",type);
  try{
    const rows=await request("/api/contract-requests?"+params.toString());
    contractRequestRows=rows;
    $("#contract-request-detail-panel").classList.add("hidden");
    $("#contract-requests-table").innerHTML=rows.length?rows.map(x=>{
      const amount=x.amount_minor===null||x.amount_minor===undefined?"—":Number(x.amount_minor).toLocaleString("fa-IR")+" "+escapeHtml(x.currency||"IRR");
      const details="<button type='button' data-request-details='"+x.id+"'>جزئیات</button>";
      let action=details;
      if(x.status==="submitted")action="<button type='button' data-request-start-review='"+x.id+"'>شروع بررسی</button> "+details;
      else if(x.status==="under_review")action="<button type='button' data-request-select-decision='"+x.id+"'>ثبت تصمیم</button> "+details;
      else if(x.status==="approved"&&!x.contract_id)action="<button type='button' data-request-convert='"+x.id+"'>تهیه پیش‌نویس</button> "+details;
      else if(x.contract_id)action="<button type='button' data-request-open-contract='"+x.id+"'>مشاهده قرارداد #"+x.contract_id+"</button> "+details;
      return "<tr><td>"+escapeHtml(x.request_number)+"</td><td>"+escapeHtml(x.subject)+"</td><td>"+escapeHtml(x.requester_name)+"</td><td>"+escapeHtml(x.proposed_counterparty_name||"—")+"</td><td>"+escapeHtml(contractTypeLabels[x.contract_type]||"سایر")+"</td><td>"+amount+"</td><td>"+escapeHtml(contractRequestPriorityLabels[x.priority]||x.priority)+"</td><td>"+escapeHtml(contractRequestStatusLabels[x.status]||x.status)+"</td><td>"+action+"</td></tr>";
    }).join(""):"<tr><td colspan='9'>درخواستی با این مشخصات یافت نشد.</td></tr>";
  }catch(e){toast(e.message)}
}
function contractRequestPayload(data){
  const raw=String(data.amount_minor??"").trim();
  const amount=raw===""?null:Number(raw);
  if(amount!==null&&(!Number.isSafeInteger(amount)||amount<0))throw new Error("مبلغ برآوردی باید عدد صحیح و نامنفی باشد.");
  return {...data,amount_minor:amount,currency:String(data.currency||"IRR").trim().toUpperCase(),needed_by:data.needed_by||null};
}
const CONTRACT_REQUEST_PENDING_KEY="holdingSmart.contractRequest.pending.v1";
let pendingContractRequestFallback=null;
async function contractRequestIdempotencyKey(payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(CONTRACT_REQUEST_PENDING_KEY)||"null")}catch{}
  if(!pending)pending=pendingContractRequestFallback;
  if(!pending||pending.fingerprint!==fingerprint||typeof pending.key!=="string"||pending.key.length<16){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"contract-request-ui-"+token};
    pendingContractRequestFallback=pending;
    try{sessionStorage.setItem(CONTRACT_REQUEST_PENDING_KEY,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearContractRequestIdempotencyKey(){
  pendingContractRequestFallback=null;
  try{sessionStorage.removeItem(CONTRACT_REQUEST_PENDING_KEY)}catch{}
}
$("#contract-request-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  try{
    const payload=contractRequestPayload(formData(form));
    const idempotencyKey=await contractRequestIdempotencyKey(payload);
    const row=await request("/api/contract-requests",{
      method:"POST",
      headers:{"Idempotency-Key":idempotencyKey},
      body:JSON.stringify(payload)
    });
    clearContractRequestIdempotencyKey();
    $("#contract-request-result").textContent="درخواست "+row.request_number+" ثبت شد. وضعیت فعلی: ثبت‌شده برای بررسی اولیه.";
    form.reset();
    form.elements.company_id.value=payload.company_id;
    form.elements.currency.value="IRR";
    form.elements.conflict_of_interest.value="not_declared";
    await loadContractRequests();
    toast("درخواست قرارداد ثبت شد.");
  }catch(err){$("#contract-request-result").textContent=err.message;toast(err.message)}
  finally{if(submit)submit.disabled=false}
});
$("#refresh-contract-requests").addEventListener("click",loadContractRequests);
$("#close-contract-request-detail").addEventListener("click",()=>$("#contract-request-detail-panel").classList.add("hidden"));
$("#contract-requests-search").addEventListener("change",loadContractRequests);
$("#contract-requests-status").addEventListener("change",loadContractRequests);
$("#contract-requests-type").addEventListener("change",loadContractRequests);
$("#contract-requests-table").addEventListener("click",async e=>{
  const details=e.target.closest("[data-request-details]");
  const start=e.target.closest("[data-request-start-review]");
  const select=e.target.closest("[data-request-select-decision]");
  const convert=e.target.closest("[data-request-convert]");
  const openContract=e.target.closest("[data-request-open-contract]");
  const company=($("#contract-request-form [name=company_id]")?.value||activeCompanyId||"company-demo").trim();
  if(details){
    const row=contractRequestRows.find(item=>item.id===Number(details.dataset.requestDetails));
    if(!row)return;
    const amount=row.amount_minor===null||row.amount_minor===undefined?"اعلام نشده":Number(row.amount_minor).toLocaleString("fa-IR")+" "+escapeHtml(row.currency||"IRR");
    const fields=[
      ["شماره پیگیری",row.request_number],
      ["وضعیت",contractRequestStatusLabels[row.status]||row.status],
      ["واحد درخواست‌کننده",row.department||"اعلام نشده"],
      ["نام درخواست‌کننده",row.requester_name],
      ["نوع قرارداد",contractTypeLabels[row.contract_type]||"سایر"],
      ["موضوع",row.subject],
      ["ضرورت و محدوده کار",row.justification],
      ["طرف قرارداد پیشنهادی",row.proposed_counterparty_name||"اعلام نشده"],
      ["مرجع بودجه",row.budget_reference||"اعلام نشده"],
      ["مبلغ برآوردی",amount],
      ["تاریخ موردنیاز",row.needed_by||"اعلام نشده"],
      ["اولویت",contractRequestPriorityLabels[row.priority]||row.priority],
      ["اعلام تعارض منافع",contractRequestConflictLabels[row.conflict_of_interest]||row.conflict_of_interest],
      ["توضیح تعارض منافع",row.conflict_details||"—"],
      ["ثبت‌کننده سامانه",row.created_by],
      ["توضیح تصمیم",row.decision_comment||"—"],
      ["قرارداد ایجادشده",row.contract_id?("شناسه پرونده قرارداد: "+row.contract_id):"هنوز ایجاد نشده"]
    ];
    $("#contract-request-detail").innerHTML=fields.map(([label,value])=>"<div class='panel'><strong>"+escapeHtml(label)+"</strong><p>"+escapeHtml(value)+"</p></div>").join("");
    $("#contract-request-detail-panel").classList.remove("hidden");
    $("#contract-request-detail-panel").scrollIntoView({behavior:"smooth",block:"start"});
    return;
  }
  if(convert){
    const row=contractRequestRows.find(item=>item.id===Number(convert.dataset.requestConvert));
    if(!row||row.status!=="approved"||row.contract_id)return;
    try{
      const templates=await requestAllTemplates(company);
      const publishedTemplates=templates.filter(item=>item.published_version!==null&&item.published_version!==undefined);
      const selector=$("#request-conversion-template");
      selector.innerHTML=publishedTemplates.length?'<option value="">انتخاب الگوی منتشرشده</option>'+publishedTemplates.map(item=>"<option value='"+item.id+"'>"+escapeHtml(item.published_category||item.category||"عمومی")+" — "+escapeHtml(item.published_name||item.name)+" — "+escapeHtml(item.code)+" (نسخه "+item.published_version+")</option>").join(""):'<option value="">برای این شرکت الگوی منتشرشده‌ای موجود نیست</option>';
      $("#contract-request-convert-form [name=company_id]").value=company;
      $("#contract-request-convert-form [name=request_id]").value=String(row.id);
      $("#contract-request-convert-form [name=contract_number]").value="CTR-"+row.request_number;
      $("#contract-request-convert-form [name=title]").value=row.subject;
      $("#contract-request-convert-form").classList.remove("hidden");
      $("#contract-request-convert-result").textContent="درخواست "+row.request_number+"؛ الگوی مناسب را انتخاب و شماره قرارداد را بررسی کنید.";
      $("#contract-request-convert-form").scrollIntoView({behavior:"smooth",block:"start"});
    }catch(err){toast(err.message)}
    return;
  }
  if(openContract){
    const row=contractRequestRows.find(item=>item.id===Number(openContract.dataset.requestOpenContract));
    if(!row||!row.contract_id)return;
    $("#contract-form [name=company_id]").value=company;
    $("#contract-version-form [name=company_id]").value=company;
    $("#contract-version-form [name=contract_id]").value=String(row.contract_id);
    $("#contract-document-form [name=company_id]").value=company;
    $("#contract-document-form [name=contract_id]").value=String(row.contract_id);
    $("#contract-workflow-form [name=contract_id]").value=String(row.contract_id);
    navigate("contracts");
    await loadContractVersions();
    await loadContractDocuments();
    $("#contract-version-form").scrollIntoView({behavior:"smooth",block:"start"});
    return;
  }
  if(start){
    if(start.disabled)return;
    start.disabled=true;
    const requestId=Number(start.dataset.requestStartReview);
    const scope="start-review:"+company+":"+requestId;
    try{
      const key=await contractRequestMutationIdempotencyKey(scope,{company_id:company,request_id:requestId});
      const row=await request("/api/contract-requests/"+requestId+"/start-review?company_id="+encodeURIComponent(company),{
        method:"POST",headers:{"Idempotency-Key":key}
      });
      clearContractRequestMutationIdempotencyKey(scope);
      $("#contract-request-decision-form [name=company_id]").value=company;
      $("#contract-request-decision-form [name=request_id]").value=row.id;
      $("#contract-request-decision-result").textContent="بررسی اولیه "+row.request_number+" شروع شد.";
      await loadContractRequests();
    }catch(err){toast(err.message)}
    finally{start.disabled=false}
  }else if(select){
    const rowId=select.dataset.requestSelectDecision;
    $("#contract-request-decision-form [name=company_id]").value=company;
    $("#contract-request-decision-form [name=request_id]").value=rowId;
    $("#contract-request-decision-form").scrollIntoView({behavior:"smooth",block:"start"});
  }
});
const CONTRACT_REQUEST_PENDING_KEYS="holdingSmart.contractRequest.pending.v1";
let contractRequestPendingFallback={};
async function contractRequestMutationIdempotencyKey(scope,payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending={};
  try{pending=JSON.parse(sessionStorage.getItem(CONTRACT_REQUEST_PENDING_KEYS)||"{}")}catch{}
  if(!pending||typeof pending!=="object"||Array.isArray(pending))pending=contractRequestPendingFallback;
  const previous=pending[scope];
  if(!previous||previous.fingerprint!==fingerprint){
    const bytes=new Uint8Array(24);
    crypto.getRandomValues(bytes);
    const token=Array.from(bytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending[scope]={fingerprint,key:"contract-request-ui-"+token};
    contractRequestPendingFallback=pending;
    try{sessionStorage.setItem(CONTRACT_REQUEST_PENDING_KEYS,JSON.stringify(pending))}catch{}
  }
  return pending[scope].key;
}
function clearContractRequestMutationIdempotencyKey(scope){
  let pending={};
  try{pending=JSON.parse(sessionStorage.getItem(CONTRACT_REQUEST_PENDING_KEYS)||"{}")}catch{}
  if(!pending||typeof pending!=="object"||Array.isArray(pending))pending=contractRequestPendingFallback;
  delete pending[scope];
  contractRequestPendingFallback=pending;
  try{sessionStorage.setItem(CONTRACT_REQUEST_PENDING_KEYS,JSON.stringify(pending))}catch{}
}

const CONTRACT_DOCUMENT_PENDING_KEYS="holdingSmart.contractDocument.pending.v1";
let contractDocumentPendingFallback={};
function readContractDocumentPendingKeys(){
  let stored={};
  try{
    const parsed=JSON.parse(sessionStorage.getItem(CONTRACT_DOCUMENT_PENDING_KEYS)||"{}");
    if(parsed&&typeof parsed==="object"&&!Array.isArray(parsed))stored=parsed;
  }catch{}
  return {...stored,...contractDocumentPendingFallback};
}
function writeContractDocumentPendingKeys(pending){
  contractDocumentPendingFallback=pending;
  try{sessionStorage.setItem(CONTRACT_DOCUMENT_PENDING_KEYS,JSON.stringify(pending))}catch{}
}
async function contractDocumentWriteIdempotencyKey(scope,payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  const pending=readContractDocumentPendingKeys();
  const previous=pending[scope];
  if(!previous||previous.fingerprint!==fingerprint||
     typeof previous.key!=="string"||!/^contract-document-ui-[a-f0-9]{48}$/.test(previous.key)){
    const bytes=new Uint8Array(24);
    crypto.getRandomValues(bytes);
    const token=Array.from(bytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending[scope]={fingerprint,key:"contract-document-ui-"+token};
  }
  writeContractDocumentPendingKeys(pending);
  return pending[scope].key;
}
function clearContractDocumentWriteIdempotencyKey(scope){
  const pending=readContractDocumentPendingKeys();
  delete pending[scope];
  writeContractDocumentPendingKeys(pending);
}
$("#contract-request-decision-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const data=formData(form);
  const requestId=Number(data.request_id);
  const scope="decision:"+data.company_id+":"+requestId;
  const payload={decision:data.decision,comment:data.comment||""};
  try{
    const key=await contractRequestMutationIdempotencyKey(scope,{
      company_id:data.company_id,request_id:requestId,...payload
    });
    const row=await request("/api/contract-requests/"+requestId+"/decision?company_id="+encodeURIComponent(data.company_id),{
      method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify(payload)
    });
    clearContractRequestMutationIdempotencyKey(scope);
    $("#contract-request-decision-result").textContent=row.status==="approved"
      ?"درخواست تأیید اولیه شد؛ اکنون می‌تواند به مرحله تهیه پیش‌نویس از الگوی مصوب ارجاع شود."
      :"درخواست رد شد؛ علت در سابقه درخواست ثبت شد.";
    await loadContractRequests();
    toast("تصمیم بررسی اولیه ثبت شد.");
  }catch(err){$("#contract-request-decision-result").textContent=err.message;toast(err.message)}
  finally{if(submit)submit.disabled=false}
});
const CONTRACT_CONVERT_PENDING_KEY="holdingSmart.contractRequest.convert.pending.v1";
let pendingContractConvertFallback=null;
async function contractConversionIdempotencyKey(payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(CONTRACT_CONVERT_PENDING_KEY)||"null")}catch{}
  if(!pending)pending=pendingContractConvertFallback;
  if(!pending||pending.fingerprint!==fingerprint){
    const bytes=new Uint8Array(24);
    crypto.getRandomValues(bytes);
    const token=Array.from(bytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"contract-convert-ui-"+token};
    pendingContractConvertFallback=pending;
    try{sessionStorage.setItem(CONTRACT_CONVERT_PENDING_KEY,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearContractConversionIdempotencyKey(){
  pendingContractConvertFallback=null;
  try{sessionStorage.removeItem(CONTRACT_CONVERT_PENDING_KEY)}catch{}
}
$("#contract-request-convert-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const data=formData(form);
  const requestId=Number(data.request_id);
  const templateId=Number(data.template_id);
  const conversionPayload={
    request_id:requestId,
    company_id:data.company_id,
    template_id:templateId,
    contract_number:data.contract_number,
    title:data.title
  };
  try{
    const idempotencyKey=await contractConversionIdempotencyKey(conversionPayload);
    const result=await request("/api/contract-requests/"+requestId+"/create-contract?company_id="+encodeURIComponent(data.company_id),{
      method:"POST",
      headers:{"Idempotency-Key":idempotencyKey},
      body:JSON.stringify({template_id:templateId,contract_number:data.contract_number,title:data.title})
    });
    clearContractConversionIdempotencyKey();
    $("#contract-request-convert-result").textContent="پیش‌نویس قرارداد "+result.contract.contract_number+" ایجاد و به درخواست "+result.request.request_number+" متصل شد.";
    e.currentTarget.classList.add("hidden");
    await loadContractRequests();
    toast("پیش‌نویس قرارداد از درخواست ایجاد شد.");
    $("#contract-form [name=company_id]").value=data.company_id;
    $("#contract-version-form [name=company_id]").value=data.company_id;
    $("#contract-version-form [name=contract_id]").value=String(result.contract.id);
    $("#contract-document-form [name=company_id]").value=data.company_id;
    $("#contract-document-form [name=contract_id]").value=String(result.contract.id);
    $("#contract-workflow-form [name=contract_id]").value=String(result.contract.id);
    navigate("contracts");
    await loadContractVersions();
    await loadContractDocuments();
    $("#contract-version-form").scrollIntoView({behavior:"smooth",block:"start"});
  }catch(err){$("#contract-request-convert-result").textContent=err.message;toast(err.message)}
  finally{if(submit)submit.disabled=false}
});
function buildCsvReportUrl(path,company,filters={}){
  const params=new URLSearchParams({company_id:String(company||"").trim()});
  Object.entries(filters||{}).forEach(([key,value])=>{
    if(value===true)params.set(key,"true");
    else if(value!==false&&value!==null&&value!==undefined&&String(value).trim()){
      params.set(key,String(value).trim());
    }
  });
  return path+"?"+params.toString();
}
async function downloadCsvReport(path, filename, filters={}){
  const company=String(activeCompanyId||$("#contract-form [name=company_id]")?.value||"company-demo").trim();
  if(!company)throw new Error("شرکت فعال مشخص نیست.");
  const headers=sessionToken?{Authorization:"Bearer "+sessionToken}:{};
  const url=buildCsvReportUrl(path,company,filters);
  const response=await fetch(url,{headers,cache:"no-store"});
  if(!response.ok){
    let message="دریافت گزارش ناموفق بود.";
    try{const body=await response.json();message=body.detail?.message||body.detail||message;}catch{}
    throw new Error(typeof message==="string"?message:JSON.stringify(message));
  }
  const blob=await response.blob();
  const objectUrl=URL.createObjectURL(blob);
  const anchor=document.createElement("a");
  anchor.href=objectUrl;anchor.download=filename;document.body.appendChild(anchor);anchor.click();anchor.remove();
  setTimeout(()=>URL.revokeObjectURL(objectUrl),1000);
}
function bindCsvExport(buttonId,path,filename,getFilters=()=>({})){
  const button=$("#"+buttonId);
  if(!button)return;
  button.addEventListener("click",async()=>{
    button.disabled=true;
    try{await downloadCsvReport(path,filename,getFilters());toast("گزارش با موفقیت دریافت شد.");}
    catch(error){toast(error.message);}
    finally{button.disabled=false;}
  });
}
bindCsvExport("export-contracts-csv","/api/reports/contracts.csv","contracts.csv",()=>({
  q:$("#contracts-search")?.value||"",
  status:$("#contracts-status-filter")?.value||"",
  contract_type:$("#contracts-type-filter")?.value||""
}));
bindCsvExport("export-contract-obligations-csv","/api/reports/contract-obligations.csv","contract-obligations.csv",()=>({
  q:$("#contract-obligation-search")?.value||"",
  status:$("#contract-obligation-status")?.value||"",
  overdue_only:$("#contract-obligation-overdue-only")?.checked||false,
  reminder_due_only:$("#contract-obligation-reminder-due-only")?.checked||false
}));
bindCsvExport("export-orders-csv","/api/reports/purchase-orders.csv","purchase-orders.csv",()=>({
  q:$("#orders-export-search")?.value||"",
  status:$("#orders-export-status")?.value||""
}));

function navigate(view){Array.from(document.querySelectorAll(".view")).forEach(el=>el.classList.toggle("hidden",el.id!==`view-${view}`));Array.from(document.querySelectorAll(".nav-item")).forEach(el=>el.classList.toggle("active",el.dataset.view===view));if(view==="contracts"){loadContracts();loadContractObligationRegister();loadContractSignatures();loadContractExpiryWatch();}if(view==="requests")loadContractRequests();if(view==="templates")loadTemplates();if(view==="suppliers")loadSuppliers();if(view==="overview")loadMetrics();if(view==="orders"){loadOrders();loadWarehouseOptions();loadPurchaseStockItems($("#purchase-order-item-form [name=company_id]")?.value||"company-demo");const quotationForm=$("#quotation-form");const quotationCompany=String(quotationForm?.elements.company_id.value||activeCompanyId||"").trim();if(quotationForm&&(quotationOptionsCompanyId!==quotationCompany||!quotationForm.elements.rfq_id.value))loadQuotationOptions(quotationCompany)}if(view==="inventory"){loadWarehouses();loadStockCatalog()};if(view==="rfqs"){loadRfqs();loadRfqSupplierOptions();loadRfqContractOptions()};if(view==="audit"){loadAudit();loadCompanySessions()}}$$(".nav-item").forEach(el=>el.addEventListener("click",()=>navigate(el.dataset.view)));$$("[data-go]").forEach(el=>el.addEventListener("click",()=>navigate(el.dataset.go)));let contractRows=[];
const amendmentTypeLabels={
  supplemental:"تکمیلی",modifying:"اصلاح مفاد",replacement:"جایگزینی مفاد",
  termination:"خاتمه / فسخ توافقی",other:"سایر"
};
let amendmentTemplateRows=[];
async function loadAmendmentTemplateOptions(companyId){
  const select=$("#contract-amendment-template");
  select.innerHTML="<option value=''>در حال بارگذاری…</option>";
  amendmentTemplateRows=[];
  try{
    const rows=await requestAllTemplates(companyId);
    amendmentTemplateRows=rows.filter(row=>row.active!==0&&row.published_version!==null&&row.published_version!==undefined);
    select.innerHTML=amendmentTemplateRows.length
      ?"<option value=''>انتخاب الگوی منتشرشده</option>"+amendmentTemplateRows.map(row=>"<option value='"+escapeHtml(row.id)+"'>"+escapeHtml(row.published_name||row.name)+" · نسخه "+escapeHtml(row.published_version)+" · "+escapeHtml(row.published_category||row.category||"عمومی")+"</option>").join("")
      :"<option value=''>الگوی منتشرشده‌ای برای این شرکت در دسترس نیست</option>";
    select.disabled=!amendmentTemplateRows.length;
  }catch(err){
    select.innerHTML="<option value=''>خطا در بارگذاری الگوها</option>";
    select.disabled=true;
    toast(err.message);
  }
}
async function loadContractAmendments(parentContractId,companyId){
  const body=$("#contract-amendments-table");
  try{
    const rows=await request("/api/contracts/"+Number(parentContractId)+"/amendments?company_id="+encodeURIComponent(companyId));
    body.innerHTML=rows.length?rows.map(row=>{
      const state=row.amendment_archive_status==="archived"?"بایگانی‌شده":
        ({draft:"پیش‌نویس",review:"در بررسی",approved:"تأییدشده",archived:"بایگانی‌شده"}[row.amendment_status]||row.amendment_status);
      return "<tr><td>"+escapeHtml(row.amendment_number)+"</td><td>"+escapeHtml(row.amendment_contract_number)+"</td>"+
        "<td>"+escapeHtml(row.amendment_title)+"</td><td>"+escapeHtml(amendmentTypeLabels[row.amendment_type]||row.amendment_type)+"</td>"+
        "<td>"+escapeHtml(row.parent_version_number)+"</td><td>"+escapeHtml(state)+"</td>"+
        "<td>"+escapeHtml(row.reason)+"<div class='muted'>"+escapeHtml(row.change_summary)+"</div></td>"+
        "<td><button type='button' data-amendment-view='"+escapeHtml(row.amendment_contract_id)+"'>متن قبل / بعد</button> "+
        "<button type='button' data-amendment-open-child='"+escapeHtml(row.amendment_contract_id)+"'>باز کردن پرونده</button></td></tr>";
    }).join(""):"<tr><td colspan='8'>برای این قرارداد الحاقیه‌ای ثبت نشده است.</td></tr>";
  }catch(err){
    body.innerHTML="<tr><td colspan='8'>"+escapeHtml(err.message)+"</td></tr>";
    toast(err.message);
  }
}
async function openContractAmendmentWorkbench(parent){
  const panel=$("#contract-amendment-panel");
  $("#contract-amendment-child-lineage").classList.add("hidden");
  $("#contract-amendment-diff").classList.add("hidden");
  const form=$("#contract-amendment-form");
  form.reset();
  const companyId=String($("#contract-form [name=company_id]")?.value||activeCompanyId||"").trim();
  form.elements.company_id.value=companyId;
  form.elements.parent_contract_id.value=String(parent.id);
  $("#contract-amendment-parent-context").textContent=
    "قرارداد مادر: "+parent.contract_number+" — "+parent.title+
    " | نسخه مبنا: "+parent.approved_version+
    " | وضعیت بایگانی: "+(parent.archive_status==="archived"?"بایگانی‌شده":"فعال");
  panel.classList.remove("hidden");
  $("#contract-amendment-result").textContent="";
  await loadAmendmentTemplateOptions(companyId);
  try{
    const versions=await request("/api/contracts/"+Number(parent.id)+"/versions?company_id="+encodeURIComponent(companyId));
    const base=versions.find(row=>Number(row.version_number)===Number(parent.approved_version));
    form.elements.before_text.value=base?.body_snapshot||"";
    if(base?.body_snapshot){
      $("#contract-amendment-result").textContent="متن نسخه تأییدشده "+parent.approved_version+" در بخش «متن مبنا» بارگذاری شد؛ بخش مرتبط را برای ثبت تغییر انتخاب کنید.";
    }
  }catch(err){toast(err.message)}
  await loadContractAmendments(parent.id,companyId);
  panel.scrollIntoView({behavior:"smooth",block:"start"});
}
async function openAmendmentChildContract(contractId){
  const companyId=String($("#contract-form [name=company_id]")?.value||activeCompanyId||"").trim();
  const lineagePanel=$("#contract-amendment-child-lineage");
  lineagePanel.classList.add("hidden");
  try{
    const lineage=await request("/api/contracts/"+Number(contractId)+"/amendment?company_id="+encodeURIComponent(companyId));
    $("#contract-amendment-child-lineage-text").textContent=
      "این پرونده الحاقیه شماره "+lineage.amendment_number+" برای قرارداد مادر "+
      lineage.parent_contract_number+" («"+lineage.parent_contract_title+"») و مبتنی بر نسخه "+
      lineage.parent_version_number+" است. اثر انگشت نسخه مبنا: "+lineage.parent_version_sha256;
    lineagePanel.classList.remove("hidden");
  }catch(err){
    // A regular contract has no amendment lineage; keep the optional panel hidden.
  }
  $("#contract-version-form [name=company_id]").value=companyId;
  $("#contract-version-form [name=contract_id]").value=String(contractId);
  $("#contract-document-form [name=company_id]").value=companyId;
  $("#contract-document-form [name=contract_id]").value=String(contractId);
  $("#contract-signature-form [name=company_id]").value=companyId;
  $("#contract-signature-form [name=contract_id]").value=String(contractId);
  $("#contract-workflow-form [name=contract_id]").value=String(contractId);
  navigate("contracts");
  await loadContractVersions();
  await loadContractDocuments();
  await loadContractSignatures();
  $("#contract-document-form").scrollIntoView({behavior:"smooth",block:"start"});
}
async function loadContracts(){
  const company=($("#contract-form [name=company_id]")?.value||"company-demo").trim();
  const search=$("#contracts-search")?.value?.trim()||"";
  const status=$("#contracts-status-filter")?.value||"";
  const contractType=$("#contracts-type-filter")?.value||"";
  try{
    const rows=await requestAllContracts(company,{q:search,status,contract_type:contractType});
    contractRows=rows;
    $("#contracts-table").innerHTML=rows.length?rows.map(x=>{
      const amount=x.amount_minor===null||x.amount_minor===undefined?"—":Number(x.amount_minor).toLocaleString("fa-IR")+" "+escapeHtml(x.currency||"IRR");
      const hasApprovedBase=x.status==="approved"&&x.approved_version!==null&&Number(x.approved_version)===Number(x.current_version);
      const amendmentAction=hasApprovedBase?" <button type='button' data-contract-amendments='"+escapeHtml(x.id)+"'>ایجاد الحاقیه</button>":"";
      return `<tr><td>${x.id}</td><td>${escapeHtml(x.contract_number)}</td><td>${escapeHtml(x.title)}</td><td>${escapeHtml(x.counterparty_name||"—")}</td><td>${escapeHtml(contractTypeLabels[x.contract_type]||"سایر")}</td><td>${amount}</td><td>${escapeHtml(x.end_date||"—")}</td><td>${escapeHtml(contractStatusLabels[(x.archive_status==="archived"||x.status==="archived")?"archived":x.status]||x.status)}</td><td>${x.current_version}</td><td><button type="button" data-contract-versions="${x.id}">تاریخچه / اسناد</button> <button type="button" data-contract-obligations="${x.id}">تعهدات</button><button type="button" data-contract-procurement="${x.id}">پیوندهای بازرگانی</button>${amendmentAction}</td></tr>`;
    }).join(""):'<tr><td colspan="10">قراردادی با این مشخصات یافت نشد.</td></tr>';
  }catch(e){toast(e.message)}
}

let contractProcurementTraceRequest=0;
async function loadContractProcurementTrace(contractId){
  const company=($("#contract-form [name=company_id]")?.value||"").trim();
  const contract=contractRows.find(row=>Number(row.id)===Number(contractId));
  const panel=$("#contract-procurement-trace-panel");
  if(!company||!contract||!panel){
    toast("پرونده قرارداد در شرکت فعال یافت نشد");
    return;
  }
  const requestId=++contractProcurementTraceRequest;
  $("#contract-procurement-trace-context").textContent=
    contract.contract_number+" · "+contract.title;
  $("#contract-procurement-trace-summary").textContent="در حال بارگذاری پیوندهای بازرگانی…";
  $("#contract-procurement-rfqs").innerHTML='<tr><td colspan="6">در حال بارگذاری…</td></tr>';
  $("#contract-procurement-orders").innerHTML='<tr><td colspan="9">در حال بارگذاری…</td></tr>';
  panel.classList.remove("hidden");
  panel.scrollIntoView({behavior:"smooth",block:"start"});
  try{
    const result=await request(
      "/api/commercial/contracts/"+Number(contractId)+"/procurement-trace?company_id="+encodeURIComponent(company)
    );
    if(requestId!==contractProcurementTraceRequest||
       company!==($("#contract-form [name=company_id]")?.value||"").trim())return;
    const money=(value,currency)=>Number(value||0).toLocaleString("fa-IR")+" "+escapeHtml(currency||"IRR");
    const statusLabels={draft:"پیش‌نویس",issued:"صادرشده",received:"دریافت‌شده",cancelled:"لغوشده"};
    $("#contract-procurement-trace-summary").textContent=
      Number(result.rfq_count||0).toLocaleString("fa-IR")+" استعلام مرتبط · "+
      Number(result.purchase_order_count||0).toLocaleString("fa-IR")+" سفارش خرید مرتبط";
    $("#contract-procurement-rfqs").innerHTML=result.rfqs.length?result.rfqs.map(row=>
      "<tr><td>"+escapeHtml(row.rfq_number)+"</td><td>"+escapeHtml(row.title)+"</td>"+
      "<td>"+escapeHtml(row.response_due_date||"—")+"</td>"+
      "<td>"+escapeHtml(row.status)+"</td>"+
      "<td>"+Number(row.invited_supplier_count||0).toLocaleString("fa-IR")+"</td>"+
      "<td>"+Number(row.quotation_count||0).toLocaleString("fa-IR")+"</td></tr>"
    ).join(""):"<tr><td colspan='6'>استعلامی به این قرارداد پیوند نخورده است.</td></tr>";
    $("#contract-procurement-orders").innerHTML=result.purchase_orders.length?result.purchase_orders.map(row=>
      "<tr><td>"+escapeHtml(row.po_number)+"</td><td>"+escapeHtml(row.rfq_number)+"</td>"+
      "<td>"+escapeHtml(row.supplier_name)+"</td>"+
      "<td>"+escapeHtml(statusLabels[row.status]||row.status)+"</td>"+
      "<td>"+money(row.amount_minor,row.currency)+"</td>"+
      "<td>"+money(row.received_amount_minor,row.currency)+"</td>"+
      "<td>"+money(row.returned_amount_minor,row.currency)+"</td>"+
      "<td>"+money(row.net_received_amount_minor,row.currency)+"</td>"+
      "<td>"+money(row.remaining_amount_minor,row.currency)+"</td></tr>"
    ).join(""):"<tr><td colspan='9'>سفارش خرید برنده‌ای برای این قرارداد ثبت نشده است.</td></tr>";
  }catch(err){
    if(requestId!==contractProcurementTraceRequest)return;
    $("#contract-procurement-trace-summary").textContent=err.message;
    $("#contract-procurement-rfqs").innerHTML="<tr><td colspan='6'>اطلاعات استعلام بارگذاری نشد.</td></tr>";
    $("#contract-procurement-orders").innerHTML="<tr><td colspan='9'>اطلاعات سفارش بارگذاری نشد.</td></tr>";
    toast(err.message);
  }
}
const obligationStatusLabels={open:"باز",in_progress:"در حال انجام",completed:"انجام‌شده",waived:"صرف‌نظرشده"};
const obligationDueLabels={overdue:"معوق",due_today:"سررسید امروز",reminder_due:"زمان یادآوری",upcoming:"در آینده",resolved:"مختومه"};
const obligationTypeLabels={delivery:"تحویل",payment:"پرداخت",report:"گزارش",insurance:"بیمه و ضمانت",renewal:"تمدید",other:"سایر"};
let selectedObligationContract=null;
async function loadContractObligationRegister(){
  const company=($("#contract-form [name=company_id]")?.value||"company-demo").trim();
  const status=$("#contract-obligation-status")?.value||"";
  const query=$("#contract-obligation-search")?.value?.trim()||"";
  try{
    const rows=await requestAllCommercial("/api/contract-obligations",company,{
      status:status||undefined,
      q:query||undefined,
      overdue_only:$("#contract-obligation-overdue-only")?.checked||false,
      reminder_due_only:$("#contract-obligation-reminder-due-only")?.checked||false
    });
    $("#contract-obligations-table").innerHTML=rows.length?rows.map(row=>{
      let actions="";
      if(row.status==="open"){
        actions+="<button type='button' data-obligation-transition='in_progress' data-obligation-id='"+row.id+"' data-contract-id='"+row.contract_id+"'>شروع</button> ";
        actions+="<button type='button' data-obligation-transition='completed' data-obligation-id='"+row.id+"' data-contract-id='"+row.contract_id+"'>تکمیل</button> ";
      }else if(row.status==="in_progress"){
        actions+="<button type='button' data-obligation-transition='completed' data-obligation-id='"+row.id+"' data-contract-id='"+row.contract_id+"'>تکمیل</button> ";
      }
      actions+="<button type='button' data-obligation-select-contract='"+row.contract_id+"'>پرونده</button>";
      const stateClass=row.due_state==="overdue"?"danger":row.due_state==="due_today"?"warning":"";
      return "<tr><td>"+escapeHtml(row.contract_number)+"</td><td>"+escapeHtml(row.title)+"</td><td>"+escapeHtml(obligationTypeLabels[row.obligation_type]||row.obligation_type)+"</td><td>"+escapeHtml(row.responsible_person||"—")+"</td><td>"+escapeHtml(row.due_date)+"</td><td>"+escapeHtml(row.reminder_date||"—")+"</td><td><strong class='"+stateClass+"'>"+escapeHtml(obligationDueLabels[row.due_state]||row.due_state)+"</strong></td><td>"+escapeHtml(obligationStatusLabels[row.status]||row.status)+"</td><td>"+actions+"</td></tr>";
    }).join(""):"<tr><td colspan='9'>تعهدی با این فیلترها یافت نشد.</td></tr>";
  }catch(err){
    $("#contract-obligations-table").innerHTML="<tr><td colspan='9'>"+escapeHtml(err.message)+"</td></tr>";
    toast(err.message);
  }
}

const contractExpiryLabels={expired:"منقضی‌شده",ends_today:"پایان امروز",ending_soon:"نزدیک به پایان"};
async function loadContractExpiryWatch(){
  const company=($("#contract-form [name=company_id]")?.value||"company-demo").trim();
  const aheadValue=Number($("#contract-expiry-days-ahead")?.value||90);
  const expiredValue=Number($("#contract-expiry-expired-days")?.value||30);
  if(!Number.isInteger(aheadValue)||aheadValue<0||aheadValue>730||!Number.isInteger(expiredValue)||expiredValue<0||expiredValue>730){
    toast("بازه نمایش پایان قرارداد باید بین صفر تا ۷۳۰ روز باشد");
    return;
  }
  const params=new URLSearchParams({company_id:company,days_ahead:String(aheadValue),expired_days:String(expiredValue)});
  try{
    const rows=await request("/api/contracts/expiry-watch?"+params.toString());
    $("#contract-expiry-watch-table").innerHTML=rows.length?rows.map(row=>{
      const renewal=row.has_open_renewal_obligation
        ?"دارای "+row.open_renewal_obligation_count+" تعهد تمدید باز"
        :"نیازمند بررسی تمدید";
      const stateClass=row.expiry_state==="expired"?"danger":row.expiry_state==="ends_today"?"warning":"";
      const renewalAction=row.renewal_action_required
        ?"<button type='button' data-expiry-renewal='"+row.id+"' data-expiry-number='"+escapeHtml(row.contract_number)+"' data-expiry-date='"+escapeHtml(row.end_date)+"'>ثبت پیگیری تمدید</button>"
        :"<span class='muted'>پیگیری تمدید باز ثبت شده</span>";
      return "<tr><td>"+escapeHtml(row.contract_number)+"</td><td>"+escapeHtml(row.title)+"</td><td>"+escapeHtml(row.counterparty_name||"—")+"</td><td>"+escapeHtml(row.end_date)+"</td><td>"+row.days_to_end+"</td><td><strong class='"+stateClass+"'>"+escapeHtml(contractExpiryLabels[row.expiry_state]||row.expiry_state)+"</strong></td><td>"+escapeHtml(renewal)+"</td><td>"+renewalAction+"</td></tr>";
    }).join(""):"<tr><td colspan='8'>در بازه انتخابی قرارداد تأییدشده‌ای نزدیک به پایان یا منقضی‌شده وجود ندارد.</td></tr>";
  }catch(err){
    $("#contract-expiry-watch-table").innerHTML="<tr><td colspan='8'>"+escapeHtml(err.message)+"</td></tr>";
    toast(err.message);
  }
}
async function loadSelectedContractObligations(){
  if(!selectedObligationContract)return;
  const company=selectedObligationContract.companyId;
  const contractId=selectedObligationContract.contractId;
  try{
    const rows=await request("/api/contracts/"+contractId+"/obligations?company_id="+encodeURIComponent(company));
    window.contractObligationRows=rows;
    $("#contract-obligation-selected-table").innerHTML=rows.length?rows.map(row=>"<tr><td>"+escapeHtml(row.title)+"</td><td>"+escapeHtml(obligationTypeLabels[row.obligation_type]||row.obligation_type)+"</td><td>"+escapeHtml(row.responsible_person||"—")+"</td><td>"+escapeHtml(row.due_date)+"</td><td>"+escapeHtml(row.reminder_date||"—")+"</td><td>"+escapeHtml(obligationStatusLabels[row.status]||row.status)+"</td><td>"+escapeHtml(row.resolution_note||row.description||"—")+(["open","in_progress"].includes(row.status)?" <button type='button' data-obligation-edit='"+row.id+"'>ویرایش</button>":"")+"</td></tr>").join(""):"<tr><td colspan='7'>برای این قرارداد تعهدی ثبت نشده است.</td></tr>";
  }catch(err){
    $("#contract-obligation-selected-table").innerHTML="<tr><td colspan='7'>"+escapeHtml(err.message)+"</td></tr>";
    toast(err.message);
  }
}
async function selectObligationContract(contractId){
  const company=($("#contract-form [name=company_id]")?.value||"company-demo").trim();
  const contracts=await requestAllContracts(company);
  const selected=contracts.find(row=>row.id===Number(contractId));
  if(!selected){toast("قرارداد انتخاب‌شده در شرکت جاری یافت نشد");return}
  selectedObligationContract={companyId:company,contractId:Number(contractId)};
  $("#contract-obligation-form [name=company_id]").value=company;
  $("#contract-obligation-form [name=contract_id]").value=String(contractId);
  $("#contract-obligation-selected-label").textContent=selected.contract_number+" · "+selected.title;
  $("#contract-obligation-selected-panel").classList.remove("hidden");
  await loadSelectedContractObligations();
  $("#contract-obligation-selected-panel").scrollIntoView({behavior:"smooth",block:"start"});
}
$("#refresh-contract-obligations").addEventListener("click",loadContractObligationRegister);

$("#refresh-contract-expiry-watch").addEventListener("click",loadContractExpiryWatch);
$("#contract-expiry-days-ahead").addEventListener("change",loadContractExpiryWatch);
$("#contract-expiry-expired-days").addEventListener("change",loadContractExpiryWatch);
$("#contract-expiry-watch-table").addEventListener("click",async e=>{
  const button=e.target.closest("[data-expiry-renewal]");
  if(!button)return;
  try{
    await selectObligationContract(Number(button.dataset.expiryRenewal));
    const form=$("#contract-obligation-form");
    form.elements.title.value="پیگیری تمدید قرارداد "+button.dataset.expiryNumber;
    form.elements.obligation_type.value="renewal";
    form.elements.due_date.value=button.dataset.expiryDate;
    form.elements.reminder_date.value="";
    const [year,month,day]=button.dataset.expiryDate.split("-").map(Number);
    const endDate=new Date(year,month-1,day);
    const today=new Date();
    today.setHours(0,0,0,0);
    if(endDate>=today){
      let reminder=new Date(year,month-1,day-30);
      if(reminder<today)reminder=today;
      form.elements.reminder_date.value=[reminder.getFullYear(),String(reminder.getMonth()+1).padStart(2,"0"),String(reminder.getDate()).padStart(2,"0")].join("-");
    }
    $("#contract-obligation-result").textContent="تعهد تمدید برای قرارداد "+button.dataset.expiryNumber+" آماده ثبت است؛ مسئول و تاریخ‌ها را بررسی کنید.";
    form.scrollIntoView({behavior:"smooth",block:"start"});
  }catch(err){toast(err.message)}
});
$("#contract-obligation-status").addEventListener("change",loadContractObligationRegister);
$("#contract-obligation-overdue-only").addEventListener("change",loadContractObligationRegister);
$("#contract-obligation-reminder-due-only").addEventListener("change",loadContractObligationRegister);
$("#contract-obligation-search").addEventListener("change",loadContractObligationRegister);
$("#contract-form [name=company_id]").addEventListener("change",async()=>{
  selectedObligationContract=null;
  contractProcurementTraceRequest++;
  $("#contract-procurement-trace-panel").classList.add("hidden");
  $("#contract-obligation-selected-panel").classList.add("hidden");
  await loadContracts();
  await loadContractObligationRegister();
  await loadContractExpiryWatch();
});
function closeContractObligationEditor(){
  $("#contract-obligation-edit-panel").classList.add("hidden");
  $("#contract-obligation-edit-form").reset();
}
$("#contract-obligation-selected-table").addEventListener("click",event=>{
  const button=event.target.closest("[data-obligation-edit]");
  if(!button)return;
  const row=(window.contractObligationRows||[]).find(item=>Number(item.id)===Number(button.dataset.obligationEdit));
  if(!row){toast("تعهد انتخاب‌شده در فهرست جاری یافت نشد");return;}
  const form=$("#contract-obligation-edit-form");
  for(const key of ["title","obligation_type","description","responsible_person","due_date","reminder_date"])form.elements[key].value=row[key]??"";
  form.elements.company_id.value=selectedObligationContract?.companyId||"";
  form.elements.obligation_id.value=String(row.id);
  $("#contract-obligation-edit-panel").classList.remove("hidden");
  $("#contract-obligation-edit-panel").scrollIntoView({behavior:"smooth",block:"nearest"});
});
$("#contract-obligation-edit-form").addEventListener("submit",async event=>{
  event.preventDefault();
  if(!selectedObligationContract)return;
  const form=event.currentTarget,data=formData(form),id=Number(data.obligation_id);
  try{
    await request("/api/contracts/"+selectedObligationContract.contractId+"/obligations/"+id+"?company_id="+encodeURIComponent(data.company_id),{
      method:"PATCH",
      body:JSON.stringify({
        title:data.title,obligation_type:data.obligation_type,description:data.description,
        responsible_person:data.responsible_person,due_date:data.due_date,
        reminder_date:data.reminder_date||null
      })
    });
    closeContractObligationEditor();
    await loadSelectedContractObligations();
    await loadContractObligationRegister();
    toast("تعهد با موفقیت ویرایش شد");
  }catch(error){toast(error.message)}
});
$("#contract-obligation-edit-cancel").addEventListener("click",closeContractObligationEditor);
$("#close-contract-obligation-selected").addEventListener("click",()=>{
  selectedObligationContract=null;
  $("#contract-obligation-selected-panel").classList.add("hidden");
});
$("#contract-obligation-form").addEventListener("submit",async e=>{
  e.preventDefault();
  if(!selectedObligationContract)return;
  const data=formData(e.currentTarget);
  const contractId=Number(data.contract_id);
  try{
    const row=await request("/api/contracts/"+contractId+"/obligations?company_id="+encodeURIComponent(data.company_id),{
      method:"POST",body:JSON.stringify({
        title:data.title,obligation_type:data.obligation_type,description:data.description,
        responsible_person:data.responsible_person,due_date:data.due_date,reminder_date:data.reminder_date||null
      })
    });
    $("#contract-obligation-result").textContent="تعهد «"+row.title+"» برای قرارداد ثبت شد.";
    e.currentTarget.reset();
    e.currentTarget.elements.company_id.value=data.company_id;
    e.currentTarget.elements.contract_id.value=String(contractId);
    await loadSelectedContractObligations();
    await loadContractObligationRegister();
    await loadContractExpiryWatch();
    toast("تعهد و سررسید ثبت شد");
  }catch(err){$("#contract-obligation-result").textContent=err.message;toast(err.message)}
});
$("#contract-obligations-table").addEventListener("click",async e=>{
  const select=e.target.closest("[data-obligation-select-contract]");
  if(select){
    try{await selectObligationContract(Number(select.dataset.obligationSelectContract))}
    catch(err){toast(err.message)}
    return;
  }
  const action=e.target.closest("[data-obligation-transition]");
  if(!action)return;
  const target=action.dataset.obligationTransition;
  let resolutionNote="";
  if(target==="completed"){
    resolutionNote=window.prompt("شرح انجام تعهد و مستند دریافت‌شده را وارد کنید:")||"";
    if(!resolutionNote.trim())return;
  }
  const company=($("#contract-form [name=company_id]")?.value||"company-demo").trim();
  const contractId=Number(action.dataset.contractId);
  const obligationId=Number(action.dataset.obligationId);
  try{
    await request("/api/contracts/"+contractId+"/obligations/"+obligationId+"/transition?company_id="+encodeURIComponent(company)+"&target="+target,{
      method:"POST",body:JSON.stringify({resolution_note:resolutionNote})
    });
    await loadContractObligationRegister();
    if(selectedObligationContract&&selectedObligationContract.contractId===contractId)await loadSelectedContractObligations();
    await loadContractExpiryWatch();
    toast(target==="completed"?"تعهد تکمیل و نتیجه ثبت شد":"پیگیری تعهد آغاز شد");
  }catch(err){toast(err.message)}
});
async function loadContractVersions(){
  const company=($("#contract-version-form [name=company_id]")?.value||"company-demo").trim();
  const contractId=Number($("#contract-version-form [name=contract_id]")?.value||0);
  if(!company||!contractId)return;
  try{
    const rows=await request(`/api/contracts/${contractId}/versions?company_id=${encodeURIComponent(company)}`);
    $("#contract-versions-table").innerHTML=rows.length?rows.map(v=>`<tr><td>${v.version_number}</td><td>${escapeHtml(v.title_snapshot)}</td><td>${escapeHtml(v.created_by)}</td><td>${escapeHtml(v.created_at)}</td></tr>`).join(""):'<tr><td colspan="4">نسخه‌ای برای این قرارداد ثبت نشده است.</td></tr>';
  }catch(e){$("#contract-versions-table").innerHTML=`<tr><td colspan="4">${escapeHtml(e.message)}</td></tr>`;toast(e.message)}
}
$("#refresh-contract-versions").addEventListener("click",loadContractVersions);
$("#close-contract-procurement-trace").addEventListener("click",()=>{
  contractProcurementTraceRequest++;
  $("#contract-procurement-trace-panel").classList.add("hidden");
});
$("#contracts-search").addEventListener("change",loadContracts);
$("#contracts-status-filter").addEventListener("change",loadContracts);
$("#contracts-type-filter").addEventListener("change",loadContracts);
$("#close-contract-amendment-panel").addEventListener("click",()=>$("#contract-amendment-panel").classList.add("hidden"));
$("#refresh-contract-amendments").addEventListener("click",()=>{
  const form=$("#contract-amendment-form");
  if(form.elements.parent_contract_id.value)loadContractAmendments(
    Number(form.elements.parent_contract_id.value),form.elements.company_id.value
  );
});
$("#contract-amendments-table").addEventListener("click",async e=>{
  const viewButton=e.target.closest("[data-amendment-view]");
  if(viewButton){
    const form=$("#contract-amendment-form");
    const companyId=form.elements.company_id.value;
    const childId=Number(viewButton.dataset.amendmentView);
    try{
      const item=await request("/api/contracts/"+childId+"/amendment?company_id="+encodeURIComponent(companyId));
      $("#contract-amendment-diff").innerHTML=
        "<h3>"+escapeHtml(item.amendment_contract_number)+" — "+escapeHtml(item.amendment_title)+"</h3>"+
        "<p><strong>نسخه مبنا:</strong> "+escapeHtml(item.parent_version_number)+
        " | <strong>اثر انگشت نسخه مادر:</strong> <code>"+escapeHtml(item.parent_version_sha256)+"</code></p>"+
        "<h4>متن قبل از تغییر</h4><pre class='diff-text'>"+escapeHtml(item.before_text)+"</pre>"+
        "<h4>متن پیشنهادی / بعد از تغییر</h4><pre class='diff-text'>"+escapeHtml(item.after_text)+"</pre>";
      $("#contract-amendment-diff").classList.remove("hidden");
      $("#contract-amendment-diff").scrollIntoView({behavior:"smooth",block:"nearest"});
    }catch(err){toast(err.message)}
    return;
  }
  const button=e.target.closest("[data-amendment-open-child]");
  if(!button)return;
  try{await openAmendmentChildContract(Number(button.dataset.amendmentOpenChild))}
  catch(err){toast(err.message)}
});
$("#contract-amendment-template").addEventListener("change",()=>{
  const template=amendmentTemplateRows.find(row=>Number(row.id)===Number($("#contract-amendment-template").value));
  if(template&&typeof template.published_body==="string"&&template.published_body.trim()){
    $("#contract-amendment-form [name=after_text]").value=template.published_body;
    $("#contract-amendment-result").textContent=
      "متن نسخه منتشرشده "+template.published_version+" الگو در متن پیشنهادی بارگذاری شد؛ تغییرات نهایی را اعمال و بازبینی کنید.";
  }
});
$("#contract-amendment-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const data=formData(e.currentTarget);
  const companyId=String(data.company_id||"").trim();
  const parentId=Number(data.parent_contract_id);
  const amountText=String(data.amount_minor??"").trim();
  if(amountText&&!/^\d+$/.test(amountText))throw new Error("مبلغ اصلاحیه باید عدد صحیح و نامنفی باشد.");
  const normalizedAmount=amountText.replace(/^0+(?=\d)/,"");
  const maxAmountMinor="9223372036854775807";
  if(normalizedAmount.length>maxAmountMinor.length||(normalizedAmount.length===maxAmountMinor.length&&normalizedAmount>maxAmountMinor))throw new Error("مبلغ اصلاحیه از سقف قابل ذخیره‌سازی بیشتر است.");
  const payload={
    template_id:Number(data.template_id),
    contract_number:data.contract_number,
    title:data.title,
    amendment_type:data.amendment_type,
    reason:data.reason,
    change_summary:data.change_summary,
    before_text:data.before_text,
    after_text:data.after_text,
    amount_minor:normalizedAmount===""?null:normalizedAmount,
    currency:data.currency?.trim()?data.currency.trim().toUpperCase():null,
    start_date:data.start_date||null,
    end_date:data.end_date||null
  };
  try{
    const result=await request("/api/contracts/"+parentId+"/amendments?company_id="+encodeURIComponent(companyId),{
      method:"POST",body:JSON.stringify(payload)
    });
    $("#contract-amendment-result").textContent=
      "پرونده الحاقیه شماره "+result.amendment_number+" با شماره قرارداد "+result.amendment_contract_number+
      " ایجاد شد و به نسخه "+result.parent_version_number+" قرارداد مادر متصل است.";
    const childId=Number(result.amendment_contract_id);
    $("#contract-version-form [name=company_id]").value=companyId;
    $("#contract-version-form [name=contract_id]").value=String(childId);
    $("#contract-document-form [name=company_id]").value=companyId;
    $("#contract-document-form [name=contract_id]").value=String(childId);
    $("#contract-signature-form [name=company_id]").value=companyId;
    $("#contract-signature-form [name=contract_id]").value=String(childId);
    $("#contract-workflow-form [name=contract_id]").value=String(childId);
    await loadContractAmendments(parentId,companyId);
    await loadContracts();
    toast("پرونده الحاقیه ایجاد شد؛ گردش تأیید، اسناد و شواهد امضای آن مستقل است.");
    await openAmendmentChildContract(childId);
  }catch(err){
    $("#contract-amendment-result").textContent=err.message;
    toast(err.message);
  }
});
$("#contracts-table").addEventListener("click",async e=>{
  const procurementButton=e.target.closest("[data-contract-procurement]");
  if(procurementButton){
    try{await loadContractProcurementTrace(Number(procurementButton.dataset.contractProcurement))}
    catch(err){toast(err.message)}
    return;
  }
  const amendmentButton=e.target.closest("[data-contract-amendments]");
  if(amendmentButton){
    const parent=contractRows.find(row=>Number(row.id)===Number(amendmentButton.dataset.contractAmendments));
    if(!parent){toast("قرارداد مادر در فهرست فعلی موجود نیست");return}
    try{await openContractAmendmentWorkbench(parent)}catch(err){toast(err.message)}
    return;
  }
  const obligationButton=e.target.closest("[data-contract-obligations]");
  if(obligationButton){
    try{await selectObligationContract(Number(obligationButton.dataset.contractObligations))}
    catch(err){toast(err.message)}
    return;
  }
  const button=e.target.closest("[data-contract-versions]");
  if(!button)return;
  const companyId=($("#contract-form [name=company_id]")?.value||"company-demo").trim();
  $("#contract-version-form [name=company_id]").value=companyId;
  $("#contract-version-form [name=contract_id]").value=button.dataset.contractVersions;
  $("#contract-document-form [name=company_id]").value=companyId;
  $("#contract-document-form [name=contract_id]").value=button.dataset.contractVersions;
  await loadContractVersions();
  await loadContractDocuments();
  $("#contract-version-form").scrollIntoView({behavior:"smooth",block:"start"});
});
const CONTRACT_VERSION_PENDING_KEY="holdingSmart.contractVersion.pending.v1";
let pendingContractVersionFallback=null;
async function contractVersionIdempotencyKey(companyId,contractId,payload){
  const fingerprintInput=JSON.stringify({company_id:companyId,contract_id:Number(contractId),payload});
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(fingerprintInput));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(CONTRACT_VERSION_PENDING_KEY)||"null")}catch{}
  if(!pending)pending=pendingContractVersionFallback;
  if(!pending||pending.fingerprint!==fingerprint){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"contract-version-ui-"+token};
    pendingContractVersionFallback=pending;
    try{sessionStorage.setItem(CONTRACT_VERSION_PENDING_KEY,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearContractVersionIdempotencyKey(){
  pendingContractVersionFallback=null;
  try{sessionStorage.removeItem(CONTRACT_VERSION_PENDING_KEY)}catch{}
}
$("#contract-version-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const data=formData(form);
  const contractId=Number(data.contract_id);
  const payload={title:data.title,body:data.body,created_by:data.created_by||"dashboard"};
  try{
    const idempotencyKey=await contractVersionIdempotencyKey(data.company_id,contractId,payload);
    const version=await request(`/api/contracts/${contractId}/versions?company_id=${encodeURIComponent(data.company_id)}`,{
      method:"POST",
      headers:{"Idempotency-Key":idempotencyKey},
      body:JSON.stringify(payload)
    });
    clearContractVersionIdempotencyKey();
    $("#contract-workflow-form [name=contract_id]").value=String(contractId);
    $("#contract-workflow-result").textContent=`نسخه ${version.version_number} ثبت شد؛ تأییدهای قبلی باطل شدند. اکنون نسخه جدید را برای بررسی ارسال کنید.`;
    toast("نسخه جدید قرارداد ثبت شد.");
    await loadContracts();
    await loadContractVersions();
  }catch(err){$("#contract-workflow-result").textContent=err.message;toast(err.message)}
  finally{if(submit)submit.disabled=false}
});
async function loadSuppliers(){const company=($("#supplier-form [name=company_id]")?.value||"company-demo").trim();try{const rows=await requestAllCommercial("/api/commercial/suppliers",company);$("#suppliers-list").innerHTML=rows.length?rows.map(x=>`<div class="list-item"><strong>${escapeHtml(x.name)}</strong><span>${escapeHtml(x.supplier_code)} · ${escapeHtml(x.status)}</span></div>`).join(""):"<p class='muted'>تأمین‌کننده‌ای ثبت نشده است.</p>"}catch(e){toast(e.message)}}async function loadMetrics(){
  const company=(activeCompanyId||$("#contract-form [name=company_id]")?.value||"company-demo").trim();
  try{
    const [contracts,suppliers,rfqs,orders]=await Promise.all([
      requestAllContracts(company),
      requestAllCommercial("/api/commercial/suppliers",company),
      requestAllCommercial("/api/commercial/rfqs",company),
      requestAllCommercial("/api/commercial/purchase-orders",company)
    ]);
    $("#metric-contracts").textContent=contracts.length.toLocaleString("fa-IR");
    $("#metric-suppliers").textContent=suppliers.length.toLocaleString("fa-IR");
    $("#metric-rfqs").textContent=rfqs.filter(r=>r.status==="open").length.toLocaleString("fa-IR");
    $("#metric-orders").textContent=orders.filter(o=>["draft","issued"].includes(o.status)).length.toLocaleString("fa-IR");
  }catch(e){toast(e.message)}
}function escapeHtml(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}$("#contract-form").addEventListener("submit",async e=>{
  e.preventDefault();
  try{
    await request("/api/contracts",{method:"POST",body:JSON.stringify(contractPayload(formData(e.currentTarget)))});
    toast("پرونده قرارداد ثبت شد");
    e.currentTarget.reset();e.currentTarget.company_id.value="company-demo";
    await loadContracts();
  }catch(err){toast(err.message)}
});$("#refresh-contracts").addEventListener("click",loadContracts);let contractTemplateRows=[];
let selectedContractTemplate=null;
const templateStatusLabels={DRAFT:"پیش‌نویس",REVIEW:"در انتظار تأیید مدیر",APPROVED:"تأیید شده و آماده انتشار",PUBLISHED:"منتشرشده",RETIRED:"خارج از چرخه فعال"};
const templateScopeLabels={company:"شرکتی",personal:"شخصی"};
async function loadTemplates(){
  const company=($("#template-contract-form [name=company_id]")?.value||$("#template-form [name=company_id]")?.value||"company-demo").trim();
  try{
    const rows=await requestAllTemplates(company);
    contractTemplateRows=rows;
    const filter=$("#template-category-filter");
    const previous=filter?.value||"";
    const categories=[...new Set(rows.map(x=>x.category||"عمومی"))].sort((a,b)=>a.localeCompare(b,"fa"));
    if(filter){
      filter.innerHTML='<option value="">همه دسته‌ها</option>'+categories.map(category=>"<option value='"+escapeHtml(category)+"'>"+escapeHtml(category)+"</option>").join("");
      if(categories.includes(previous))filter.value=previous;
    }
    const selected=filter?.value||"";
    const visibleRows=selected?rows.filter(x=>(x.category||"عمومی")===selected):rows;
    $("#templates-list").innerHTML=visibleRows.length?visibleRows.map(x=>{
      const status=x.current_version_status||"DRAFT";
      const publication=x.published_version?"منتشرشده: نسخه "+x.published_version:"هنوز منتشر نشده";
      return "<div class='list-item'><div><strong>"+escapeHtml(x.name)+"</strong><span>"+escapeHtml(x.category||"عمومی")+" · "+escapeHtml(x.code)+" · "+escapeHtml(templateScopeLabels[x.scope]||"شرکتی")+" · "+escapeHtml(templateStatusLabels[status]||status)+" · "+escapeHtml(publication)+"</span></div><button type='button' data-template-manage='"+x.id+"'>مدیریت</button></div>";
    }).join(""):"<p class='muted'>در این دسته‌بندی الگویی ثبت نشده است.</p>";
    const published=rows.filter(x=>x.published_version!==null&&x.published_version!==undefined);
    $("#template-choice").innerHTML=published.length?'<option value="">انتخاب الگوی منتشرشده</option>'+published.map(x=>"<option value='"+x.id+"'>"+escapeHtml(x.published_category||x.category||"عمومی")+" — "+escapeHtml(x.published_name||x.name)+" — "+escapeHtml(x.code)+" (نسخه "+x.published_version+")</option>").join(""):'<option value="">برای این شرکت الگوی منتشرشده‌ای موجود نیست</option>';
    const requestChoice=$("#request-conversion-template");
    if(requestChoice){
      requestChoice.innerHTML=published.length?'<option value="">انتخاب الگوی منتشرشده</option>'+published.map(x=>"<option value='"+x.id+"'>"+escapeHtml(x.published_category||x.category||"عمومی")+" — "+escapeHtml(x.published_name||x.name)+" — "+escapeHtml(x.code)+" (نسخه "+x.published_version+")</option>").join(""):'<option value="">برای این شرکت الگوی منتشرشده‌ای موجود نیست</option>';
    }
    if(selectedContractTemplate){
      selectedContractTemplate=rows.find(x=>x.id===selectedContractTemplate.id)||null;
      if(selectedContractTemplate)renderTemplateGovernance(selectedContractTemplate);
      else $("#template-governance-panel").classList.add("hidden");
    }
  }catch(err){toast(err.message)}
}
function renderTemplateGovernance(row){
  selectedContractTemplate=row;
  const status=row.current_version_status||"DRAFT";
  $("#template-governance-panel").classList.remove("hidden");
  $("#template-governance-title").textContent=row.name+" · "+row.code;
  $("#template-governance-status").textContent="قلمرو: "+(templateScopeLabels[row.scope]||"شرکتی")+" · نسخه جاری: "+row.current_version+" · وضعیت: "+(templateStatusLabels[status]||status)+" · نسخه منتشرشده: "+(row.published_version||"ندارد");
  const visibility={
    submit:row.scope==="company"&&status==="DRAFT",
    approve:row.scope==="company"&&status==="REVIEW",
    publish:(row.scope==="company"&&status==="APPROVED")||(row.scope==="personal"&&status==="DRAFT"),
    revise:status==="PUBLISHED",
    history:true,
    retire:row.active===1
  };
  $$("#template-governance-actions [data-template-action]").forEach(button=>{
    button.hidden=!visibility[button.dataset.templateAction];
  });
  $("#template-revision-form").classList.add("hidden");
  $("#template-version-history").classList.add("hidden");
}
$("#templates-list").addEventListener("click",e=>{
  const button=e.target.closest("[data-template-manage]");
  if(!button)return;
  const row=contractTemplateRows.find(x=>x.id===Number(button.dataset.templateManage));
  if(!row)return;
  renderTemplateGovernance(row);
  $("#template-governance-panel").scrollIntoView({behavior:"smooth",block:"start"});
});
$("#close-template-governance").addEventListener("click",()=>{
  $("#template-governance-panel").classList.add("hidden");
  selectedContractTemplate=null;
});
$("#template-governance-actions").addEventListener("click",async e=>{
  const button=e.target.closest("[data-template-action]");
  if(!button||!selectedContractTemplate)return;
  const action=button.dataset.templateAction;
  const row=selectedContractTemplate;
  const company=($("#template-form [name=company_id]")?.value||"").trim();
  if(action==="revise"){
    const form=$("#template-revision-form");
    form.elements.name.value=row.name;
    form.elements.category.value=row.category||"عمومی";
    form.elements.body.value=row.body;
    form.classList.remove("hidden");
    form.scrollIntoView({behavior:"smooth",block:"start"});
    return;
  }
  if(action==="history"){
    try{
      const history=await request("/api/templates/"+row.id+"/versions?company_id="+encodeURIComponent(company));
      $("#template-version-history-body").innerHTML=history.length?history.map(v=>"<tr><td>"+v.version_number+"</td><td>"+escapeHtml(v.name_snapshot)+"</td><td>"+escapeHtml(v.category_snapshot)+"</td><td>"+escapeHtml(templateStatusLabels[v.status]||v.status)+"</td><td>"+escapeHtml(v.created_by||"—")+"</td><td>"+escapeHtml(v.approved_by||"—")+"</td><td>"+escapeHtml(v.published_by||"—")+"</td></tr>").join(""):"<tr><td colspan='7'>نسخه‌ای ثبت نشده است.</td></tr>";
      $("#template-version-history").classList.remove("hidden");
    }catch(err){toast(err.message)}
    return;
  }
  try{
    const result=await request("/api/templates/"+row.id+"/"+action+"?company_id="+encodeURIComponent(company),{method:"POST"});
    $("#template-governance-status").textContent="عملیات انجام شد. وضعیت نسخه جاری: "+(templateStatusLabels[result.current_version_status]||result.current_version_status||result.status||"به‌روزرسانی شد");
    toast(action==="submit"?"نسخه برای بررسی ارسال شد":action==="approve"?"نسخه الگو تأیید شد":action==="publish"?"نسخه الگو منتشر شد":"الگو از چرخه فعال خارج شد");
    await loadTemplates();
  }catch(err){toast(err.message)}
});
$("#template-revision-form").addEventListener("submit",async e=>{
  e.preventDefault();
  if(!selectedContractTemplate)return;
  const data=formData(e.currentTarget);
  const company=($("#template-form [name=company_id]")?.value||"").trim();
  try{
    const version=await request("/api/templates/"+selectedContractTemplate.id+"/revisions?company_id="+encodeURIComponent(company),{method:"POST",body:JSON.stringify(data)});
    $("#template-governance-status").textContent="نسخه پیش‌نویس "+version.version_number+" ایجاد شد. نسخه منتشرشده قبلی تا انتشار نسخه جدید بدون تغییر باقی می‌ماند.";
    e.currentTarget.classList.add("hidden");
    await loadTemplates();
    toast("نسخه جدید الگو ثبت شد");
  }catch(err){toast(err.message)}
});
$("#template-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const data=formData(e.currentTarget);
  try{
    const result=await request("/api/templates",{method:"POST",body:JSON.stringify(data)});
    $("#template-result").textContent="الگو با شناسه "+result.id+" و نسخه ۱ (پیش‌نویس) ثبت شد.";
    $("#template-contract-form [name=company_id]").value=data.company_id;
    $("#template-form [name=company_id]").value=data.company_id;
    await loadTemplates();
    toast("نسخه اول الگوی قرارداد ثبت شد");
  }catch(err){toast(err.message)}
});
$("#refresh-templates").addEventListener("click",loadTemplates);
$("#template-category-filter").addEventListener("change",loadTemplates);
$("#template-form [name=company_id]").addEventListener("change",loadTemplates);
$("#template-contract-form [name=company_id]").addEventListener("change",loadTemplates);
$("#template-contract-form").addEventListener("submit",async e=>{
  e.preventDefault();const data=formData(e.currentTarget);const templateId=Number(data.template_id);
  try{
    const result=await request(`/api/templates/${templateId}/contracts`,{method:"POST",body:JSON.stringify(contractPayload(data))});
    $("#template-result").textContent="پرونده قرارداد از الگو ایجاد شد؛ شناسه: "+result.id;
    toast("قرارداد از الگو ثبت شد");navigate("contracts");$("#contract-form [name=company_id]").value=data.company_id;loadContracts();
  }catch(err){toast(err.message)}
});
const CONTRACT_WORKFLOW_PENDING_KEYS="holdingSmart.contractWorkflow.pending.v1";
let contractWorkflowPendingFallback={};
async function contractWorkflowIdempotencyKey(scope,payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending={};
  try{pending=JSON.parse(sessionStorage.getItem(CONTRACT_WORKFLOW_PENDING_KEYS)||"{}")}catch{}
  if(!pending||typeof pending!=="object"||Array.isArray(pending))pending=contractWorkflowPendingFallback;
  if(!pending[scope]||pending[scope].fingerprint!==fingerprint){
    const bytes=new Uint8Array(24);
    crypto.getRandomValues(bytes);
    const token=Array.from(bytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending[scope]={fingerprint,key:"contract-workflow-ui-"+token};
    contractWorkflowPendingFallback=pending;
    try{sessionStorage.setItem(CONTRACT_WORKFLOW_PENDING_KEYS,JSON.stringify(pending))}catch{}
  }
  return pending[scope].key;
}
function clearContractWorkflowIdempotencyKey(scope){
  let pending={};
  try{pending=JSON.parse(sessionStorage.getItem(CONTRACT_WORKFLOW_PENDING_KEYS)||"{}")}catch{}
  if(!pending||typeof pending!=="object"||Array.isArray(pending))pending=contractWorkflowPendingFallback;
  delete pending[scope];
  contractWorkflowPendingFallback=pending;
  try{sessionStorage.setItem(CONTRACT_WORKFLOW_PENDING_KEYS,JSON.stringify(pending))}catch{}
}
$("#contract-workflow-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const data=formData(form);
  const id=Number(data.contract_id);
  let result;
  const companyId=$("#contract-form [name=company_id]")?.value||"company-demo";
  const companyQuery="?company_id="+encodeURIComponent(companyId);
  let pendingWorkflowScope=null;
  try{
    if(data.action==="submit"){
      pendingWorkflowScope="submit:"+companyId+":"+id;
      const scope=pendingWorkflowScope;
      const key=await contractWorkflowIdempotencyKey(scope,{
        company_id:companyId,contract_id:id,action:"submit"
      });
      result=await request(`/api/contracts/${id}/submit${companyQuery}`,{
        method:"POST",headers:{"Idempotency-Key":key}
      });
      clearContractWorkflowIdempotencyKey(scope);
      $("#contract-workflow-result").textContent="قرارداد برای بررسی ارسال شد.";
    }else if(data.action==="archive"){
      const readiness=await fetchContractArchiveReadiness(id,companyId);
      pendingWorkflowScope="archive:"+companyId+":"+id;
      const scope=pendingWorkflowScope;
      const key=await contractWorkflowIdempotencyKey(scope,{
        company_id:companyId,contract_id:id,action:"archive",
        current_version:Number(readiness.current_version),
        approved_version:readiness.approved_version==null?null:Number(readiness.approved_version)
      });
      const alreadyArchived=readiness.blockers?.some(item=>item.code==="already_archived");
      if(!readiness.ready&&!alreadyArchived){
        throw new Error("بایگانی انجام نشد: "+readiness.blockers.map(item=>item.message).join("؛ "));
      }
      result=await request(`/api/contracts/${id}/transition?target=archived&company_id=${encodeURIComponent(companyId)}`,{
        method:"POST",headers:{"Idempotency-Key":key}
      });
      clearContractWorkflowIdempotencyKey(scope);
      $("#contract-workflow-result").textContent="قرارداد بایگانی شد.";
      await loadContractArchiveReadiness();
    }else{
      const decision=data.action==="reject"?"rejected":"approved";
      const comment=data.comment||"";
      pendingWorkflowScope="approval:"+companyId+":"+id+":"+data.stage;
      const scope=pendingWorkflowScope;
      const payload={
        company_id:companyId,contract_id:id,stage:data.stage,
        approver_id:data.approver_id||"local-approver",decision,comment
      };
      const key=await contractWorkflowIdempotencyKey(scope,payload);
      result=await request(`/api/contracts/${id}/approvals${companyQuery}`,{
        method:"POST",
        headers:{"Idempotency-Key":key},
        body:JSON.stringify({
          stage:data.stage,approver_id:data.approver_id||"local-approver",
          decision,comment
        })
      });
      clearContractWorkflowIdempotencyKey(scope);
      $("#contract-workflow-result").textContent=result.status==="approved"?"همه مراحل تأیید شدند.":result.decision==="rejected"?"قرارداد رد شد؛ برای ارسال مجدد نسخه جدید بسازید.":"مرحله ثبت شد؛ مرحله بعد: "+(result.next_stage||"—");
    }
    toast("عملیات گردش قرارداد ثبت شد");loadContracts();loadContractExpiryWatch();
  }catch(err){
    if(err.status===409&&pendingWorkflowScope){
      clearContractWorkflowIdempotencyKey(pendingWorkflowScope);
    }
    $("#contract-workflow-result").textContent=err.message;
    toast(err.message);
  }
  finally{if(submit)submit.disabled=false}
});
const SUPPLIER_CREATE_PENDING_KEY="holdingSmart.supplierCreate.pending.v1";
let pendingSupplierCreateFallback=null;
async function supplierCreateIdempotencyKey(payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(SUPPLIER_CREATE_PENDING_KEY)||"null")}catch{}
  if(!pending)pending=pendingSupplierCreateFallback;
  if(!pending||pending.fingerprint!==fingerprint){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"supplier-create-ui-"+token};
    pendingSupplierCreateFallback=pending;
    try{sessionStorage.setItem(SUPPLIER_CREATE_PENDING_KEY,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearSupplierCreateIdempotencyKey(){
  pendingSupplierCreateFallback=null;
  try{sessionStorage.removeItem(SUPPLIER_CREATE_PENDING_KEY)}catch{}
}
$("#supplier-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  try{
    const payload=formData(form);
    const idempotencyKey=await supplierCreateIdempotencyKey(payload);
    await request("/api/commercial/suppliers",{
      method:"POST",
      headers:{"Idempotency-Key":idempotencyKey},
      body:JSON.stringify(payload)
    });
    clearSupplierCreateIdempotencyKey();
    toast("تأمین‌کننده ثبت شد");
    loadSuppliers();
    loadRfqSupplierOptions();
  }catch(err){toast(err.message)}
  finally{if(submit)submit.disabled=false}
});
$("#refresh-suppliers").addEventListener("click",loadSuppliers);
let quotationOptionsRequestId=0;
let quotationOptionsCompanyId="";
function resetQuotationSupplierOptions(message="ابتدا استعلام باز را انتخاب کنید."){
  const selector=$("#quotation-form [name=supplier_id]");
  if(selector){
    selector.innerHTML='<option value="">ابتدا استعلام را انتخاب کنید</option>';
    selector.value="";
    selector.disabled=true;
  }
  const status=$("#quotation-option-status");
  if(status)status.textContent=message;
}
async function loadQuotationInvitees(rfqId,company,requestId,selectedSupplierId=""){
  const selector=$("#quotation-form [name=supplier_id]");
  resetQuotationSupplierOptions("در حال دریافت فهرست دعوت‌شدگان است...");
  if(!rfqId||!company)return;
  try{
    const rows=await request(`/api/commercial/rfqs/${encodeURIComponent(rfqId)}/invitees?company_id=${encodeURIComponent(company)}`);
    if(requestId!==quotationOptionsRequestId||
       String($("#quotation-form [name=company_id]")?.value||"").trim()!==String(company)||
       Number($("#quotation-form [name=rfq_id]")?.value||0)!==Number(rfqId))return;
    if(!rows.length){
      resetQuotationSupplierOptions("برای این استعلام تأمین‌کننده دعوت‌شده‌ای ثبت نشده است.");
      return;
    }
    const available=rows.filter(row=>!row.quotation_status&&Number.isSafeInteger(Number(row.supplier_id))&&Number(row.supplier_id)>0);
    selector.innerHTML='<option value="">انتخاب تأمین‌کننده دعوت‌شده</option>'+rows.map(row=>{
      const id=Number(row.supplier_id);
      const submitted=Boolean(row.quotation_status);
      const inactive=row.supplier_status==="inactive"?" — غیرفعال (دعوت قبلی)":"";
      const quoted=submitted?" — پیشنهاد قبلاً ثبت شده":"";
      return `<option value="${id}" ${submitted?"disabled":""}>${escapeHtml(row.supplier_name)} — ${escapeHtml(row.supplier_code)}${inactive}${quoted}</option>`;
    }).join("");
    selector.disabled=available.length===0;
    if(selectedSupplierId&&available.some(row=>String(row.supplier_id)===String(selectedSupplierId)))selector.value=String(selectedSupplierId);
    $("#quotation-option-status").textContent=available.length
      ? "فقط تأمین‌کنندگان دعوت‌شده به این استعلام نمایش داده می‌شوند؛ پیشنهاد ثبت‌شده دوباره قابل انتخاب نیست."
      : "برای همه تأمین‌کنندگان دعوت‌شده قبلاً پیشنهاد ثبت شده است.";
  }catch(err){
    if(requestId===quotationOptionsRequestId){
      resetQuotationSupplierOptions(err.message);
      toast(err.message);
    }
  }
}
async function loadQuotationOptions(company=($("#quotation-form [name=company_id]")?.value||activeCompanyId||"company-demo").trim(),selectedRfqId=""){
  const requestId=++quotationOptionsRequestId;
  quotationOptionsCompanyId=String(company||"").trim();
  const rfqSelector=$("#quotation-form [name=rfq_id]");
  if(!company){
    rfqSelector.innerHTML='<option value="">شناسه شرکت معتبر نیست</option>';
    rfqSelector.disabled=true;
    resetQuotationSupplierOptions("ابتدا شرکت معتبر را انتخاب کنید.");
    return;
  }
  rfqSelector.disabled=true;
  rfqSelector.innerHTML='<option value="">در حال دریافت استعلام‌های باز...</option>';
  resetQuotationSupplierOptions("ابتدا یک استعلام باز را انتخاب کنید.");
  try{
    const rows=await requestAllCommercial("/api/commercial/rfqs",company);
    if(requestId!==quotationOptionsRequestId||
       String($("#quotation-form [name=company_id]")?.value||"").trim()!==String(company))return;
    const openRows=rows.filter(row=>row.status==="open");
    rfqSelector.innerHTML=openRows.length
      ? '<option value="">انتخاب استعلام باز</option>'+openRows.map(row=>`<option value="${Number(row.id)}">${escapeHtml(row.rfq_number)} — ${escapeHtml(row.title)}</option>`).join("")
      : '<option value="">استعلام بازی برای این شرکت وجود ندارد</option>';
    rfqSelector.disabled=openRows.length===0;
    const selected=openRows.find(row=>String(row.id)===String(selectedRfqId));
    if(selected){
      rfqSelector.value=String(selected.id);
      await loadQuotationInvitees(selected.id,company,requestId);
    }else{
      rfqSelector.value="";
      resetQuotationSupplierOptions("برای ثبت پیشنهاد، ابتدا یکی از استعلام‌های باز را انتخاب کنید.");
    }
  }catch(err){
    if(requestId===quotationOptionsRequestId){
      rfqSelector.innerHTML='<option value="">بارگذاری استعلام‌ها ناموفق بود</option>';
      rfqSelector.disabled=true;
      resetQuotationSupplierOptions(err.message);
      toast(err.message);
    }
  }
}

let rfqSupplierLoadToken=0;
let rfqSupplierCompanyId="";
let rfqSupplierOptionsRendered=false;
let rfqSelectedSupplierIds=new Set();
function selectedRfqSupplierIds(){
  const container=$("#rfq-supplier-options");
  if(container&&rfqSupplierOptionsRendered){
    rfqSelectedSupplierIds=new Set(
      Array.from(container.querySelectorAll('input[data-rfq-supplier]:checked'))
        .map(input=>String(Number(input.value)))
        .filter(id=>Number.isSafeInteger(Number(id))&&Number(id)>0)
    );
  }
  return Array.from(rfqSelectedSupplierIds).map(Number)
    .filter(id=>Number.isSafeInteger(id)&&id>0);
}
function updateRfqSupplierSummary(){
  const count=selectedRfqSupplierIds().length;
  const summary=$("#rfq-supplier-summary");
  if(summary)summary.textContent=count.toLocaleString("fa-IR")+" تأمین‌کننده انتخاب شده";
  const error=$("#rfq-supplier-error");
  if(error)error.textContent="";
}
async function loadRfqSupplierOptions(){
  const company=($("#rfq-form [name=company_id]")?.value||"").trim();
  const container=$("#rfq-supplier-options");
  if(!container)return;
  const requestToken=++rfqSupplierLoadToken;
  if(company!==rfqSupplierCompanyId){
    rfqSupplierCompanyId=company;
    rfqSelectedSupplierIds=new Set();
  }else{
    // Snapshot checked boxes before replacing the DOM with the loading state.
    selectedRfqSupplierIds();
  }
  const selectedIds=new Set(rfqSelectedSupplierIds);
  rfqSupplierOptionsRendered=false;
  const summary=$("#rfq-supplier-summary");
  const error=$("#rfq-supplier-error");
  if(error)error.textContent="";
  if(!company){
    container.innerHTML="<p class='muted'>شناسه شرکت را وارد کنید.</p>";
    if(summary)summary.textContent="۰ تأمین‌کننده انتخاب شده";
    return;
  }
  container.innerHTML="<p class='muted'>در حال بارگذاری فهرست تأمین‌کنندگان…</p>";
  try{
    const rows=await requestAllCommercial("/api/commercial/suppliers",company);
    if(requestToken!==rfqSupplierLoadToken||
       company!==($("#rfq-form [name=company_id]")?.value||"").trim())return;
    const activeSuppliers=rows.filter(s=>String(s.status||"").toLowerCase()==="active");
    const activeIds=new Set(activeSuppliers.map(s=>String(s.id)));
    rfqSelectedSupplierIds=new Set([...selectedIds].filter(id=>activeIds.has(id)));
    container.innerHTML=activeSuppliers.length?activeSuppliers.map(s=>{
      const details=[s.supplier_code?"کد: "+s.supplier_code:"",s.contact_name||""]
        .filter(Boolean).join(" · ");
      const checked=rfqSelectedSupplierIds.has(String(s.id))?" checked":"";
      return `<label class="rfq-supplier-option"><input type="checkbox" data-rfq-supplier value="${escapeHtml(s.id)}"${checked}><span><strong>${escapeHtml(s.name)}</strong><small>${escapeHtml(details||"تأمین‌کننده فعال")}</small></span></label>`;
    }).join(""):"<p class='muted'>برای این شرکت تأمین‌کننده فعالی ثبت نشده است.</p>";
    rfqSupplierOptionsRendered=true;
    updateRfqSupplierSummary();
  }catch(err){
    if(requestToken!==rfqSupplierLoadToken)return;
    container.innerHTML="<p class='muted'>فهرست تأمین‌کنندگان بارگذاری نشد.</p>";
    rfqSupplierOptionsRendered=false;
    if(summary)summary.textContent=rfqSelectedSupplierIds.size.toLocaleString("fa-IR")+" تأمین‌کننده انتخاب شده";
    if(error)error.textContent=err.message;
  }
}
$("#refresh-rfq-suppliers").addEventListener("click",loadRfqSupplierOptions);
$("#rfq-form [name=company_id]").addEventListener("change",()=>{loadRfqSupplierOptions();loadRfqContractOptions();loadRfqs()});
$("#rfq-supplier-options").addEventListener("change",e=>{
  if(e.target.matches("input[data-rfq-supplier]"))updateRfqSupplierSummary();
});
let rfqContractOptionsRequestId=0;
async function loadRfqContractOptions(){
  const company=($("#rfq-form [name=company_id]")?.value||"").trim();
  const selector=$("#rfq-form [name=contract_id]");
  if(!selector)return;
  const requestId=++rfqContractOptionsRequestId;
  if(!company){
    selector.innerHTML='<option value="">ابتدا شرکت را مشخص کنید</option>';
    selector.disabled=true;
    return;
  }
  const selectedValue=selector.value;
  selector.disabled=true;
  selector.innerHTML='<option value="">در حال بارگذاری قراردادها…</option>';
  try{
    const rows=await requestAllContracts(company);
    if(requestId!==rfqContractOptionsRequestId||
       company!==($("#rfq-form [name=company_id]")?.value||"").trim())return;
    const activeRows=rows.filter(row=>row.archive_status!=="archived"&&row.status!=="archived");
    selector.innerHTML='<option value="">بدون پیوند به قرارداد</option>'+activeRows.map(row=>
      '<option value="'+Number(row.id)+'">'+escapeHtml(row.contract_number)+' — '+escapeHtml(row.title)+' ('+escapeHtml(row.status)+')</option>'
    ).join("");
    selector.disabled=false;
    if(activeRows.some(row=>String(row.id)===selectedValue))selector.value=selectedValue;
  }catch(err){
    if(requestId!==rfqContractOptionsRequestId)return;
    selector.innerHTML='<option value="">بارگذاری قراردادها ناموفق بود</option>';
    selector.disabled=true;
    toast(err.message);
  }
}
const RFQ_TRANSITION_PENDING_KEYS="holdingSmart.rfqTransition.pending.v1";
let rfqTransitionPendingFallback={};
function rfqTransitionPendingStore(){
  let stored=null;
  try{
    const raw=sessionStorage.getItem(RFQ_TRANSITION_PENDING_KEYS);
    stored=raw?JSON.parse(raw):null;
  }catch{}
  if(!stored||typeof stored!=="object"||Array.isArray(stored))stored={};
  const fallback=rfqTransitionPendingFallback;
  return {
    ...(fallback&&typeof fallback==="object"&&!Array.isArray(fallback)?fallback:{}),
    ...stored
  };
}
async function rfqTransitionIdempotencyKey(scope,payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  const pending=rfqTransitionPendingStore();
  const current=pending[scope];
  if(!current||current.fingerprint!==fingerprint||
     typeof current.key!=="string"||current.key.length<16){
    const bytes=new Uint8Array(24);
    crypto.getRandomValues(bytes);
    const token=Array.from(bytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending[scope]={fingerprint,key:"rfq-transition-ui-"+token};
  }
  rfqTransitionPendingFallback=pending;
  try{sessionStorage.setItem(RFQ_TRANSITION_PENDING_KEYS,JSON.stringify(pending))}catch{}
  return pending[scope].key;
}
function clearRfqTransitionIdempotencyKey(scope){
  const pending=rfqTransitionPendingStore();
  delete pending[scope];
  rfqTransitionPendingFallback=pending;
  try{sessionStorage.setItem(RFQ_TRANSITION_PENDING_KEYS,JSON.stringify(pending))}catch{}
}
async function loadRfqs(){
  const company=($("#rfq-form [name=company_id]")?.value||"company-demo").trim();
  if(!company)return;
  try{
    const rows=await requestAllCommercial("/api/commercial/rfqs",company);
    const statusLabels={open:"باز",closed:"بسته",awarded:"برنده تعیین شد",cancelled:"لغو شد"};
    const deadlineLabels={expired:"مهلت گذشته",due_today:"امروز",upcoming:"فعال",not_set:"بدون مهلت"};
    $("#rfqs-table").innerHTML=rows.length?rows.map(r=>{
      let actions="";
      if(r.quotation_count>0){
        actions+=`<button type="button" data-rfq-action="compare" data-rfq-id="${r.id}" data-rfq-number="${escapeHtml(r.rfq_number)}" data-rfq-status="${r.status}">مقایسه پیشنهادها</button>`;
      }
      if(r.status==="open"){
        if(r.accepts_quotations){
          actions+=`<button type="button" data-rfq-action="quote" data-rfq-id="${r.id}">ثبت پیشنهاد</button>`;
        }else{
          actions+='<span class="muted">مهلت دریافت پیشنهاد پایان یافته</span> ';
        }
        actions+=`<button type="button" data-rfq-action="close" data-rfq-id="${r.id}">بستن</button>
          <button type="button" data-rfq-action="cancel" data-rfq-id="${r.id}">لغو</button>`;
      }else if(r.status==="closed"){
        actions+=`<button type="button" data-rfq-action="cancel" data-rfq-id="${r.id}">لغو</button>`;
      }else if(r.status==="awarded"){
        actions+=`<button type="button" data-rfq-action="decision" data-rfq-id="${r.id}">مشاهده تصمیم برنده</button>`;
      }else if(!actions){
        actions='<span class="muted">عملیات پایان یافته</span>';
      }
      const deadline=r.response_due_date
        ?`${escapeHtml(r.response_due_date)} — ${escapeHtml(deadlineLabels[r.deadline_state]||"—")}`
        :"بدون مهلت";
      const contractReference=r.contract_number
        ?escapeHtml(r.contract_number)+(r.contract_title?" — "+escapeHtml(r.contract_title):"")
        :"بدون پیوند";
      return `<tr><td>${escapeHtml(r.rfq_number)}</td><td>${escapeHtml(r.title)}</td><td>${contractReference}</td><td>${deadline}</td><td>${escapeHtml(statusLabels[r.status]||r.status)}</td><td>${Number(r.invited_supplier_count).toLocaleString("fa-IR")}</td><td>${Number(r.quotation_count).toLocaleString("fa-IR")}</td><td>${actions}</td></tr>`;
    }).join(""):'<tr><td colspan="8">استعلامی برای این شرکت ثبت نشده است.</td></tr>';
  }catch(err){$("#rfqs-table").innerHTML=`<tr><td colspan="7">${escapeHtml(err.message)}</td></tr>`;toast(err.message)}
}
async function loadRfqComparison(rfqId,rfqNumber,status){
  const company=($("#rfq-form [name=company_id]")?.value||"company-demo").trim();
  const result=await request(`/api/commercial/rfqs/${rfqId}/comparison?company_id=${encodeURIComponent(company)}`);
  $("#rfq-comparison-title").textContent=`استعلام ${rfqNumber} — ${result.quotations.length} پیشنهاد`;
  const rows=result.quotations||[];
  $("#rfq-comparison-table").innerHTML=rows.length?rows.map(q=>{
    const action=status==="open"
      ?`<button type="button" class="primary" data-quotation-award="${q.id}" data-rfq-id="${rfqId}" data-rfq-number="${escapeHtml(rfqNumber)}">انتخاب و ایجاد سفارش</button>`
      :'<span class="muted">انتخاب برنده در این وضعیت غیرفعال است</span>';
    return `<tr><td>${escapeHtml(q.supplier_name)}</td><td>${Number(q.amount_minor).toLocaleString("fa-IR")}</td><td>${escapeHtml(q.currency)}</td><td>${Number(q.delivery_days).toLocaleString("fa-IR")} روز</td><td>${escapeHtml(q.notes||"—")}</td><td>${action}</td></tr>`;
  }).join(""):'<tr><td colspan="6">پیشنهادی برای این استعلام ثبت نشده است.</td></tr>';
  $("#rfq-comparison-panel").classList.remove("hidden");
}
$("#refresh-rfqs").addEventListener("click",loadRfqs);
$("#rfqs-table").addEventListener("click",async e=>{
  const button=e.target.closest("[data-rfq-action]");
  if(!button)return;
  const action=button.dataset.rfqAction;
  const rfqId=Number(button.dataset.rfqId);
  const company=($("#rfq-form [name=company_id]")?.value||"company-demo").trim();
  if(action==="compare"){
    try{await loadRfqComparison(rfqId,button.dataset.rfqNumber,button.dataset.rfqStatus)}
    catch(err){toast(err.message)}
    return;
  }
  if(action==="decision"){
    try{
      const decision=await request(`/api/commercial/rfqs/${rfqId}/award-decision?company_id=${encodeURIComponent(company)}`);
      $("#rfq-result").textContent="تصمیم انتخاب برنده — تأمین‌کننده: "+decision.supplier_name+
        "؛ سفارش: "+decision.po_number+"؛ دلیل: "+decision.award_reason;
      $("#rfq-result").scrollIntoView({behavior:"smooth",block:"nearest"});
    }catch(err){$("#rfq-result").textContent=err.message;toast(err.message)}
    return;
  }
  if(action==="quote"){
    $("#quotation-form [name=company_id]").value=company;
    await loadQuotationOptions(company,String(rfqId));
    navigate("orders");
    toast("استعلام انتخاب شد؛ اکنون تأمین‌کننده دعوت‌شده را انتخاب کنید.");
    return;
  }
  const scope=action+":"+company+":"+rfqId;
  button.disabled=true;
  try{
    const transitionPayload={company_id:company,rfq_id:rfqId};
    const idempotencyKey=await rfqTransitionIdempotencyKey(scope,transitionPayload);
    await request(`/api/commercial/rfqs/${rfqId}/${action}?company_id=${encodeURIComponent(company)}`,{
      method:"POST",headers:{"Idempotency-Key":idempotencyKey}
    });
    clearRfqTransitionIdempotencyKey(scope);
    $("#rfq-result").textContent=action==="close"?"استعلام بسته شد.":"استعلام لغو شد.";
    toast("وضعیت استعلام ثبت شد.");
    await loadRfqs();
  }catch(err){
    $("#rfq-result").textContent=err.message;
    toast(err.message);
    if(err.status===409)clearRfqTransitionIdempotencyKey(scope);
  }finally{button.disabled=false}
});
$("#rfq-comparison-table").addEventListener("click",e=>{
  const button=e.target.closest("[data-quotation-award]");
  if(!button)return;
  const company=($("#rfq-form [name=company_id]")?.value||"company-demo").trim();
  const quotationId=Number(button.dataset.quotationAward);
  const rfqId=Number(button.dataset.rfqId);
  $("#purchase-order-form [name=company_id]").value=company;
  $("#purchase-order-form [name=quotation_id]").value=quotationId;
  $("#purchase-order-form [name=po_number]").value="PO-"+rfqId;
  $("#purchase-order-form [name=award_reason]").value="";
  navigate("orders");
  toast("پیشنهاد انتخاب شد؛ شماره سفارش را بررسی و ایجاد سفارش را اجرا کنید. تعیین برنده با تأیید مدیر انجام می‌شود.");
});
const RFQ_CREATE_PENDING_KEY="holdingSmart.rfqCreate.pending.v1";
let pendingRfqCreateFallbacks={};
async function rfqCreateIdempotencyKey(payload){
  const company=String(payload?.company_id||"").trim();
  const rfqNumber=String(payload?.rfq_number||"").trim();
  const canonicalPayload={
    ...payload,
    company_id:company,
    rfq_number:rfqNumber,
    supplier_ids:Array.isArray(payload?.supplier_ids)
      ? [...payload.supplier_ids].map(Number).sort((left,right)=>left-right)
      : []
  };
  const storageKey=RFQ_CREATE_PENDING_KEY+":"+encodeURIComponent(company)+":"+encodeURIComponent(rfqNumber);
  const fingerprintInput=JSON.stringify(canonicalPayload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(fingerprintInput));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(storageKey)||"null")}catch{}
  if(!pending)pending=pendingRfqCreateFallbacks[storageKey];
  if(!pending||pending.fingerprint!==fingerprint||typeof pending.key!=="string"||pending.key.length<16){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"rfq-create-ui-"+token};
    pendingRfqCreateFallbacks[storageKey]=pending;
    try{sessionStorage.setItem(storageKey,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearRfqCreateIdempotencyKey(companyId,rfqNumber){
  const storageKey=RFQ_CREATE_PENDING_KEY+":"+encodeURIComponent(String(companyId||"").trim())+":"+encodeURIComponent(String(rfqNumber||"").trim());
  delete pendingRfqCreateFallbacks[storageKey];
  try{sessionStorage.removeItem(storageKey)}catch{}
}
$("#rfq-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  const data=formData(form);
  data.company_id=String(data.company_id||"").trim();
  data.rfq_number=String(data.rfq_number||"").trim();
  data.supplier_ids=selectedRfqSupplierIds().sort((left,right)=>left-right);
  data.contract_id=data.contract_id?Number(data.contract_id):null;
  data.response_due_date=data.response_due_date||null;
  if(!data.company_id||!data.rfq_number||!String(data.title||"").trim()){
    toast("شناسه شرکت، شماره و عنوان استعلام را بررسی کنید.");
    return;
  }
  if(!data.supplier_ids.length){
    $("#rfq-supplier-error").textContent="برای ایجاد استعلام، دست‌کم یک تأمین‌کننده فعال را انتخاب کنید.";
    toast("انتخاب دست‌کم یک تأمین‌کننده الزامی است.");
    return;
  }
  if(submit)submit.disabled=true;
  let pendingScope=null;
  try{
    const key=await rfqCreateIdempotencyKey(data);
    pendingScope={company:data.company_id,rfqNumber:data.rfq_number};
    const result=await request("/api/commercial/rfqs",{
      method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify(data)
    });
    clearRfqCreateIdempotencyKey(data.company_id,data.rfq_number);
    $("#rfq-result").textContent="استعلام با شناسه "+result.id+" ایجاد شد.";
    toast("استعلام ایجاد شد");
    await loadRfqs();
  }catch(err){
    toast(err.message);
    if(err.status===409&&pendingScope){
      clearRfqCreateIdempotencyKey(pendingScope.company,pendingScope.rfqNumber);
    }
  }finally{
    if(submit)submit.disabled=false;
  }
});
const roleOrder={user:0,specialist:1,manager:2,senior_manager:3};
const roleNames={user:"کاربر",specialist:"کارشناس",manager:"مدیر",senior_manager:"مدیر ارشد"};
const activeCompanyRoles=new Map();
let activeCompanyId="";
function syncCompanyFields(companyId){
  Array.from(document.querySelectorAll('input[name="company_id"],#order-company,#audit-company')).forEach(input=>{input.value=companyId});
}
function canManageSignatureEvidence(companyId=activeCompanyId){
  // The unauthenticated development workspace may register test evidence, but
  // once a user signs in the company role is authoritative in every environment.
  if(!sessionToken)return !authRequired;
  const role=activeCompanyRoles.get(String(companyId||"").trim());
  return Boolean(role&&roleOrder[role]>=roleOrder.manager);
}
function canReviewSignatureEvidence(companyId=activeCompanyId){
  if(!sessionToken)return false;
  const role=activeCompanyRoles.get(String(companyId||"").trim());
  return Boolean(role&&roleOrder[role]>=roleOrder.manager);
}
function signatureEvidenceReviewActions(row,companyId=activeCompanyId){
  const current=Number(row.version_number)===Number(row.current_version_number);
  if(!current)return "<span>نسخه تاریخی؛ اقدام بررسی برای نسخه جاری انجام می‌شود.</span>";
  if(row.review_status==="accepted")return "—";
  if(canReviewSignatureEvidence(companyId)){
    return "<button type='button' data-signature-review='accepted' data-evidence-id='"+escapeHtml(row.id)+
      "' data-evidence-version='"+Number(row.version_number)+"' data-signature-contract='"+Number(row.contract_id)+
      "' data-signature-company='"+escapeHtml(row.company_id)+"'>پذیرش</button> "+
      "<button type='button' data-signature-review='rejected' data-evidence-id='"+escapeHtml(row.id)+
      "' data-evidence-version='"+Number(row.version_number)+"' data-signature-contract='"+Number(row.contract_id)+
      "' data-signature-company='"+escapeHtml(row.company_id)+"'>رد</button>";
  }
  return "<button type='button' data-signature-login>ورود برای بررسی مستقل</button>";
}
function updateSignatureEvidenceAccess(){
  const allowed=canManageSignatureEvidence(activeCompanyId);
  const form=$("#contract-signature-form");
  if(form)form.classList.toggle("hidden",!allowed);
  const note=$("#contract-signature-access-note");
  if(note)note.classList.toggle("hidden",allowed);
}
function setActiveCompanyContext(companyId){
  const previousCompanyId=activeCompanyId;
  activeCompanyId=String(companyId||"").trim();
  syncCompanyFields(activeCompanyId);
  const role=activeCompanyRoles.get(activeCompanyId);
  $("#company-role").textContent=role?"نقش دسترسی: "+(roleNames[role]||role):"";
  const selector=$("#company-switcher");
  if(selector&&selector.value!==activeCompanyId)selector.value=activeCompanyId;
  updateSignatureEvidenceAccess();
  // Company fields are synchronized programmatically; reload company-scoped RFQ choices on switch.
  if(previousCompanyId&&previousCompanyId!==activeCompanyId&&typeof loadQuotationOptions==="function"){
    loadQuotationOptions(activeCompanyId);
  }
}
function applyCompanyContext(memberships){
  activeCompanyRoles.clear();
  for(const membership of (Array.isArray(memberships)?memberships:[])){
    const companyId=String(membership.company_id||"").trim();
    const role=String(membership.role||"");
    if(!companyId||!Object.prototype.hasOwnProperty.call(roleOrder,role))continue;
    const previous=activeCompanyRoles.get(companyId);
    if(!previous||roleOrder[role]>roleOrder[previous])activeCompanyRoles.set(companyId,role);
  }
  const companies=[...activeCompanyRoles.entries()].sort(([left],[right])=>left.localeCompare(right));
  if(!companies.length)throw new Error("این حساب به هیچ شرکتی دسترسی ندارد؛ مدیر سامانه باید عضویت شرکت را تعریف کند.");
  const selector=$("#company-switcher");
  selector.innerHTML=companies.map(([companyId])=>'<option value="'+escapeHtml(companyId)+'">'+escapeHtml(companyId)+'</option>').join("");
  $("#company-context").classList.remove("hidden");
  setActiveCompanyContext(companies[0][0]);
}
function setWorkspaceEnabled(enabled){
  Array.from(document.querySelectorAll(".nav-item")).forEach(item=>{item.disabled=!enabled});
  if(!enabled){
    Array.from(document.querySelectorAll(".view")).forEach(view=>view.classList.add("hidden"));
    $("#company-context").classList.add("hidden");
  }else{
    navigate("overview");
  }
}
function clearAuthenticatedWorkspace(){
  $("#password-change-control").classList.add("hidden");
  $("#password-change-control").open=false;
  $("#password-change-form").reset();
  sessionToken=null;
  quotationOptionsRequestId++;
  quotationOptionsCompanyId="";
  resetQuotationSupplierOptions("برای ثبت پیشنهاد، ابتدا یک استعلام باز را انتخاب کنید.");
  companySessionsRequestVersion++;
  $("#company-sessions-panel").classList.add("hidden");
  $("#company-sessions-table").innerHTML='<tr><td colspan="6">برای مشاهده وارد شوید.</td></tr>';
  $("#company-sessions-result").textContent="";
  activeCompanyId="";
  activeCompanyRoles.clear();
  $("#company-context").classList.add("hidden");
  setWorkspaceEnabled(false);
  if(authRequired)$("#login-panel").classList.remove("hidden");
}
$("#company-switcher").addEventListener("change",()=>{
  setActiveCompanyContext($("#company-switcher").value);
  const current=Array.from(document.querySelectorAll(".view")).find(view=>!view.classList.contains("hidden"));
  navigate(current?current.id.replace("view-",""):"overview");
  if(!current||current.id!=="view-overview")loadMetrics();
});
request("/health").then(info=>{
  authRequired=Boolean(info.auth_required);
  $("#connection").textContent=authRequired?"ورود لازم است":"اتصال برقرار";
  if(authRequired){
    setWorkspaceEnabled(false);
    $("#login-panel").classList.remove("hidden");
  }else{
    setWorkspaceEnabled(true);
  }
}).catch(()=>{
  $("#connection").textContent="عدم اتصال به سرور";
  toast("ارتباط با سرویس برقرار نشد");
});
$("#login-form").addEventListener("submit",async e=>{e.preventDefault();const data=formData(e.currentTarget);try{const result=await request("/api/auth/login",{method:"POST",body:JSON.stringify(data)});sessionToken=result.access_token;try{applyCompanyContext(result.user?.memberships)}catch(contextError){try{await request("/api/auth/logout",{method:"POST"})}finally{sessionToken=null}throw contextError}$("#login-panel").classList.add("hidden");$("#logout-button").classList.remove("hidden");$("#logout-all-button").classList.remove("hidden");$("#password-change-control").classList.remove("hidden");$("#connection").textContent="ورود: "+result.user.full_name;setWorkspaceEnabled(true);toast("ورود با موفقیت انجام شد")}catch(err){toast(err.message)}});
$("#logout-button").addEventListener("click",async()=>{try{await request("/api/auth/logout",{method:"POST"});}catch(err){toast(err.message)}finally{clearAuthenticatedWorkspace();$("#logout-button").classList.add("hidden");$("#logout-all-button").classList.add("hidden");$("#connection").textContent=authRequired?"ورود لازم است":"اتصال برقرار"}});$("#logout-all-button").addEventListener("click",async()=>{if(!window.confirm("همه نشست‌های این حساب در تمام دستگاه‌ها لغو شود؟"))return;try{const result=await request("/api/auth/logout-all",{method:"POST"});clearAuthenticatedWorkspace();$("#logout-button").classList.add("hidden");$("#logout-all-button").classList.add("hidden");$("#connection").textContent=authRequired?"ورود لازم است":"اتصال برقرار";toast(Number(result.revoked_sessions).toLocaleString("fa-IR")+" نشست لغو شد")}catch(err){toast(err.message)}});
$("#password-change-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const data=formData(form);
  const submit=form.querySelector('button[type="submit"]');
  submit.disabled=true;
  try{
    const result=await request("/api/auth/change-password",{
      method:"POST",
      body:JSON.stringify(data)
    });
    form.reset();
    clearAuthenticatedWorkspace();
    $("#logout-button").classList.add("hidden");
    $("#logout-all-button").classList.add("hidden");
    $("#connection").textContent="گذرواژه تغییر کرد؛ دوباره وارد شوید";
    toast(Number(result.revoked_sessions).toLocaleString("fa-IR")+" نشست لغو شد؛ دوباره وارد شوید");
  }catch(err){
    toast(err.message);
  }finally{
    submit.disabled=false;
  }
});


function showOrderResult(message){const el=$("#order-result");el.textContent=message;toast(message)}
async function loadOrders(){
  const company=($("#order-company")?.value||"company-demo").trim();
  try{
    const rows=await requestAllCommercial("/api/commercial/purchase-orders",company);
    $("#orders-table").innerHTML=rows.length?rows.map(x=>`<tr><td>${escapeHtml(x.po_number)}</td><td>${x.contract_number?escapeHtml(x.contract_number)+(x.contract_title?" — "+escapeHtml(x.contract_title):""):"بدون پیوند"}</td><td>${escapeHtml(x.supplier_name)}</td><td>${escapeHtml(x.status)}</td><td>${Number(x.amount_minor).toLocaleString("fa-IR")}</td><td>${Number(x.received_amount_minor).toLocaleString("fa-IR")}</td><td>${Number(x.outstanding_amount_minor).toLocaleString("fa-IR")}</td></tr>`).join(""):'<tr><td colspan="7">سفارشی برای این شرکت ثبت نشده است.</td></tr>';
  }catch(e){toast(e.message)}
}
$("#quotation-form [name=company_id]").addEventListener("change",e=>{
  loadQuotationOptions(String(e.currentTarget.value||"").trim());
});
$("#quotation-form [name=rfq_id]").addEventListener("change",e=>{
  const company=String($("#quotation-form [name=company_id]").value||"").trim();
  const rfqId=Number(e.currentTarget.value||0);
  const requestId=++quotationOptionsRequestId;
  if(!rfqId){resetQuotationSupplierOptions("ابتدا استعلام باز را انتخاب کنید.");return;}
  loadQuotationInvitees(rfqId,company,requestId);
});
const RFQ_QUOTATION_PENDING_KEY="holdingSmart.rfqQuotation.pending.v1";
let pendingRfqQuotationFallbacks={};
async function rfqQuotationIdempotencyKey(companyId,rfqId,supplierId,payload){
  const company=String(companyId||"").trim();
  const normalizedRfqId=Number(rfqId);
  const normalizedSupplierId=Number(supplierId);
  const storageKey=RFQ_QUOTATION_PENDING_KEY+":"+encodeURIComponent(company)+":"+String(normalizedRfqId)+":"+String(normalizedSupplierId);
  const fingerprintInput=JSON.stringify({company_id:company,rfq_id:normalizedRfqId,quotation:payload});
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(fingerprintInput));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(storageKey)||"null")}catch{}
  if(!pending)pending=pendingRfqQuotationFallbacks[storageKey];
  if(!pending||pending.fingerprint!==fingerprint){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"rfq-quotation-ui-"+token};
    pendingRfqQuotationFallbacks[storageKey]=pending;
    try{sessionStorage.setItem(storageKey,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearRfqQuotationIdempotencyKey(companyId,rfqId,supplierId){
  const storageKey=RFQ_QUOTATION_PENDING_KEY+":"+encodeURIComponent(String(companyId||"").trim())+":"+String(Number(rfqId))+":"+String(Number(supplierId));
  delete pendingRfqQuotationFallbacks[storageKey];
  try{sessionStorage.removeItem(storageKey)}catch{}
}
$("#quotation-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector("button");
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const d=formData(form);
  const company=String(d.company_id||"").trim();
  const rfqId=Number(d.rfq_id);
  const supplierId=Number(d.supplier_id);
  let pendingScope=null;
  try{
    if(!company||!Number.isSafeInteger(rfqId)||rfqId<=0||!Number.isSafeInteger(supplierId)||supplierId<=0){
      throw new Error("شرکت، استعلام و تأمین‌کننده دعوت‌شده را بررسی کنید.");
    }
    const payload={supplier_id:supplierId,amount_minor:Number(d.amount_minor),currency:d.currency.toUpperCase(),delivery_days:Number(d.delivery_days),notes:d.notes||""};
    const key=await rfqQuotationIdempotencyKey(company,rfqId,supplierId,payload);
    pendingScope={company,rfqId,supplierId};
    const r=await request("/api/commercial/rfqs/"+rfqId+"/quotations?company_id="+encodeURIComponent(company),{
      method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify(payload)
    });
    clearRfqQuotationIdempotencyKey(company,rfqId,supplierId);
    showOrderResult("پیشنهاد ثبت شد؛ شناسه پیشنهاد: "+r.id);
    await loadQuotationInvitees(rfqId,company,quotationOptionsRequestId);
  }catch(err){
    toast(err.message);
    if(err.status===409&&pendingScope){
      clearRfqQuotationIdempotencyKey(pendingScope.company,pendingScope.rfqId,pendingScope.supplierId);
    }
  }finally{
    if(submit)submit.disabled=false;
  }
});
const PURCHASE_ORDER_ITEM_PENDING_KEY="holdingSmart.purchaseOrderItem.pending.v1";
let pendingPurchaseOrderItemFallbacks={};
async function purchaseOrderItemIdempotencyKey(orderId,payload){
  const storageKey=PURCHASE_ORDER_ITEM_PENDING_KEY+":"+String(Number(orderId));
  const fingerprintInput=JSON.stringify({order_id:Number(orderId),payload});
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(fingerprintInput));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(storageKey)||"null")}catch{}
  if(!pending)pending=pendingPurchaseOrderItemFallbacks[storageKey];
  if(!pending||pending.fingerprint!==fingerprint){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"po-item-ui-"+token};
    pendingPurchaseOrderItemFallbacks[storageKey]=pending;
    try{sessionStorage.setItem(storageKey,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearPurchaseOrderItemIdempotencyKey(orderId){
  const storageKey=PURCHASE_ORDER_ITEM_PENDING_KEY+":"+String(Number(orderId));
  delete pendingPurchaseOrderItemFallbacks[storageKey];
  try{sessionStorage.removeItem(storageKey)}catch{}
}
async function loadOrderItems(){
  const company=($("#purchase-order-item-form [name=company_id]")?.value||"").trim();
  const orderId=Number($("#purchase-order-item-form [name=order_id]")?.value||0);
  if(!company||!orderId)return;
  try{
    const result=await request(`/api/commercial/purchase-orders/${orderId}/items?company_id=${encodeURIComponent(company)}`);
    const rows=result.items||[];
    $("#order-items-table").innerHTML=rows.length?rows.map(x=>`<tr><td>${x.id}</td><td>${escapeHtml(x.item_number)}</td><td>${escapeHtml(x.description)}</td><td>${(Number(x.quantity_milli)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})}</td><td>${escapeHtml(x.unit)}</td><td>${(Number(x.received_quantity_milli)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})}</td><td>${(Number(x.returned_quantity_milli)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})}</td><td>${(Number(x.remaining_to_receive_quantity_milli)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})}</td><td>${Number(x.unit_price_minor).toLocaleString("fa-IR")}</td><td>${Number(x.line_total_minor).toLocaleString("fa-IR")}</td></tr>`).join(""):'<tr><td colspan="10">قلمی برای این سفارش ثبت نشده است.</td></tr>';
    $("#items-summary").textContent="جمع اقلام: "+Number(result.items_total_minor).toLocaleString("fa-IR")+" ریال — مانده تخصیص: "+Number(result.remaining_to_allocate_minor).toLocaleString("fa-IR")+" ریال";
  }catch(err){$("#items-summary").textContent=err.message;toast(err.message)}
}
$("#refresh-order-items").addEventListener("click",loadOrderItems);
$("#purchase-order-item-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"]');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const d=formData(form);
  const stockItemId=Number(d.stock_item_id||0)||null;
  const stockItemUnitId=Number(d.stock_item_unit_id||0)||null;
  const payload={
    company_id:d.company_id,item_number:d.item_number,description:d.description,
    quantity_milli:Math.round(Number(d.quantity)*1000),unit:d.unit,
    unit_price_minor:Number(d.unit_price_minor),
    stock_item_id:stockItemId,stock_item_unit_id:stockItemUnitId
  };
  try{
    const id=Number(d.order_id);
    const idempotencyKey=await purchaseOrderItemIdempotencyKey(id,payload);
    const item=await request(`/api/commercial/purchase-orders/${id}/items`,{
      method:"POST",
      headers:{"Idempotency-Key":idempotencyKey},
      body:JSON.stringify(payload)
    });
    clearPurchaseOrderItemIdempotencyKey(id);
    showOrderResult("قلم سفارش ثبت شد؛ مبلغ قلم: "+Number(item.line_total_minor).toLocaleString("fa-IR")+" ریال");
    $("#issue-order-form [name=company_id]").value=d.company_id;
    $("#issue-order-form [name=order_id]").value=d.order_id;
    await loadOrderItems();loadOrders();
  }catch(err){toast(err.message)}
  finally{if(submit)submit.disabled=false}
});
const PURCHASE_ORDER_CREATE_PENDING_KEY="holdingSmart.purchaseOrderCreate.pending.v1";
let pendingPurchaseOrderCreateFallbacks={};
async function purchaseOrderCreateIdempotencyKey(payload){
  const company=String(payload?.company_id||"").trim();
  const poNumber=String(payload?.po_number||"").trim();
  const canonicalPayload={
    ...payload,
    company_id:company,
    po_number:poNumber,
    quotation_id:Number(payload?.quotation_id),
    award_reason:String(payload?.award_reason||"").trim()
  };
  const storageKey=PURCHASE_ORDER_CREATE_PENDING_KEY+":"+encodeURIComponent(company)+":"+encodeURIComponent(poNumber);
  const fingerprintInput=JSON.stringify(canonicalPayload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(fingerprintInput));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(storageKey)||"null")}catch{}
  if(!pending)pending=pendingPurchaseOrderCreateFallbacks[storageKey];
  if(!pending||pending.fingerprint!==fingerprint||typeof pending.key!=="string"||pending.key.length<16){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"po-create-ui-"+token};
    pendingPurchaseOrderCreateFallbacks[storageKey]=pending;
    try{sessionStorage.setItem(storageKey,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearPurchaseOrderCreateIdempotencyKey(companyId,poNumber){
  const storageKey=PURCHASE_ORDER_CREATE_PENDING_KEY+":"+encodeURIComponent(String(companyId||"").trim())+":"+encodeURIComponent(String(poNumber||"").trim());
  delete pendingPurchaseOrderCreateFallbacks[storageKey];
  try{sessionStorage.removeItem(storageKey)}catch{}
}
$("#purchase-order-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  const d=formData(form);
  const payload={
    company_id:String(d.company_id||"").trim(),
    po_number:String(d.po_number||"").trim(),
    quotation_id:Number(d.quotation_id),
    award_reason:String(d.award_reason||"").trim()
  };
  if(!payload.company_id||!payload.po_number||
     !Number.isSafeInteger(payload.quotation_id)||payload.quotation_id<=0||
     payload.award_reason.length<10){
    toast("شرکت، شماره سفارش، پیشنهاد برنده و دلیل انتخاب را بررسی کنید.");
    return;
  }
  if(submit)submit.disabled=true;
  let pendingScope=null;
  try{
    const key=await purchaseOrderCreateIdempotencyKey(payload);
    pendingScope={company:payload.company_id,poNumber:payload.po_number};
    const r=await request("/api/commercial/purchase-orders",{
      method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify(payload)
    });
    clearPurchaseOrderCreateIdempotencyKey(payload.company_id,payload.po_number);
    showOrderResult("سفارش خرید ایجاد شد؛ شناسه سفارش: "+r.id+" — دلیل انتخاب در دفتر تصمیمات ثبت شد.");
    $("#order-company").value=payload.company_id;
    $("#rfq-form [name=company_id]").value=payload.company_id;
    loadRfqs();
    $("#purchase-order-item-form [name=company_id]").value=payload.company_id;
    $("#purchase-order-item-form [name=order_id]").value=r.id;
    $("#issue-order-form [name=company_id]").value=payload.company_id;
    $("#issue-order-form [name=order_id]").value=r.id;
    loadOrders();
    loadOrderItems();
  }catch(err){
    toast(err.message);
    if(err.status===409&&pendingScope){
      clearPurchaseOrderCreateIdempotencyKey(pendingScope.company,pendingScope.poNumber);
    }
  }finally{
    if(submit)submit.disabled=false;
  }
});
const PURCHASE_ORDER_ISSUE_PENDING_KEY="holdingSmart.purchaseOrderIssue.pending.v1";
let pendingPurchaseOrderIssueFallbacks={};
async function purchaseOrderIssueIdempotencyKey(companyId,orderId){
  const company=String(companyId||"").trim();
  const normalizedOrderId=Number(orderId);
  const storageKey=PURCHASE_ORDER_ISSUE_PENDING_KEY+":"+encodeURIComponent(company)+":"+String(normalizedOrderId);
  const fingerprintInput=JSON.stringify({company_id:company,order_id:normalizedOrderId});
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(fingerprintInput));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(storageKey)||"null")}catch{}
  if(!pending)pending=pendingPurchaseOrderIssueFallbacks[storageKey];
  if(!pending||pending.fingerprint!==fingerprint){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"po-issue-ui-"+token};
    pendingPurchaseOrderIssueFallbacks[storageKey]=pending;
    try{sessionStorage.setItem(storageKey,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearPurchaseOrderIssueIdempotencyKey(companyId,orderId){
  const storageKey=PURCHASE_ORDER_ISSUE_PENDING_KEY+":"+encodeURIComponent(String(companyId||"").trim())+":"+String(Number(orderId));
  delete pendingPurchaseOrderIssueFallbacks[storageKey];
  try{sessionStorage.removeItem(storageKey)}catch{}
}
$("#issue-order-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"]');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const d=formData(form);
  const company=String(d.company_id||"").trim();
  const orderId=Number(d.order_id);
  let pendingScope=null;
  try{
    if(!company||!Number.isSafeInteger(orderId)||orderId<=0)throw new Error("شناسه شرکت و سفارش را بررسی کنید.");
    const key=await purchaseOrderIssueIdempotencyKey(company,orderId);
    pendingScope={company,orderId};
    const r=await request("/api/commercial/purchase-orders/"+orderId+"/issue?company_id="+encodeURIComponent(company),{
      method:"POST",headers:{"Idempotency-Key":key}
    });
    clearPurchaseOrderIssueIdempotencyKey(company,orderId);
    showOrderResult("سفارش صادر شد: "+r.id);
    $("#order-company").value=company;
    loadOrders();
  }catch(err){
    toast(err.message);
    if(err.status===409&&pendingScope)clearPurchaseOrderIssueIdempotencyKey(pendingScope.company,pendingScope.orderId);
  }finally{
    if(submit)submit.disabled=false;
  }
});
function allocationAmountMilli(quantityMilli, unitPriceMinor){
  return Math.floor((quantityMilli * unitPriceMinor + 500) / 1000);
}
function allocationQuantityMilli(value){
  const quantity=Number(value);
  if(!Number.isFinite(quantity)||quantity<=0)return 0;
  return Math.round(quantity*1000);
}
function updateAllocationTotal(containerId){
  const container=$("#"+containerId);
  let total=0;
  for(const input of container.querySelectorAll(".allocation-qty")){
    const quantity=allocationQuantityMilli(input.value);
    const maximum=Number(input.dataset.maxMilli||0);
    const exceeds=quantity>maximum;
    input.setCustomValidity(exceeds?"مقدار واردشده از مانده قابل تخصیص بیشتر است.":"");
    const lineAmount=exceeds?0:allocationAmountMilli(quantity,Number(input.dataset.unitPrice||0));
    total+=lineAmount;
    const output=input.closest(".allocation-row")?.querySelector(".allocation-line-total");
    if(output)output.textContent=lineAmount.toLocaleString("fa-IR")+" ریال";
  }
  const form=container.closest("form");
  const amount=form?.querySelector('[name="amount_minor"]');
  if(amount)amount.value=String(total);
  const summary=container.querySelector(".allocation-empty");
  if(summary&&container.querySelectorAll(".allocation-qty").length===0)return;
}
function selectedAllocations(containerId,idField){
  const container=$("#"+containerId);
  const items=[];
  for(const input of container.querySelectorAll(".allocation-qty")){
    const quantity=allocationQuantityMilli(input.value);
    if(quantity<=0)continue;
    const maximum=Number(input.dataset.maxMilli||0);
    if(quantity>maximum)throw new Error("مقدار واردشده بیشتر از مانده قابل تخصیص است");
    const id=Number(input.dataset.allocationId||0);
    if(!id)throw new Error("شناسه قلم انتخاب‌شده معتبر نیست");
    items.push({[idField]:id,quantity_milli:quantity});
  }
  return items;
}
function renderAllocationRows(containerId,items,idField,maxField,emptyMessage){
  const container=$("#"+containerId);
  const rows=(items||[]).filter(item=>Number(item[maxField]||0)>0);
  if(!rows.length){
    container.innerHTML=`<p class="muted allocation-empty">${escapeHtml(emptyMessage)}</p>`;
    updateAllocationTotal(containerId);
    return;
  }
  container.innerHTML=rows.map(item=>{
    const maximum=Number(item[maxField]);
    const unitPrice=Number(item.unit_price_minor||0);
    return `<div class="allocation-row">
      <div class="allocation-item-meta">
        <strong>${escapeHtml(item.item_number||"قلم")} — ${escapeHtml(item.description||"")}</strong>
        <small>شناسه ردیف: ${Number(item.id)} · حداکثر قابل تخصیص: ${(maximum/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})} ${escapeHtml(item.unit||"")}</small>
      </div>
      <label class="allocation-quantity-label">مقدار
        <input class="allocation-qty" type="number" min="0" max="${maximum/1000}" step="0.001" value="0"
          data-allocation-id="${Number(item.id)}" data-max-milli="${maximum}" data-unit-price="${unitPrice}">
      </label>
      <span class="allocation-line-total">۰ ریال</span>
    </div>`;
  }).join("");
  container.querySelectorAll(".allocation-qty").forEach(input=>{
    input.addEventListener("input",()=>updateAllocationTotal(containerId));
  });
  updateAllocationTotal(containerId);
}
async function loadReceiptAllocations(){
  const company=($("#receipt-form [name=company_id]")?.value||"").trim();
  const orderId=Number($("#receipt-form [name=order_id]")?.value||0);
  if(!company||!orderId){toast("شناسه شرکت و سفارش را وارد کنید");return}
  try{
    const result=await request(`/api/commercial/purchase-orders/${orderId}/items?company_id=${encodeURIComponent(company)}`);
    renderAllocationRows(
      "receipt-allocation-list",
      result.items||[],
      "order_item_id",
      "remaining_to_receive_quantity_milli",
      "همه اقلام سفارش به‌طور کامل تحویل شده‌اند یا قلمی برای این سفارش ثبت نشده است."
    );
  }catch(err){$("#receipt-allocation-list").innerHTML=`<p class="muted">${escapeHtml(err.message)}</p>`;toast(err.message)}
}
async function loadReturnAllocations(){
  const company=($("#return-form [name=company_id]")?.value||"").trim();
  const orderId=Number($("#return-form [name=order_id]")?.value||0);
  const receiptId=Number($("#return-form [name=receipt_id]")?.value||0);
  if(!company||!orderId||!receiptId){toast("شناسه شرکت، سفارش و رسید را وارد کنید");return}
  try{
    const receipts=await request(`/api/commercial/purchase-orders/${orderId}/receipts?company_id=${encodeURIComponent(company)}`);
    const receipt=(receipts||[]).find(row=>Number(row.id)===receiptId);
    if(!receipt)throw new Error("رسید متعلق به سفارش و شرکت انتخاب‌شده یافت نشد");
    renderAllocationRows(
      "return-allocation-list",
      receipt.items||[],
      "receipt_item_id",
      "remaining_returnable_quantity_milli",
      "برای اقلام این رسید مقدار قابل مرجوعی باقی نمانده است."
    );
  }catch(err){$("#return-allocation-list").innerHTML=`<p class="muted">${escapeHtml(err.message)}</p>`;toast(err.message)}
}
async function loadReceipts(){
  const company=($("#receipt-form [name=company_id]")?.value||"").trim();
  const orderId=Number($("#receipt-form [name=order_id]")?.value||0);
  if(!company||!orderId)return;
  try{
    const rows=await request(`/api/commercial/purchase-orders/${orderId}/receipts?company_id=${encodeURIComponent(company)}`);
    const qualityLabels={pending:"در انتظار بازرسی",accepted:"تأییدشده",quarantined:"قرنطینه",rejected:"مردود"};
    const qualityOptions=["pending","accepted","quarantined","rejected"];
    $("#receipts-table").innerHTML=rows.length?rows.map(r=>{
      const items=(r.items||[]).map(x=>{
        const options=[`<option value="pending" disabled ${x.quality_status==="pending"?"selected":""}>${qualityLabels.pending}</option>`,...qualityOptions.filter(v=>v!=="pending").map(v=>`<option value="${v}" ${x.quality_status===v?"selected":""}>${qualityLabels[v]}</option>`) ].join("");
        return `<div class="receipt-quality-item"><div><b>#${x.id}</b> ${escapeHtml(x.item_number)} · تحویل ${(Number(x.quantity_milli)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})} ${escapeHtml(x.unit)} · مرجوع ${(Number(x.returned_quantity_milli)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})} · وضعیت کیفیت: <strong>${qualityLabels[x.quality_status]||escapeHtml(x.quality_status)}</strong></div><div class="toolbar"><select aria-label="وضعیت کنترل کیفیت" data-quality-select="${x.id}" data-receipt-id="${r.id}">${options}</select><input aria-label="یادداشت کنترل کیفیت" data-quality-note="${x.id}" value="${escapeHtml(x.quality_note||"")}" placeholder="علت قرنطینه/رد یا توضیح بازرسی"><button type="button" data-quality-save="${x.id}" data-receipt-id="${r.id}">ثبت نتیجه بازرسی</button></div><small class="muted">${x.quality_inspected_at?"آخرین بازرسی: "+escapeHtml(x.quality_inspected_at):"هنوز بازرسی ثبت نشده است"}</small></div>`;
      }).join("");
      return `<tr><td>${r.id}</td><td>${escapeHtml(r.receipt_number)}</td><td>${Number(r.amount_minor).toLocaleString("fa-IR")}</td><td>${items}</td><td>${Number(r.returned_amount_minor).toLocaleString("fa-IR")}</td></tr>`;
    }).join(""):'<tr><td colspan="5">برای این سفارش رسیدی ثبت نشده است.</td></tr>';
  }catch(err){$("#receipts-table").innerHTML=`<tr><td colspan="5">${escapeHtml(err.message)}</td></tr>`;toast(err.message)}
}
$("#load-receipt-items").addEventListener("click",loadReceiptAllocations);
$("#load-return-items").addEventListener("click",loadReturnAllocations);
$("#refresh-receipts").addEventListener("click",loadReceipts);
$("#receipts-table").addEventListener("click",async e=>{
  const button=e.target.closest("[data-quality-save]");
  if(!button)return;
  const company=( $("#receipt-form [name=company_id]")?.value||"" ).trim();
  const orderId=Number($("#receipt-form [name=order_id]")?.value||0);
  const receiptId=Number(button.dataset.receiptId||0);
  const itemId=Number(button.dataset.qualitySave||0);
  const qualityStatus=$("[data-quality-select='"+itemId+"']")?.value;
  const note=$("[data-quality-note='"+itemId+"']")?.value||"";
  if(!company||!orderId||!receiptId||!itemId||!qualityStatus){toast("شناسه شرکت، سفارش و وضعیت بازرسی را بررسی کنید");return}
  try{
    await request(`/api/commercial/purchase-orders/${orderId}/receipts/${receiptId}/items/${itemId}/quality`,{
      method:"PATCH",body:JSON.stringify({company_id:company,quality_status:qualityStatus,note})
    });
    toast("نتیجه کنترل کیفیت ثبت شد");
    await loadReceipts();
    await loadWarehouses();
  }catch(err){toast(err.message)}
});
const COMMERCIAL_RECEIPT_WRITE_PENDING_KEYS="holdingSmart.commercialReceiptWrite.pending.v1";
let commercialReceiptWritePendingFallback=null;
function commercialReceiptWritePendingStore(){
  if(commercialReceiptWritePendingFallback===null){
    let stored={};
    try{
      const parsed=JSON.parse(sessionStorage.getItem(COMMERCIAL_RECEIPT_WRITE_PENDING_KEYS)||"{}");
      if(parsed&&typeof parsed==="object"&&!Array.isArray(parsed))stored=parsed;
    }catch{}
    commercialReceiptWritePendingFallback=stored;
  }
  return commercialReceiptWritePendingFallback;
}
async function commercialReceiptWriteIdempotencyKey(scope,payload){
  const canonical=JSON.stringify(payload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  const pending=commercialReceiptWritePendingStore();
  if(!pending[scope]||pending[scope].fingerprint!==fingerprint){
    const bytes=new Uint8Array(24);
    crypto.getRandomValues(bytes);
    const token=Array.from(bytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending[scope]={fingerprint,key:"commercial-receipt-ui-"+token};
  }
  commercialReceiptWritePendingFallback=pending;
  try{sessionStorage.setItem(COMMERCIAL_RECEIPT_WRITE_PENDING_KEYS,JSON.stringify(pending))}catch{}
  return pending[scope].key;
}
function clearCommercialReceiptWriteIdempotencyKey(scope){
  const pending=commercialReceiptWritePendingStore();
  delete pending[scope];
  commercialReceiptWritePendingFallback=pending;
  try{sessionStorage.setItem(COMMERCIAL_RECEIPT_WRITE_PENDING_KEYS,JSON.stringify(pending))}catch{}
}
$("#receipt-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  let pendingScope=null;
  try{
    const d=formData(form);
    const items=selectedAllocations("receipt-allocation-list","order_item_id");
    if(!items.length)throw new Error("حداقل یک قلم و مقدار تحویل ثبت کنید");
    const amount=Number(d.amount_minor||0);
    if(amount<=0)throw new Error("جمع مبلغ رسید باید بزرگ‌تر از صفر باشد");
    const orderId=Number(d.order_id);
    const payload={company_id:d.company_id,warehouse_id:Number(d.warehouse_id),receipt_number:d.receipt_number,amount_minor:amount,notes:d.notes||"",items};
    const scope="receipt:"+String(d.company_id)+":"+orderId;
    const key=await commercialReceiptWriteIdempotencyKey(scope,payload);
    pendingScope=scope;
    const r=await request(`/api/commercial/purchase-orders/${orderId}/receipts`,{
      method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify(payload)
    });
    const refs=(r.items||[]).map(x=>`ردیف رسید ${x.id} برای قلم ${x.item_number}`).join("؛ ");
    showOrderResult("رسید ثبت شد؛ شناسه رسید: "+r.receipt.id+"؛ "+refs+"؛ مانده مبلغ سفارش: "+Number(r.remaining_amount_minor).toLocaleString("fa-IR")+" ریال");
    $("#return-form [name=company_id]").value=d.company_id;
    $("#return-form [name=order_id]").value=d.order_id;
    $("#return-form [name=receipt_id]").value=r.receipt.id;
    $("#order-company").value=d.company_id;
    await loadReceipts();await loadReturnAllocations();await loadOrderItems();loadOrders();
    $("#receipt-form [name=receipt_number]").value="";
    $("#receipt-allocation-list").innerHTML='<p class="muted">برای رسید بعدی دوباره اقلام قابل تحویل را بارگذاری کنید.</p>';
    $("#receipt-form [name=amount_minor]").value="";
    clearCommercialReceiptWriteIdempotencyKey(scope);
  }catch(err){
    if(err.status===409&&pendingScope)clearCommercialReceiptWriteIdempotencyKey(pendingScope);
    toast(err.message);
  }finally{if(submit)submit.disabled=false}
});
$("#return-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  let pendingScope=null;
  try{
    const d=formData(form);
    const items=selectedAllocations("return-allocation-list","receipt_item_id");
    if(!items.length)throw new Error("حداقل یک قلم و مقدار مرجوعی ثبت کنید");
    const amount=Number(d.amount_minor||0);
    if(amount<=0)throw new Error("جمع مبلغ مرجوعی باید بزرگ‌تر از صفر باشد");
    const orderId=Number(d.order_id),receiptId=Number(d.receipt_id);
    const payload={company_id:d.company_id,return_number:d.return_number,amount_minor:amount,reason:d.reason,items};
    const scope="return:"+String(d.company_id)+":"+orderId+":"+receiptId;
    const key=await commercialReceiptWriteIdempotencyKey(scope,payload);
    pendingScope=scope;
    const r=await request(`/api/commercial/purchase-orders/${orderId}/receipts/${receiptId}/returns`,{
      method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify(payload)
    });
    const refs=(r.items||[]).map(x=>`${x.item_number}: ${(Number(x.quantity_milli)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3})} ${escapeHtml(x.unit)}`).join("؛ ");
    showOrderResult("مرجوعی ثبت شد؛ "+refs+"؛ مانده قابل مرجوعی: "+Number(r.remaining_returnable_minor).toLocaleString("fa-IR")+" ریال");
    await loadReceipts();await loadReturnAllocations();await loadOrderItems();loadOrders();
    $("#return-form [name=return_number]").value="";
    $("#return-allocation-list").innerHTML='<p class="muted">برای مرجوعی بعدی دوباره اقلام رسید را بارگذاری کنید.</p>';
    $("#return-form [name=amount_minor]").value="";
    clearCommercialReceiptWriteIdempotencyKey(scope);
  }catch(err){
    if(err.status===409&&pendingScope)clearCommercialReceiptWriteIdempotencyKey(pendingScope);
    toast(err.message);
  }finally{if(submit)submit.disabled=false}
});
$("#refresh-orders").addEventListener("click",loadOrders);


async function loadWarehouseOptions(){
  const company=($("#receipt-form [name=company_id]")?.value||"company-demo").trim();
  const select=$("#receipt-form [name=warehouse_id]");
  if(!company||!select)return;
  try{
    const rows=await request("/api/commercial/warehouses?company_id="+encodeURIComponent(company));
    const previous=select.value;
    select.innerHTML=rows.length?rows.map(w=>"<option value=\""+Number(w.id)+"\">"+escapeHtml(w.warehouse_code)+" — "+escapeHtml(w.name)+(w.is_default?" (پیش‌فرض)":"")+"</option>").join(""):'<option value="">ابتدا در بخش انبار و موجودی انبار تعریف کنید</option>';
    if(rows.some(w=>String(w.id)===previous))select.value=previous;
    else if(rows.length){const preferred=rows.find(w=>w.is_default)||rows[0];select.value=String(preferred.id)}
  }catch(err){select.innerHTML='<option value="">خطا در بارگذاری انبارها</option>';toast(err.message)}
}
async function loadWarehouses(){
  const company=($("#warehouse-form [name=company_id]")?.value||"company-demo").trim();
  if(!company)return;
  try{
    const rows=await request("/api/commercial/warehouses?company_id="+encodeURIComponent(company));
    $("#warehouses-table").innerHTML=rows.length?rows.map(w=>"<tr><td>"+escapeHtml(w.warehouse_code)+"</td><td>"+escapeHtml(w.name)+"</td><td>"+escapeHtml(w.location||"—")+"</td><td>"+(w.is_active?"فعال":"غیرفعال")+"</td><td>"+(w.is_default?"بله":"—")+"</td></tr>").join(""):'<tr><td colspan="5">انبار تعریف نشده است.</td></tr>';
    const inventory=await requestAllCommercial("/api/commercial/inventory",company);
    const qty=v=>(Number(v||0)/1000).toLocaleString("fa-IR",{maximumFractionDigits:3});
    $("#inventory-table").innerHTML=inventory.length?inventory.map(x=>"<tr><td>"+escapeHtml(x.warehouse_code)+" — "+escapeHtml(x.warehouse_name)+"</td><td>"+escapeHtml(x.item_number)+"</td><td>"+escapeHtml(x.description)+"</td><td>"+escapeHtml(x.unit)+"</td><td>"+qty(x.received_quantity_milli)+"</td><td>"+qty(x.accepted_quantity_milli)+"</td><td>"+qty(x.pending_quality_quantity_milli)+"</td><td>"+qty(x.quarantined_quantity_milli)+"</td><td>"+qty(x.rejected_quantity_milli)+"</td><td>"+qty(x.returned_quantity_milli)+"</td><td>"+qty(x.transferred_in_quantity_milli)+"</td><td>"+qty(x.transferred_out_quantity_milli)+"</td><td><strong>"+qty(x.on_hand_quantity_milli)+"</strong></td></tr>").join(""):'<tr><td colspan="13">موجودی‌ای برای انبارهای این شرکت ثبت نشده است.</td></tr>';
    await loadStockTransferOptions(company);
    await loadStockTransfers(company);
  }catch(err){$("#warehouses-table").innerHTML='<tr><td colspan="5">'+escapeHtml(err.message)+'</td></tr>';$("#inventory-table").innerHTML='<tr><td colspan="13">'+escapeHtml(err.message)+'</td></tr>';toast(err.message)}
}
$("#warehouse-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const data=formData(e.currentTarget);
  data.is_default=e.currentTarget.elements.is_default.checked;
  try{
    const result=await request("/api/commercial/warehouses",{method:"POST",body:JSON.stringify(data)});
    $("#warehouse-result").textContent="انبار "+result.warehouse_code+" ثبت شد.";
    toast("انبار ثبت شد");
    await loadWarehouses();
    await loadWarehouseOptions();
  }catch(err){$("#warehouse-result").textContent=err.message;toast(err.message)}
});
$("#refresh-warehouses").addEventListener("click",loadWarehouses);
$("#refresh-inventory").addEventListener("click",loadWarehouses);
$("#warehouse-form [name=company_id]").addEventListener("change",loadWarehouses);
$("#receipt-form [name=company_id]").addEventListener("change",loadWarehouseOptions);

async function loadStockTransferOptions(companyOverride){
  const form=$("#stock-transfer-form");
  const company=String(companyOverride||form?.elements.company_id?.value||'company-demo').trim();
  if(!form||!company)return;
  if(companyOverride)form.elements.company_id.value=company;
  try{
    const [warehouses,items]=await Promise.all([
      request('/api/commercial/warehouses?company_id='+encodeURIComponent(company)),
      requestAllCommercial('/api/commercial/stock-items',company)
    ]);
    const activeWarehouses=(warehouses||[]).filter(w=>w.is_active);
    setSelectOptions(form.elements.source_warehouse_id,activeWarehouses,w=>w.warehouse_code+' — '+w.name,'id','انبار مبدأ را انتخاب کنید');
    setSelectOptions(form.elements.destination_warehouse_id,activeWarehouses,w=>w.warehouse_code+' — '+w.name,'id','انبار مقصد را انتخاب کنید');
    form.querySelectorAll('.transfer-stock-item').forEach(select=>{
      setSelectOptions(select,items||[],i=>i.sku+' — '+i.name+' ('+i.base_unit_code+')','id','کالای قابل انتقال را انتخاب کنید');
    });
    form.querySelectorAll('[data-stock-transfer-line]').forEach(line=>updateTransferUnitLabel(line,items||[]));
  }catch(err){toast(err.message)}
}
function updateTransferUnitLabel(line,items){
  const select=line.querySelector('.transfer-stock-item');
  const product=(items||catalogItems||[]).find(i=>String(i.id)===String(select?.value));
  const unit=line.querySelector('.transfer-stock-unit');
  if(unit)unit.textContent=product?.base_unit_code||'واحد پایه';
}
function transferLineMarkup(){
  return '<div class="toolbar stock-transfer-line" data-stock-transfer-line><select class="transfer-stock-item" aria-label="کالای قابل انتقال" required><option value="">انتخاب کالا</option></select><input class="transfer-stock-quantity" type="number" min="1" max="9000000000000000" step="1" placeholder="مقدار به هزارم واحد پایه" aria-label="مقدار انتقال" required><span class="muted transfer-stock-unit">واحد پایه</span><button type="button" data-remove-stock-transfer-line>حذف قلم</button></div>';
}
$("#add-stock-transfer-line")?.addEventListener('click',async()=>{
  const container=$("#stock-transfer-lines");if(!container)return;
  container.insertAdjacentHTML('beforeend',transferLineMarkup());
  await loadStockTransferOptions();
});
$("#stock-transfer-lines")?.addEventListener('click',e=>{
  const button=e.target.closest('[data-remove-stock-transfer-line]');if(!button)return;
  const lines=[...$("#stock-transfer-lines").querySelectorAll('[data-stock-transfer-line]')];
  if(lines.length<=1){toast('حداقل یک قلم برای حواله لازم است');return}
  button.closest('[data-stock-transfer-line]').remove();
});
$("#stock-transfer-lines")?.addEventListener('change',async e=>{
  if(!e.target.matches('.transfer-stock-item'))return;
  const company=String($("#stock-transfer-form [name=company_id]")?.value||'').trim();
  const items=company?await requestAllCommercial('/api/commercial/stock-items',company):[];
  updateTransferUnitLabel(e.target.closest('[data-stock-transfer-line]'),items);
});
async function loadStockTransfers(companyOverride){
  const company=String(companyOverride||$("#stock-transfer-form [name=company_id]")?.value||'company-demo').trim();
  if(!company)return;
  try{
    const rows=await request('/api/commercial/stock-transfers?company_id='+encodeURIComponent(company));
    $("#stock-transfers-table").innerHTML=rows.length?rows.map(t=>{
      const lines=(t.items||[]).map(i=>escapeHtml(i.sku_snapshot+' — '+i.name_snapshot)+' · '+(Number(i.quantity_milli)/1000).toLocaleString('fa-IR',{maximumFractionDigits:3})+' '+escapeHtml(i.unit_snapshot)).join('<br>');
      return '<tr><td>'+escapeHtml(t.transfer_number)+'</td><td>'+escapeHtml(t.source_warehouse_code+' — '+t.source_warehouse_name)+'</td><td>'+escapeHtml(t.destination_warehouse_code+' — '+t.destination_warehouse_name)+'</td><td>'+lines+'</td><td>'+escapeHtml(t.created_at)+'</td></tr>';
    }).join(''):'<tr><td colspan="5">هنوز حواله انتقالی ثبت نشده است.</td></tr>';
  }catch(err){$("#stock-transfers-table").innerHTML='<tr><td colspan="5">'+escapeHtml(err.message)+'</td></tr>';toast(err.message)}
}
const STOCK_TRANSFER_CREATE_PENDING_KEY="holdingSmart.stockTransferCreate.pending.v1";
let pendingStockTransferCreateFallbacks={};
async function stockTransferCreateIdempotencyKey(payload){
  const company=String(payload?.company_id||"").trim();
  const transferNumber=String(payload?.transfer_number||"").trim();
  const canonicalPayload={
    ...payload,
    company_id:company,
    transfer_number:transferNumber,
    source_warehouse_id:Number(payload?.source_warehouse_id),
    destination_warehouse_id:Number(payload?.destination_warehouse_id),
    notes:String(payload?.notes||""),
    items:Array.isArray(payload?.items)?payload.items.map(item=>({
      stock_item_id:Number(item?.stock_item_id),
      quantity_milli:Number(item?.quantity_milli)
    })):[]
  };
  const storageKey=STOCK_TRANSFER_CREATE_PENDING_KEY+":"+encodeURIComponent(company)+":"+encodeURIComponent(transferNumber);
  const fingerprintInput=JSON.stringify(canonicalPayload);
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(fingerprintInput));
  const fingerprint=Array.from(new Uint8Array(digest),value=>value.toString(16).padStart(2,"0")).join("");
  let pending=null;
  try{pending=JSON.parse(sessionStorage.getItem(storageKey)||"null")}catch{}
  if(!pending)pending=pendingStockTransferCreateFallbacks[storageKey];
  if(!pending||pending.fingerprint!==fingerprint||typeof pending.key!=="string"||pending.key.length<16){
    const randomBytes=new Uint8Array(24);
    crypto.getRandomValues(randomBytes);
    const token=Array.from(randomBytes,value=>value.toString(16).padStart(2,"0")).join("");
    pending={fingerprint,key:"stock-transfer-ui-"+token};
    pendingStockTransferCreateFallbacks[storageKey]=pending;
    try{sessionStorage.setItem(storageKey,JSON.stringify(pending))}catch{}
  }
  return pending.key;
}
function clearStockTransferCreateIdempotencyKey(companyId,transferNumber){
  const storageKey=STOCK_TRANSFER_CREATE_PENDING_KEY+":"+encodeURIComponent(String(companyId||"").trim())+":"+encodeURIComponent(String(transferNumber||"").trim());
  delete pendingStockTransferCreateFallbacks[storageKey];
  try{sessionStorage.removeItem(storageKey)}catch{}
}
$("#stock-transfer-form")?.addEventListener('submit',async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  const company=String(form.elements.company_id.value||'').trim();
  const lines=[...form.querySelectorAll('[data-stock-transfer-line]')].map(line=>({
    stock_item_id:Number(line.querySelector('.transfer-stock-item').value),
    quantity_milli:Number(line.querySelector('.transfer-stock-quantity').value)
  }));
  if(lines.some(x=>!Number.isSafeInteger(x.stock_item_id)||x.stock_item_id<=0||!Number.isSafeInteger(x.quantity_milli)||x.quantity_milli<=0)){
    toast('کالا و مقدار هر قلم را بررسی کنید');return;
  }
  const payload={company_id:company,transfer_number:String(form.elements.transfer_number.value||'').trim(),
    source_warehouse_id:Number(form.elements.source_warehouse_id.value),
    destination_warehouse_id:Number(form.elements.destination_warehouse_id.value),
    notes:form.elements.notes.value||'',items:lines};
  if(!company||!payload.transfer_number){
    toast('شرکت و شماره حواله انتقال را بررسی کنید');return;
  }
  if(submit)submit.disabled=true;
  let pendingScope=null;
  try{
    const key=await stockTransferCreateIdempotencyKey(payload);
    pendingScope={company,transferNumber:payload.transfer_number};
    const result=await request('/api/commercial/stock-transfers',{
      method:'POST',headers:{'Idempotency-Key':key},body:JSON.stringify(payload)
    });
    clearStockTransferCreateIdempotencyKey(payload.company_id,payload.transfer_number);
    $("#stock-transfer-result").textContent='حواله '+result.transfer_number+' قطعی شد؛ '+result.items.length+' قلم ثبت شد.';
    form.elements.transfer_number.value='';form.elements.notes.value='';
    form.querySelectorAll('.transfer-stock-quantity').forEach(input=>input.value='');
    toast('حواله انتقال ثبت شد');
    await loadWarehouses();
  }catch(err){
    $("#stock-transfer-result").textContent=err.message;
    toast(err.message);
    if(err.status===409&&pendingScope){
      clearStockTransferCreateIdempotencyKey(pendingScope.company,pendingScope.transferNumber);
    }
  }finally{
    if(submit)submit.disabled=false;
  }
});
$("#stock-transfer-form [name=company_id]")?.addEventListener('change',e=>loadStockTransferOptions(e.target.value));
$("#refresh-stock-transfers")?.addEventListener('click',()=>loadStockTransfers());

let catalogUnits=[];
let catalogItems=[];
let purchaseLineUnits=[];
function setSelectOptions(select,rows,label,value,placeholder){
  if(!select)return;
  const previous=select.value;
  select.innerHTML='<option value="">'+escapeHtml(placeholder||'انتخاب کنید')+'</option>'+(rows||[]).map(row=>'<option value="'+Number(row[value])+'">'+escapeHtml(label(row))+'</option>').join('');
  if((rows||[]).some(row=>String(row[value])===previous))select.value=previous;
}
async function loadStockCatalog(companyOverride){
  const company=String(companyOverride || $("#stock-unit-form [name=company_id]")?.value || $("#warehouse-form [name=company_id]")?.value || 'company-demo').trim();
  if(!company)return;
  try{
    const [units,items]=await Promise.all([
      request('/api/commercial/stock-units?company_id='+encodeURIComponent(company)),
      requestAllCommercial('/api/commercial/stock-items',company,{active_only:false})
    ]);
    catalogUnits=units||[];catalogItems=items||[];
    $("#stock-units-table").innerHTML=catalogUnits.length?catalogUnits.map(u=>'<tr><td>'+escapeHtml(u.code)+'</td><td>'+escapeHtml(u.name)+'</td><td>'+escapeHtml(u.dimension)+'</td><td>'+(u.is_active?'فعال':'غیرفعال')+'</td></tr>').join(''):'<tr><td colspan="4">واحدی تعریف نشده است.</td></tr>';
    $("#stock-items-table").innerHTML=catalogItems.length?catalogItems.map(i=>'<tr><td>'+escapeHtml(i.sku)+'</td><td>'+escapeHtml(i.name)+'</td><td>'+escapeHtml(i.category||'—')+'</td><td>'+escapeHtml(i.base_unit_code)+'</td><td>'+(i.is_active?'فعال':'غیرفعال')+'</td><td>'+Number(i.id)+'</td><td><button type="button" class="secondary" data-toggle-stock-item="'+Number(i.id)+'" data-active="'+(i.is_active?1:0)+'">'+(i.is_active?'غیرفعال‌سازی':'فعال‌سازی')+'</button></td></tr>').join(''):'<tr><td colspan="7">کالایی تعریف نشده است.</td></tr>';
    setSelectOptions($("#stock-item-form [name=base_unit_id]"),catalogUnits.filter(u=>u.is_active),u=>u.code+' — '+u.name,'id','واحد پایه را انتخاب کنید');
    setSelectOptions($("#stock-item-unit-form [name=stock_item_id]"),catalogItems,i=>i.sku+' — '+i.name,'id','کالا را انتخاب کنید');
    await loadStockConversionUnitOptions();
    await loadPurchaseStockItems(company);
    await loadStockTransferOptions(company);
  }catch(err){toast(err.message)}
}
async function loadStockConversionUnitOptions(){
  const productId=Number($("#stock-item-unit-form [name=stock_item_id]")?.value||0);
  const product=catalogItems.find(i=>Number(i.id)===productId);
  const units=product?catalogUnits.filter(u=>u.is_active&&u.dimension===product.base_unit_dimension):[];
  setSelectOptions($("#stock-item-unit-form [name=unit_id]"),units,u=>u.code+' — '+u.name,'id','واحد هم‌بُعد را انتخاب کنید');
  if(!product){$("#stock-item-units-table").innerHTML='<tr><td colspan="5">برای مشاهده تبدیل‌ها، کالا را انتخاب کنید.</td></tr>';return}
  try{
    const conversions=await request('/api/commercial/stock-items/'+productId+'/units?company_id='+encodeURIComponent(product.company_id)+'&active_only=false');
    $("#stock-item-units-table").innerHTML=conversions.length?conversions.map(u=>'<tr><td>'+escapeHtml(u.unit_code)+' — '+escapeHtml(u.unit_name)+'</td><td>'+Number(u.to_base_numerator)+' / '+Number(u.to_base_denominator)+'</td><td>'+escapeHtml(u.dimension)+'</td><td>'+(u.is_base?'پایه':'تبدیلی')+'</td><td>'+(u.is_active?'فعال':'غیرفعال')+'</td></tr>').join(''):'<tr><td colspan="5">تبدیلی برای این کالا تعریف نشده است.</td></tr>';
  }catch(err){$("#stock-item-units-table").innerHTML='<tr><td colspan="5">'+escapeHtml(err.message)+'</td></tr>';toast(err.message)}
}
async function loadPurchaseStockItems(company){
  const select=$("#purchase-order-item-form [name=stock_item_id]");
  if(!select)return;
  const current=select.value;
  const rows=company?await requestAllCommercial('/api/commercial/stock-items',company):[];
  select.innerHTML='<option value="">قلم آزاد / بدون اتصال به کاتالوگ</option>'+(rows||[]).map(i=>'<option value="'+Number(i.id)+'">'+escapeHtml(i.sku+' — '+i.name)+'</option>').join('');
  if((rows||[]).some(i=>String(i.id)===current))select.value=current;
  await loadPurchaseStockItemUnits();
}
async function loadPurchaseStockItemUnits(){
  const form=$("#purchase-order-item-form");
  const company=(form?.elements.company_id?.value||'').trim();
  const productId=Number(form?.elements.stock_item_id?.value||0);
  const unitSelect=form?.elements.stock_item_unit_id;
  const description=form?.elements.description;
  const unit=form?.elements.unit;
  if(!unitSelect||!description||!unit)return;
  if(!productId){
    purchaseLineUnits=[];unitSelect.innerHTML='<option value="">قلم آزاد</option>';unitSelect.disabled=true;
    description.readOnly=false;unit.readOnly=false;description.required=true;unit.required=true;return;
  }
  try{
    const product=catalogItems.find(i=>Number(i.id)===productId);
    purchaseLineUnits=await request('/api/commercial/stock-items/'+productId+'/units?company_id='+encodeURIComponent(company));
    unitSelect.innerHTML=(purchaseLineUnits||[]).map(u=>'<option value="'+Number(u.id)+'">'+escapeHtml(u.unit_code+' — '+u.unit_name+' ('+u.to_base_numerator+'/'+u.to_base_denominator+' واحد پایه)')+'</option>').join('');
    unitSelect.disabled=false;description.value=product?.name||'';description.readOnly=true;description.required=true;
    unit.value=purchaseLineUnits[0]?.unit_code||'';unit.readOnly=true;unit.required=true;
  }catch(err){unitSelect.innerHTML='<option value="">خطا در بارگذاری واحدها</option>';toast(err.message)}
}
$("#stock-unit-form").addEventListener('submit',async e=>{
  e.preventDefault();const d=formData(e.currentTarget);
  try{await request('/api/commercial/stock-units',{method:'POST',body:JSON.stringify({...d,code:String(d.code).trim().toUpperCase()})});
    e.currentTarget.elements.code.value='';await loadStockCatalog(d.company_id);toast('واحد ثبت شد');
  }catch(err){toast(err.message)}
});
$("#stock-item-form").addEventListener('submit',async e=>{
  e.preventDefault();const d=formData(e.currentTarget);
  try{await request('/api/commercial/stock-items',{method:'POST',body:JSON.stringify({...d,base_unit_id:Number(d.base_unit_id),sku:String(d.sku).trim().toUpperCase()})});
    e.currentTarget.elements.sku.value='';e.currentTarget.elements.name.value='';e.currentTarget.elements.description.value='';e.currentTarget.elements.category.value='';
    await loadStockCatalog(d.company_id);toast('کالا به کاتالوگ افزوده شد');
  }catch(err){toast(err.message)}
});
$("#stock-item-unit-form").addEventListener('submit',async e=>{
  e.preventDefault();const d=formData(e.currentTarget);
  try{const result=await request('/api/commercial/stock-items/'+Number(d.stock_item_id)+'/units',{method:'POST',body:JSON.stringify({company_id:d.company_id,unit_id:Number(d.unit_id),to_base_numerator:Number(d.to_base_numerator),to_base_denominator:Number(d.to_base_denominator)})});
    $("#stock-item-unit-result").textContent='تبدیل '+result.unit_code+' ثبت شد.';await loadPurchaseStockItemUnits();toast('تبدیل واحد ثبت شد');
  }catch(err){$("#stock-item-unit-result").textContent=err.message;toast(err.message)}
});
$("#refresh-stock-items").addEventListener('click',loadStockCatalog);
$("#stock-items-table").addEventListener('click',async e=>{
  const button=e.target.closest('[data-toggle-stock-item]');if(!button)return;
  const id=Number(button.dataset.toggleStockItem),active=button.dataset.active==='1';
  const company=( $("#stock-item-form [name=company_id]")?.value || '').trim();
  if(!id||!company)return;
  try{await request('/api/commercial/stock-items/'+id,{method:'PATCH',body:JSON.stringify({company_id:company,is_active:!active})});await loadStockCatalog(company);toast(active?'کالا غیرفعال شد':'کالا فعال شد')}catch(err){toast(err.message)}
});
$("#stock-item-unit-form [name=stock_item_id]").addEventListener('change',loadStockConversionUnitOptions);
$("#stock-unit-form [name=company_id]").addEventListener('change',e=>loadStockCatalog(e.target.value));
$("#stock-item-form [name=company_id]").addEventListener('change',e=>loadStockCatalog(e.target.value));
$("#purchase-order-item-form [name=company_id]").addEventListener('change',e=>loadPurchaseStockItems(e.target.value));
$("#purchase-order-item-form [name=stock_item_id]").addEventListener('change',loadPurchaseStockItemUnits);
$("#purchase-order-item-form [name=stock_item_unit_id]").addEventListener('change',()=>{
  const selected=purchaseLineUnits.find(u=>String(u.id)===$("#purchase-order-item-form [name=stock_item_unit_id]").value);
  if(selected)$("#purchase-order-item-form [name=unit]").value=selected.unit_code;
});

async function loadAudit(){
  const company=($("#audit-company")?.value||"").trim();
  const limit=Number($("#audit-limit")?.value||100);
  if(!company){toast("شناسه شرکت را وارد کنید");return}
  try{
    const rows=await request("/api/audit?company_id="+encodeURIComponent(company)+"&limit="+limit);
    $("#audit-count").textContent=rows.length.toLocaleString("fa-IR")+" رویداد";
    $("#audit-table").innerHTML=rows.length?rows.map(x=>`<tr><td>${escapeHtml(x.occurred_at)}</td><td>${escapeHtml(x.actor_id)}</td><td>${escapeHtml(x.entity_type)}</td><td>${escapeHtml(x.entity_id)}</td><td>${escapeHtml(x.action)}</td><td>${x.version_number??"—"}</td><td><span title="${escapeHtml(JSON.stringify(x.details))}">${escapeHtml(JSON.stringify(x.details))}</span></td></tr>`).join(""):'<tr><td colspan="7">رویدادی برای این شرکت یافت نشد.</td></tr>';
    $("#audit-result").textContent="رویدادها بارگذاری شدند.";
  }catch(err){$("#audit-result").textContent=err.message;toast(err.message)}

}
let companySessionsRequestVersion=0;
function canManageCompanySessions(companyId=activeCompanyId){
  return Boolean(sessionToken&&activeCompanyRoles.get(String(companyId||"").trim())==="senior_manager");
}
async function loadCompanySessions(){
  const panel=$("#company-sessions-panel");
  if(!panel)return;
  const version=++companySessionsRequestVersion;
  const company=String(activeCompanyId||"").trim();
  const allowed=canManageCompanySessions(company);
  panel.classList.toggle("hidden",!allowed);
  if(!allowed){
    $("#company-sessions-table").innerHTML='<tr><td colspan="6">برای این نقش نمایش داده نمی‌شود.</td></tr>';
    $("#company-sessions-result").textContent="";
    return;
  }
  $("#company-sessions-table").innerHTML='<tr><td colspan="6">در حال دریافت فهرست اعضا…</td></tr>';
  $("#company-sessions-result").textContent="در حال دریافت فهرست اعضا…";
  try{
    const members=await request("/api/auth/company-members?company_id="+encodeURIComponent(company));
    if(version!==companySessionsRequestVersion||company!==activeCompanyId)return;
    $("#company-sessions-table").innerHTML=members.length?members.map(member=>{
      const activeSessions=Number(member.active_session_count)||0;
      const sessionCountHidden=member.active_session_count===null;
      const disabled=!member.can_revoke_sessions||sessionCountHidden||activeSessions===0;
      const reason=activeSessions===0&&!sessionCountHidden?"نشست فعالی ندارد":"غیرقابل انجام از این پنل";
      const roles=(Array.isArray(member.roles)?member.roles:[]).map(role=>escapeHtml(roleNames[role]||role)).join("، ");
      const action=disabled
        ?'<span class="muted">'+escapeHtml(reason)+'</span>'
        :'<button type="button" data-revoke-company-member-sessions="'+Number(member.user_id)+'">لغو نشست‌ها</button>';
      return '<tr><td>'+escapeHtml(member.full_name)+'</td><td>'+escapeHtml(member.email)+'</td><td>'+roles+'</td><td>'+(member.is_active?"فعال":"غیرفعال")+'</td><td>'+(sessionCountHidden?"—":activeSessions.toLocaleString("fa-IR"))+'</td><td>'+action+'</td></tr>';
    }).join(""):'<tr><td colspan="6">عضوی برای نمایش وجود ندارد.</td></tr>';
    $("#company-sessions-result").textContent="فهرست اعضای شرکت بروزرسانی شد.";
  }catch(err){
    if(version!==companySessionsRequestVersion||company!==activeCompanyId)return;
    $("#company-sessions-table").innerHTML='<tr><td colspan="6">'+escapeHtml(err.message)+'</td></tr>';
    $("#company-sessions-result").textContent="دریافت فهرست اعضا انجام نشد.";
  }
}
$("#refresh-company-sessions").addEventListener("click",loadCompanySessions);
$("#company-sessions-table").addEventListener("click",async event=>{
  const button=event.target.closest("[data-revoke-company-member-sessions]");
  if(!button)return;
  const targetUserId=Number(button.dataset.revokeCompanyMemberSessions);
  if(!Number.isSafeInteger(targetUserId)||targetUserId<=0)return;
  const company=String(activeCompanyId||"").trim();
  if(!window.confirm("همه نشست‌های فعال این حساب در دستگاه‌های مختلف لغو می‌شوند. حساب‌های چندشرکتی از این عملیات مستثنا هستند. ادامه می‌دهید؟"))return;
  button.disabled=true;
  try{
    const result=await request("/api/auth/company-members/"+targetUserId+"/revoke-sessions?company_id="+encodeURIComponent(company),{method:"POST"});
    toast(Number(result.revoked_sessions).toLocaleString("fa-IR")+" نشست لغو شد.");
    await loadCompanySessions();
  }catch(error){toast(error.message);button.disabled=false;}
});
$("#refresh-audit").addEventListener("click",loadAudit);


async function loadContractDocuments(){
  const form=$("#contract-document-form");
  if(!form)return;
  const company=(form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(form.elements.contract_id.value||0);
  const table=$("#contract-documents-table");
  if(!company||!contractId){
    table.innerHTML='<tr><td colspan="8">ابتدا شناسه شرکت و قرارداد را وارد کنید.</td></tr>';
    return;
  }
  try{
    const rows=await request(`/api/contracts/${contractId}/documents?company_id=${encodeURIComponent(company)}`);
    table.innerHTML=rows.length?rows.map(row=>`<tr>
      <td>${escapeHtml(row.original_filename)}</td>
      <td>${Number(row.version_number)}</td>
      <td>${escapeHtml(row.media_type)}</td>
      <td>${Number(row.size_bytes).toLocaleString("fa-IR")}</td>
      <td><span title="${escapeHtml(row.sha256)}">${escapeHtml(row.sha256.slice(0,16))}…</span></td>
      <td>${escapeHtml(row.created_at)}</td>
      <td><button type="button" data-document-download="${escapeHtml(row.id)}" data-document-filename="${escapeHtml(row.original_filename)}">دریافت</button></td>
      <td><button type="button" data-signature-document="${escapeHtml(row.id)}" data-signature-company="${escapeHtml(row.company_id)}" data-signature-contract="${Number(row.contract_id)}" data-signature-filename="${escapeHtml(row.original_filename)}" data-signature-version="${Number(row.version_number)}">انتخاب</button></td>
    </tr>`).join(""):'<tr><td colspan="8">برای این قرارداد پیوستی ثبت نشده است.</td></tr>';
  }catch(err){
    table.innerHTML=`<tr><td colspan="8">${escapeHtml(err.message)}</td></tr>`;
    toast(err.message);
  }
}
async function downloadContractDocument(documentId,filename){
  const form=$("#contract-document-form");
  const company=(form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(form.elements.contract_id.value||0);
  const headers=sessionToken?{Authorization:"Bearer "+sessionToken}:{};
  const url=`/api/contracts/${contractId}/documents/${encodeURIComponent(documentId)}/download?company_id=${encodeURIComponent(company)}`;
  const response=await fetch(url,{headers,cache:"no-store"});
  if(!response.ok){
    const body=await response.json().catch(()=>({detail:"دریافت سند ناموفق بود"}));
    throw new Error(body.detail||"دریافت سند ناموفق بود");
  }
  const objectUrl=URL.createObjectURL(await response.blob());
  const anchor=document.createElement("a");
  anchor.href=objectUrl;
  anchor.download=filename||"contract-document";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(()=>URL.revokeObjectURL(objectUrl),1000);
}
$("#contract-document-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const company=(form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(form.elements.contract_id.value||0);
  const file=form.elements.file.files?.[0];
  const result=$("#contract-document-result");
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(!company||!Number.isInteger(contractId)||contractId<1||!file){
    result.textContent="شرکت، شناسه قرارداد و فایل را انتخاب کنید.";
    return;
  }
  if(submit)submit.disabled=true;
  const scope="upload:"+company+":"+contractId;
  try{
    const fileDigest=await crypto.subtle.digest("SHA-256",await file.arrayBuffer());
    const fileSha256=Array.from(new Uint8Array(fileDigest),value=>value.toString(16).padStart(2,"0")).join("");
    const key=await contractDocumentWriteIdempotencyKey(scope,{
      company_id:company,contract_id:contractId,operation:"upload",
      filename:file.name,size_bytes:file.size,media_type:file.type||"",sha256:fileSha256
    });
    const payload=new FormData();
    payload.append("file",file,file.name);
    const row=await request(`/api/contracts/${contractId}/documents?company_id=${encodeURIComponent(company)}`,{
      method:"POST",headers:{"Idempotency-Key":key},body:payload
    });
    result.textContent=`پیوست «${row.original_filename}» با موفقیت رمزنگاری و به نسخه ${row.version_number} متصل شد.`;
    await loadContractDocuments();
    clearContractDocumentWriteIdempotencyKey(scope);
    form.elements.file.value="";
    toast("پیوست قرارداد با موفقیت ذخیره شد.");
  }catch(err){
    if(err.status===409)clearContractDocumentWriteIdempotencyKey(scope);
    result.textContent=err.message;
    toast(err.message);
  }finally{
    if(submit)submit.disabled=false;
  }
});

$("#generate-contract-docx").addEventListener("click",async()=>{
  const form=$("#contract-document-form");
  const company=(form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(form.elements.contract_id.value||0);
  const button=$("#generate-contract-docx");
  const result=$("#contract-document-result");
  if(button.disabled)return;
  if(!company||!Number.isInteger(contractId)||contractId<1){
    result.textContent="شناسه شرکت و قرارداد را وارد کنید.";
    toast("شناسه شرکت و قرارداد معتبر نیست.");
    return;
  }
  button.disabled=true;
  const scope="generate-docx:"+company+":"+contractId;
  try{
    const key=await contractDocumentWriteIdempotencyKey(scope,{
      company_id:company,contract_id:contractId,operation:"generate_docx"
    });
    const row=await request(`/api/contracts/${contractId}/documents/generate-docx?company_id=${encodeURIComponent(company)}`,{
      method:"POST",headers:{"Idempotency-Key":key}
    });
    result.textContent=`سند Word «${row.original_filename}» بر پایه نسخه منتشرشده الگو تولید و رمزنگاری شد؛ نسخه قرارداد ${row.version_number} تغییر نکرد.`;
    await loadContractDocuments();
    clearContractDocumentWriteIdempotencyKey(scope);
    toast("سند Word پیش‌نویس با موفقیت تولید شد.");
  }catch(err){
    if(err.status===409)clearContractDocumentWriteIdempotencyKey(scope);
    result.textContent=err.message;
    toast(err.message);
  }finally{
    button.disabled=false;
  }
});


$("#generate-contract-pdf").addEventListener("click",async()=>{
  const form=$("#contract-document-form");
  const company=(form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(form.elements.contract_id.value||0);
  const button=$("#generate-contract-pdf");
  const result=$("#contract-document-result");
  if(button.disabled)return;
  if(!company||!Number.isInteger(contractId)||contractId<1){
    result.textContent="شناسه شرکت و قرارداد را وارد کنید.";
    toast("شناسه شرکت و قرارداد معتبر نیست.");
    return;
  }
  button.disabled=true;
  const scope="generate-pdf:"+company+":"+contractId;
  try{
    const key=await contractDocumentWriteIdempotencyKey(scope,{
      company_id:company,contract_id:contractId,operation:"generate_pdf"
    });
    const row=await request("/api/contracts/"+contractId+"/documents/generate-pdf?company_id="+encodeURIComponent(company),{
      method:"POST",headers:{"Idempotency-Key":key}
    });
    result.textContent="سند PDF «"+row.original_filename+"» از Snapshot دقیق الگوی منتشرشده تولید و رمزنگاری شد؛ نسخه قرارداد "+row.version_number+" تغییر نکرد.";
    await loadContractDocuments();
    clearContractDocumentWriteIdempotencyKey(scope);
    toast("سند PDF پیش‌نویس با موفقیت تولید شد.");
  }catch(err){
    if(err.status===409)clearContractDocumentWriteIdempotencyKey(scope);
    result.textContent=err.message;
    toast(err.message);
  }finally{
    button.disabled=false;
  }
});

async function fetchContractArchiveReadiness(contractId,companyId){
  return request("/api/contracts/"+Number(contractId)+"/archive-readiness?company_id="+encodeURIComponent(companyId));
}
function renderContractArchiveReadiness(readiness){
  const summary=$("#contract-archive-readiness-summary");
  const blockers=$("#contract-archive-readiness-blockers");
  const archiveButton=$("#archive-contract-from-readiness");
  if(!summary||!blockers||!archiveButton)return;
  const counts=Number(readiness.signature_count||0).toLocaleString("fa-IR")+" مدرک امضا · "+
    Number(readiness.accepted_count||0).toLocaleString("fa-IR")+" پذیرفته · "+
    Number(readiness.pending_count||0).toLocaleString("fa-IR")+" در انتظار · "+
    Number(readiness.rejected_count||0).toLocaleString("fa-IR")+" ردشده";
  summary.textContent=readiness.ready
    ?"نسخه "+readiness.current_version+" آماده بایگانی است. "+counts
    :"نسخه "+readiness.current_version+" هنوز آماده بایگانی نیست. "+counts;
  blockers.innerHTML=(readiness.blockers||[]).map(item=>"<li>"+escapeHtml(item.message)+"</li>").join("");
  archiveButton.classList.toggle("hidden",!readiness.ready);
  archiveButton.disabled=!readiness.ready;
  archiveButton.dataset.contractId=String(readiness.contract_id);
  archiveButton.dataset.companyId=String(readiness.company_id);
}
let contractArchiveReadinessRequestVersion=0;
function currentContractArchiveReadinessSelection(){
  const form=$("#contract-signature-form");
  return {
    company:(form?.elements.company_id.value||activeCompanyId||"").trim(),
    contractId:Number(form?.elements.contract_id.value||0)
  };
}
function isCurrentContractArchiveReadinessSelection(company,contractId){
  const current=currentContractArchiveReadinessSelection();
  return current.company===String(company||"").trim() &&
    current.contractId===Number(contractId||0);
}
async function loadContractArchiveReadiness(){
  const requestVersion=++contractArchiveReadinessRequestVersion;
  const form=$("#contract-signature-form");
  const summary=$("#contract-archive-readiness-summary");
  const blockers=$("#contract-archive-readiness-blockers");
  const archiveButton=$("#archive-contract-from-readiness");
  if(!form||!summary||!blockers||!archiveButton)return null;
  const {company,contractId}=currentContractArchiveReadinessSelection();
  archiveButton.classList.add("hidden");
  archiveButton.disabled=true;
  blockers.innerHTML="";
  if(!company||!contractId){
    summary.textContent="شناسه شرکت و قرارداد را برای بررسی وارد کنید.";
    return null;
  }
  summary.textContent="در حال بررسی مراحل تأیید، نسخه جاری و شواهد امضا…";
  try{
    const readiness=await fetchContractArchiveReadiness(contractId,company);
    // A later selection or refresh owns the panel now. Never render an older response.
    if(requestVersion!==contractArchiveReadinessRequestVersion ||
       !isCurrentContractArchiveReadinessSelection(company,contractId) ||
       Number(readiness.contract_id)!==contractId)return null;
    renderContractArchiveReadiness(readiness);
    return readiness;
  }catch(err){
    if(requestVersion!==contractArchiveReadinessRequestVersion ||
       !isCurrentContractArchiveReadinessSelection(company,contractId))return null;
    summary.textContent=err.message;
    return null;
  }
}
const signatureReviewLabels={
  pending_review:"در انتظار بررسی مستقل",
  accepted:"بررسی پذیرفته شد",
  rejected:"رد شده؛ نیازمند رسیدگی مجدد"
};
async function loadContractSignatures(){
  const form=$("#contract-signature-form");
  if(!form)return;
  const company=(form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(form.elements.contract_id.value||0);
  const table=$("#contract-signatures-table");
  if(!company||!contractId){
    table.innerHTML='<tr><td colspan="9">شناسه شرکت و قرارداد را وارد کنید یا از جدول اسناد انتخاب کنید.</td></tr>';
    return;
  }
  if(!canManageSignatureEvidence(company)){
    table.innerHTML='<tr><td colspan="9">دفتر شواهد امضا فقط برای نقش مدیر یا مدیر ارشد فعال است.</td></tr>';
    return;
  }
  try{
    const rows=await request(`/api/contracts/${contractId}/signatures?company_id=${encodeURIComponent(company)}`);
    table.innerHTML=rows.length?rows.map(row=>{
      const reviewStatus=signatureReviewLabels[row.review_status]||signatureReviewLabels.pending_review;
      const reviewer=row.last_reviewed_by?" · "+escapeHtml(row.last_reviewed_by):"";
      const note=row.review_note?"<small>"+escapeHtml(row.review_note)+"</small>":"";
      const actions=signatureEvidenceReviewActions(row,company);
      const isCurrentVersion=Number(row.version_number)===Number(row.current_version_number);
      const versionLabel=String(row.version_number)+(isCurrentVersion?" (جاری)":" (تاریخی)");
      return `<tr>
        <td>${escapeHtml(row.signer_name)}</td>
        <td>${escapeHtml(row.signer_capacity)}</td>
        <td>${escapeHtml(versionLabel)}</td>
        <td>${row.signing_method==="manual"?"دستی":"الکترونیکی"}</td>
        <td>${escapeHtml(row.signed_at)}</td>
        <td>${escapeHtml(row.authority_reference)}</td>
        <td><span title="${escapeHtml(row.evidence_sha256)}">${escapeHtml(row.evidence_sha256.slice(0,16))}…</span></td>
        <td>${reviewStatus}${reviewer}<br>${note}</td>
        <td>${actions}</td>
      </tr>`;
    }).join(""):'<tr><td colspan="9">برای نسخه جاری مدرک امضایی ثبت نشده است.</td></tr>';
  }catch(err){
    table.innerHTML=`<tr><td colspan="9">${escapeHtml(err.message)}</td></tr>`;
    toast(err.message);
  }
}
$("#contract-signature-form").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const company=(form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(form.elements.contract_id.value||0);
  if(!canManageSignatureEvidence(company)){
    const message="ثبت و بررسی شواهد امضا فقط برای مدیر یا مدیر ارشد مجاز است.";
    $("#contract-signature-result").textContent=message;
    return;
  }
  const signedInput=form.elements.signed_at.value;
  const signedAt=new Date(signedInput);
  const result=$("#contract-signature-result");
  if(!company||!contractId||!form.elements.evidence_document_id.value){
    result.textContent="شرکت، قرارداد و سند امضاشده را از جدول اسناد انتخاب کنید.";
    return;
  }
  if(!signedInput||Number.isNaN(signedAt.getTime())){
    result.textContent="تاریخ و زمان امضا معتبر نیست.";
    return;
  }
  const payload={
    signer_name:form.elements.signer_name.value.trim(),
    signer_capacity:form.elements.signer_capacity.value.trim(),
    authority_reference:form.elements.authority_reference.value.trim(),
    signing_method:form.elements.signing_method.value,
    signed_at:signedAt.toISOString(),
    evidence_document_id:form.elements.evidence_document_id.value
  };
  const submit=form.querySelector('button[type="submit"],button:not([type])');
  if(submit?.disabled)return;
  if(submit)submit.disabled=true;
  const scope="signature-evidence:"+company+":"+contractId+":"+payload.evidence_document_id;
  try{
    const idempotencyKey=await contractWorkflowIdempotencyKey(scope,{
      company_id:company,contract_id:contractId,...payload
    });
    const row=await request(`/api/contracts/${contractId}/signatures?company_id=${encodeURIComponent(company)}`,{
      method:"POST",
      headers:{"Idempotency-Key":idempotencyKey},
      body:JSON.stringify(payload)
    });
    clearContractWorkflowIdempotencyKey(scope);
    result.textContent="شاهد امضا برای نسخه "+row.version_number+
      " ثبت شد. وضعیت اعتبارسنجی: انجام نشده. SHA-256: "+row.evidence_sha256;
    form.elements.signer_name.value="";
    form.elements.signer_capacity.value="";
    form.elements.authority_reference.value="";
    form.elements.signed_at.value="";
    await Promise.all([loadContractSignatures(),loadContractArchiveReadiness()]);
    toast("شاهد امضا ثبت شد؛ اعتبار حقوقی یا رمزنگاری آن جداگانه باید بررسی شود.");
  }catch(err){
    result.textContent=err.message;
    toast(err.message);
  }finally{if(submit)submit.disabled=false;}
});
$("#refresh-contract-signatures").addEventListener("click",loadContractSignatures);
$("#check-contract-archive-readiness").addEventListener("click",async()=>{
  const readiness=await loadContractArchiveReadiness();
  if(readiness&&!readiness.ready)toast("موانع بایگانی در پنل کنترل آمادگی نمایش داده شده است.");
});
$("#archive-contract-from-readiness").addEventListener("click",async e=>{
  const button=e.currentTarget;
  if(button.disabled)return;
  const company=button.dataset.companyId||"";
  const contractId=Number(button.dataset.contractId||0);
  const requestVersion=contractArchiveReadinessRequestVersion;
  if(!isCurrentContractArchiveReadinessSelection(company,contractId)){
    button.classList.add("hidden");
    button.disabled=true;
    return;
  }
  button.disabled=true;
  try{
    // Re-check immediately before the write; the server and DB trigger also enforce the gate.
    const readiness=await fetchContractArchiveReadiness(contractId,company);
    if(requestVersion!==contractArchiveReadinessRequestVersion ||
       !isCurrentContractArchiveReadinessSelection(company,contractId) ||
       Number(readiness.contract_id)!==contractId)return;
    const alreadyArchived=readiness.blockers?.some(item=>item.code==="already_archived");
    if(!readiness.ready&&!alreadyArchived){
      renderContractArchiveReadiness(readiness);
      toast("شرایط بایگانی تغییر کرده است؛ موانع دوباره بررسی شدند.");
      return;
    }
    if(!window.confirm("آیا از بایگانی نسخه تأییدشده این قرارداد اطمینان دارید؟"))return;
    const archiveScope="archive:"+company+":"+contractId;
    const archiveKey=await contractWorkflowIdempotencyKey(archiveScope,{
      company_id:company,contract_id:contractId,action:"archive",
      current_version:Number(readiness.current_version),
      approved_version:readiness.approved_version==null?null:Number(readiness.approved_version)
    });
    await request("/api/contracts/"+contractId+"/transition?target=archived&company_id="+encodeURIComponent(company),{
      method:"POST",headers:{"Idempotency-Key":archiveKey}
    });
    clearContractWorkflowIdempotencyKey(archiveScope);
    $("#contract-workflow-result").textContent="قرارداد و نسخه تأییدشده آن بایگانی شد.";
    await Promise.all([loadContractArchiveReadiness(),loadContracts(),loadContractSignatures()]);
    toast("قرارداد با موفقیت بایگانی شد.");
  }catch(err){
    if(requestVersion===contractArchiveReadinessRequestVersion &&
       isCurrentContractArchiveReadinessSelection(company,contractId)){
      $("#contract-archive-readiness-summary").textContent=err.message;
      toast(err.message);
    }
  }finally{
    if(requestVersion===contractArchiveReadinessRequestVersion &&
       isCurrentContractArchiveReadinessSelection(company,contractId)){
      button.disabled=false;
    }
  }
});

$("#contract-signatures-table").addEventListener("click",e=>{
  const button=e.target.closest("[data-signature-login]");
  if(!button)return;
  $("#login-panel").classList.remove("hidden");
  $("#login-form").scrollIntoView({behavior:"smooth",block:"center"});
});
$("#contract-signature-form [name=company_id]").addEventListener("change",()=>{loadContractSignatures();loadContractArchiveReadiness();});
$("#contract-signature-form [name=contract_id]").addEventListener("change",()=>{loadContractSignatures();loadContractArchiveReadiness();});
$("#contract-signatures-table").addEventListener("click",async e=>{
  const button=e.target.closest("[data-signature-review]");
  if(!button)return;
  const decision=button.dataset.signatureReview;
  const decisionLabel=decision==="accepted"?"پذیرش":"رد";
  const reviewNote=window.prompt("شرح بررسی مستقل مدرک امضا را برای «"+decisionLabel+"» وارد کنید:");
  if(reviewNote===null)return;
  if(!reviewNote.trim()){
    toast("ثبت شرح بررسی الزامی است.");
    return;
  }
  const form=$("#contract-signature-form");
  const company=(button.dataset.signatureCompany||form.elements.company_id.value||activeCompanyId||"").trim();
  const contractId=Number(button.dataset.signatureContract||form.elements.contract_id.value||0);
  const evidenceId=button.dataset.evidenceId;
  const evidenceVersion=Number(button.dataset.evidenceVersion||0);
  const note=reviewNote.trim();
  const scope="signature-review:"+company+":"+contractId+":"+evidenceId;
  button.disabled=true;
  try{
    const key=await contractWorkflowIdempotencyKey(scope,{
      company_id:company,contract_id:contractId,evidence_id:evidenceId,
      evidence_version:evidenceVersion,decision,review_note:note
    });
    await request(
      `/api/contracts/${contractId}/signatures/${encodeURIComponent(evidenceId)}/review?company_id=${encodeURIComponent(company)}`,
      {method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify({decision,review_note:note})}
    );
    clearContractWorkflowIdempotencyKey(scope);
    await Promise.all([loadContractSignatures(),loadContractArchiveReadiness()]);
    toast("نتیجه بررسی مستقل ثبت شد.");
  }catch(err){toast(err.message)}
  finally{button.disabled=false;}
});

$("#refresh-contract-documents").addEventListener("click",loadContractDocuments);
$("#contract-document-form [name=company_id]").addEventListener("change",loadContractDocuments);
$("#contract-document-form [name=contract_id]").addEventListener("change",loadContractDocuments);
$("#contract-documents-table").addEventListener("click",async e=>{
  const signatureButton=e.target.closest("[data-signature-document]");
  if(signatureButton){
    const form=$("#contract-signature-form");
    form.elements.company_id.value=signatureButton.dataset.signatureCompany;
    form.elements.contract_id.value=signatureButton.dataset.signatureContract;
    form.elements.evidence_document_id.value=signatureButton.dataset.signatureDocument;
    $("#contract-signature-selected-document").textContent=
      "مدرک انتخاب‌شده: "+signatureButton.dataset.signatureFilename+
      " — نسخه "+signatureButton.dataset.signatureVersion;
    await loadContractSignatures();
    return;
  }
  const button=e.target.closest("[data-document-download]");
  if(!button)return;
  try{
    await downloadContractDocument(button.dataset.documentDownload,button.dataset.documentFilename);
  }catch(err){toast(err.message)}
});
