const state = { reportId: null, report: null };
const dom = { fileInput:document.getElementById("fileInput"), saveButton:document.getElementById("saveButton"), exportButton:document.getElementById("exportButton"), downloadLink:document.getElementById("downloadLink"), statusText:document.getElementById("statusText"), jsonEditor:document.getElementById("jsonEditor"), previewShell:document.getElementById("previewShell"), poster:document.getElementById("poster") };
const params = new URLSearchParams(location.search);
if (params.get("export") === "1" || window.STATIC_REPORT) document.body.classList.add("export-mode");

dom.fileInput.addEventListener("change", async()=>{ const file=dom.fileInput.files&&dom.fileInput.files[0]; if(!file)return; setStatus("正在解析…"); const form=new FormData(); form.append("file",file); try{const r=await fetch("/api/upload",{method:"POST",body:form});const p=await r.json();if(!p.ok)throw new Error(p.error||"上传失败");state.reportId=p.reportId;setReport(p.report);setStatus(`已解析：${file.name}`);}catch(e){setStatus(e.message||String(e),true);}});
dom.saveButton.addEventListener("click",async()=>{if(!state.reportId)return setStatus("请先上传文件。",true);try{const report=JSON.parse(dom.jsonEditor.value);const r=await fetch(`/api/report/${state.reportId}`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(report)});const p=await r.json();if(!p.ok)throw new Error(p.error||"保存失败");setReport(p.report);setStatus("校对内容已保存。");}catch(e){setStatus(e.message||String(e),true);}});
dom.exportButton.addEventListener("click",async()=>{if(!state.reportId)return setStatus("请先上传文件。",true);setStatus("正在导出 PNG…");try{const r=await fetch(`/api/report/${state.reportId}/export`,{method:"POST"});const p=await r.json();if(!p.ok)throw new Error(p.error||"导出失败");dom.downloadLink.href=p.url;dom.downloadLink.textContent="打开 PNG";setStatus("PNG 已导出。");}catch(e){setStatus(e.message||String(e),true);}});
window.addEventListener("resize",scalePoster);

function setReport(report){state.report=report;dom.jsonEditor.value=JSON.stringify(report,null,2);renderReport(report);scalePoster();window.__REPORT_READY=true;}
function renderReport(report){
  const meta=report.meta||{}, metrics=report.metrics||[], actions=report.fundActions||[], overview=report.actionOverview||{};
  const actual={
    reduce:actions.filter(row=>row.actionClass==="reduce").length,
    hold:actions.filter(row=>row.actionClass!=="reduce").length
  };
  text("title",meta.title||"基金组合诊断摘要");text("reportDate",meta.reportDate||"--");
  const ret=metrics[0]||{}, dd=metrics[1]||{}, count=metrics[2]||{};
  const currentFundCount=Math.max(num(count.value),actions.length);
  text("returnValue",ret.value||"--"); text("drawdownValue",dd.value||"--"); text("fundCountValue",`${currentFundCount}只基金`); text("scoredCount",actions.length);
  text("actionValue",`${actual.reduce}只调出 · ${actual.hold}只保留`); setWidth("returnBar",Math.min(100,Math.abs(num(ret.value))*3)); setWidth("drawdownBar",Math.min(100,Math.abs(num(dd.value))*3));
  text("summarySentence",`本组合共${currentFundCount}只基金：建议调出${actual.reduce}只、保留${actual.hold}只；下方逐只列明调出与保留依据。`);
  renderSwitchDecision(actions); text("riskNotice",report.riskNotice?` ${report.riskNotice}`:"");
}
function renderPortfolioChart(ret,dd,overview,totalActions){
  const total=Math.max(1,totalActions||0),weak=Math.round((overview.reduce||0)/total*100),good=Math.round((overview.hold||0)/total*100);
  text("portfolioReturnValue",ret.value||"--");text("portfolioDrawdownValue",dd.value||"--");
  setHeight("portfolioReturnColumn",Math.min(34,Math.max(5,Math.abs(num(ret.value))*1.8)));setHeight("portfolioDrawdownColumn",Math.min(34,Math.max(5,Math.abs(num(dd.value))*1.8)));
  const donut=document.getElementById("qualityDonut");donut.style.background=`conic-gradient(var(--green) 0 ${good}%,var(--red) ${good}% ${good+weak}%,#e3eaf1 ${good+weak}% 100%)`;
  text("qualityGoodValue",`${good}%`);text("qualityShareText",`优质 ${good}% · 弱势 ${weak}%`);
}
function renderScores(rows){
  const host=document.getElementById("scoreChart");
  host.innerHTML=rows.length?rows.slice(0,8).map(row=>{const score=Math.max(0,Math.min(100,num(row.score)));const nav=row.nav?`单位净值 ${esc(row.nav)}${row.navDate?`｜${esc(row.navDate)}`:""}`:"单位净值暂缺";const label=actionLabel(row.actionClass);return `<div class="score-row ${esc(row.actionClass)}"><div class="fund-label"><strong>${esc(shortName(row.fundName,16))}</strong><span>${esc(row.fundCode||"--")} · ${esc(row.style||"风格未提供")}</span></div><div class="bar-area"><div class="score-track"><i style="width:${score}%"></i><b style="left:${Math.max(4,Math.min(96,score))}%">${esc(row.score||"--")}</b><em class="threshold"></em></div><div class="reason-line"><span>${nav}</span><span>综合评价${esc(row.rating||"暂缺")}（${esc(row.score||"--")}分）｜${label}</span></div></div><div class="action-badge">${label}</div></div>`;}).join(""):`<div class="empty">未提取到基金评分数据</div>`;
}
function renderPortfolioEvidence(id,rows,tone){
  const items=(rows.length?rows:[tone==="strength"?"现有数据不足以确认组合优势":"现有数据不足以识别组合短板"]).slice(0,3);
  text(tone==="strength"?"strengthCount":"weaknessCount",`${items.length}项`);
  document.getElementById(id).innerHTML=items.map(reason=>`<article><b>${esc(evidenceToken(reason,tone))}</b><p>${esc(reason)}</p></article>`).join("");
}
function renderSwitchDecision(rows){
  const replace=rows.filter(row=>row.actionClass==="reduce"), keep=rows.filter(row=>row.actionClass!=="reduce"), watch=[];
  const total=Math.max(1,rows.length),reducePct=Math.round(replace.length/total*100),holdPct=Math.max(0,100-reducePct);
  const visibleCount=replace.length+keep.length;
  const extraWaffleRows=Math.max(0,Math.ceil(rows.length/15)-1);
  const posterHeight=990+visibleCount*190+extraWaffleRows*40;
  dom.poster.style.height=`${posterHeight}px`;
  text("replaceCount",`${replace.length}只`); text("keepCount",`${keep.length}只`); text("decisionRatio",`${replace.length} 调出 / ${keep.length} 保留`);
  const ordered=[...replace,...keep];document.getElementById("actionWaffle").innerHTML=(ordered.length?ordered:[{actionClass:"hold"}]).map(row=>`<i class="${row.actionClass==="reduce"?"reduce":"hold"}"><b>${row.actionClass==="reduce"?"×":"✓"}</b></i>`).join("");
  text("reducePercent",`${reducePct}%`);text("holdPercent",`${holdPct}%`);
  document.getElementById("replaceList").innerHTML=replace.length?replace.map(row=>decisionRow(row,"replace")).join(""):`<div class="switch-empty">无基金触发调出条件</div>`;
  document.getElementById("keepList").innerHTML=keep.length?keep.map(row=>decisionRow(row,"keep")).join(""):`<div class="switch-empty">无基金满足保留条件</div>`;
  const strip=document.getElementById("watchStrip"); strip.innerHTML=""; strip.style.display="none";
}
function decisionRow(row,type){const symbol=type==="replace"?"×":"✓",score=Math.max(0,Math.min(100,num(row.score))),navLow=Boolean(row.nav)&&num(row.nav)<1;return `<article class="fund-decision-row"><i>${symbol}</i><div class="fund-identity"><strong>${esc(row.fundName||"基金名称暂缺")}</strong></div><div class="fund-score"><label>综合评分 <b>${esc(row.score||"--")}</b></label><div><i style="width:${score}%"></i><em></em></div></div><div class="fund-nav"><span>单位净值</span><b>${esc(row.nav||"--")}</b><small>${row.nav?(navLow?"低于 1":"不低于 1"):"数据暂缺"}</small></div><strong class="fund-action">${type==="replace"?"调出":"保留"}</strong><p class="fund-reason"><b>${type==="replace"?"调出原因":"保留原因"}</b>：${esc(compactReason(row,type))}</p></article>`;}
function compactReason(row,type){
  const rating=String(row.rating||"暂缺"),score=num(row.score),parts=[],one=num(row.oneYearReturn),since=num(row.sinceInceptionReturn);
  if(type==="replace"){
    if(row.oneYearReturn&&row.sinceInceptionReturn){
      if(one>0&&since<0)parts.push(`近1年收益${row.oneYearReturn}，但成立以来收益${row.sinceInceptionReturn}，近期虽反弹，长期累计回报仍未转正`);
      else if(one<0&&since<0)parts.push(`近1年收益${row.oneYearReturn}、成立以来收益${row.sinceInceptionReturn}均为负，近期和长期表现都偏弱`);
      else parts.push(`近1年收益${row.oneYearReturn}、成立以来收益${row.sinceInceptionReturn}，但综合质量表现仍不稳定`);
    }else if(row.oneYearReturn)parts.push(`近1年收益${row.oneYearReturn}，结合当前综合评价，表现稳定性仍不足`);
    if(row.riskLevel)parts.push(`风险等级为${row.riskLevel}，净值波动对持有人的承受能力要求较高`);
    else if(["一般","稍差","较差","差"].some(x=>rating.includes(x)))parts.push(`综合评价${rating}，反映收益稳定性与风险控制仍偏弱`);
    if(!parts.length)parts.push(`综合评价${rating}、得分${row.score||"--"}，当前质量表现缺少持续性支撑`);
    return parts.slice(0,2).join("；");
  }
  if(row.oneYearReturn&&row.sinceInceptionReturn){
    if(one>0&&since>0)parts.push(`近1年收益${row.oneYearReturn}、成立以来收益${row.sinceInceptionReturn}均为正，近期与长期累计回报都有支撑`);
    else if(one>0&&since<0)parts.push(`近1年收益${row.oneYearReturn}已转正，但成立以来收益${row.sinceInceptionReturn}，仍需观察修复能否持续`);
    else parts.push(`近1年收益${row.oneYearReturn}、成立以来收益${row.sinceInceptionReturn}，表现仍需持续复核`);
  }else if(row.oneYearReturn)parts.push(`近1年收益${row.oneYearReturn}，阶段表现为组合提供正向贡献`);
  if(row.riskLevel)parts.push(`综合评价${rating}，风险等级为${row.riskLevel}，可作为${row.style||row.fundType||"现有"}配置保留并控制仓位`);
  else if(score>=75)parts.push(`综合评价${rating}，可作为${row.style||row.fundType||"现有"}配置继续持有并跟踪回撤`);
  return parts.slice(0,2).join("；")||"当前业绩与风险表现相对稳定，可继续持有并定期复核";
}
function evidenceToken(reason,tone){const value=String(reason||"").match(/-?\d+(?:\.\d+)?%|\d+只/);if(value)return value[0];if(String(reason).includes("低估"))return "低估";if(String(reason).includes("高估"))return "高估";return tone==="strength"?"正向":"风险";}
function decisionReason(row,type){
  const rating=String(row.rating||"暂缺"),score=num(row.score),navValue=num(row.nav),hasNav=Boolean(row.nav),navLow=hasNav&&navValue<1;
  const weakRating=["一般","稍差","较差","差"].some(label=>rating.includes(label));
  if(type==="replace"){
    const reasons=[];
    if(navLow)reasons.push(`单位净值${row.nav}低于1.0000阈值`);
    if(weakRating)reasons.push(`综合评价${rating}（${row.score||"--"}分），未达到良好等级`);
    return reasons.join("；")||"综合质量指标未达到组合保留标准";
  }
  const reasons=[];
  if(["优秀","良好"].some(label=>rating.includes(label)))reasons.push(`综合评价${rating}（${row.score||"--"}分），达到保留标准`);
  else if(score>=75)reasons.push(`综合得分${row.score}分，不低于75分参考线`);
  if(hasNav&&!navLow)reasons.push(`单位净值${row.nav}未触发低净值调出规则`);
  return reasons.join("；")||"当前质量指标未触发调出条件";
}
function actionLabel(cls){return cls==="reduce"?"建议调出":cls==="hold"?"建议保留":"持续观察";}
function renderIndustries(rows){const host=document.getElementById("industryChart"),max=Math.max(1,...rows.map(r=>num(r.equityWeight)));host.innerHTML=rows.length?rows.slice(0,6).map(row=>{const cls=row.ratingClass==="hot"?"hot":row.ratingClass==="cool"?"cool":"neutral";return `<div class="industry-row"><strong>${esc(row.industry)}</strong><div class="industry-track"><i class="${cls}" style="width:${Math.max(2,num(row.equityWeight)/max*100)}%"></i></div><b>${esc(row.equityWeight)}</b><span class="valuation ${cls}">${esc(row.valuation)}</span></div>`;}).join(""):`<div class="empty">未提取到行业数据</div>`;}
function renderOpportunities(rows){document.getElementById("opportunityList").innerHTML=rows.length?rows.slice(0,3).map((row,i)=>`<article><div class="opp-index">0${i+1}</div><div><span>${esc(row.action)} · ${esc(row.direction)}</span><h3>${esc(shortName(row.fundName,18))} <small>${esc(row.fundCode||"")}</small></h3><p>${esc(shortReason(row.reason,48))}</p></div></article>`).join(""):`<div class="empty">源报告未提供可核验的增配基金</div>`;}
function shortReason(value,max=42){const s=String(value||"").replace("。","；");return s.length>max?s.slice(0,max-1)+"…":s;} function shortName(v,max){const s=String(v||"");return s.length>max?s.slice(0,max-1)+"…":s;}
function num(v){const m=String(v||"").match(/-?\d+(?:\.\d+)?/);return m?Number(m[0]):0;} function setWidth(id,v){document.getElementById(id).style.width=`${v}%`;} function setHeight(id,v){document.getElementById(id).style.height=`${v}px`;}
function text(id,v){const n=document.getElementById(id);if(n)n.textContent=v==null?"":String(v);} function setStatus(m,e=false){dom.statusText.textContent=m;dom.statusText.className=e?"error":"";}
function scalePoster(){if(document.body.classList.contains("export-mode"))return;const s=Math.min(1,Math.max(320,dom.previewShell.clientWidth-24)/1080);const h=dom.poster.offsetHeight||1920;dom.poster.style.transform=`scale(${s})`;dom.poster.style.marginBottom=`${h*s-h}px`;}
function esc(v){return String(v==null?"":v).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;");}
if(window.STATIC_REPORT){state.reportId=window.STATIC_REPORT.id||"static";setReport(window.STATIC_REPORT);}else{window.__REPORT_READY=true;renderReport({});scalePoster();}
