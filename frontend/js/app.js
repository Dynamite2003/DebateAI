const API_BASE = "/api";
let currentDebateId = null;
let eventSource = null;
let selectedRounds = 2;
let reportContent = "";
let votes = [];
let llmOptions = [];
let audienceCount = 0;
let totalDebateTasks = 0;
let completedTasks = 0;
let renderedOutputIds = new Set();
let currentRoundTab = "all";
let debatePhases = [];
let phaseLabels = {};
let lastMessagePhase = null;
let lastMessageRole = null;
let totalVoters = 0;
let currentVoteRound = -1;
let debateStage = "";
let debateStageTimer = null;

if (typeof marked !== "undefined") { marked.setOptions({ breaks: true, gfm: true }); }

const AUDIENCE_NAMES = ["Alice", "Bob", "Charlie", "David", "Eve", "Frank", "Grace", "Henry"];

function init() {
    loadPresets();
    bindRounds();
    loadLLMOptions();
}

function applyGlobalApi() {
    const key = document.getElementById("globalApiKey").value.trim();
    const base = document.getElementById("globalBaseUrl").value.trim();
    if (!key) { alert("请输入 API Key"); return; }
    document.getElementById("proApiKey").value = key;
    document.getElementById("oppApiKey").value = key;
    if (base) {
        document.getElementById("proBaseUrl").value = base;
        document.getElementById("oppBaseUrl").value = base;
    }
    document.querySelectorAll(".aud-key").forEach(el => el.value = key);
    document.querySelectorAll(".aud-base").forEach(el => el.value = base);
}

function loadLLMOptions() {
    fetch(`${API_BASE}/llm/options`).then(r => r.json()).then(data => {
        llmOptions = data.options;
        populateSelect("proModelSelect", llmOptions);
        populateSelect("oppModelSelect", llmOptions);
        if (data.defaultApiKey) document.getElementById("globalApiKey").value = data.defaultApiKey;
        if (data.defaultBaseUrl) document.getElementById("globalBaseUrl").value = data.defaultBaseUrl;
        applyGlobalApi();
        addAudience(); addAudience(); addAudience();
    }).catch(() => {});
}

function populateSelect(id, options) {
    const sel = document.getElementById(id);
    options.forEach(o => {
        const opt = document.createElement("option");
        opt.value = o.id; opt.textContent = o.name;
        opt.dataset.model = o.model; opt.dataset.baseUrl = o.base_url;
        sel.appendChild(opt);
    });
}

function onLLMSelect(prefix) {
    const sel = document.getElementById(`${prefix}ModelSelect`);
    const opt = sel.selectedOptions[0];
    if (opt && opt.dataset.baseUrl) document.getElementById(`${prefix}BaseUrl`).value = opt.dataset.baseUrl;
}

function loadPresets() {
    fetch(`${API_BASE}/topics/presets`).then(r => r.json()).then(data => {
        document.getElementById("presetTags").innerHTML = data.topics
            .map(t => `<span class="preset-tag" onclick="document.getElementById('topicInput').value='${t.topic}'">${t.topic}</span>`).join("");
    }).catch(() => {});
}

function bindRounds() {
    document.querySelectorAll(".round-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            document.querySelectorAll(".round-btn").forEach(b => b.classList.remove("active"));
            btn.classList.add("active"); selectedRounds = parseInt(btn.dataset.rounds);
        });
    });
}

function addAudience() {
    if (audienceCount >= 8) return;
    const idx = audienceCount++;
    const name = AUDIENCE_NAMES[idx] || `评委${idx + 1}`;
    const list = document.getElementById("audienceList");
    const div = document.createElement("div");
    div.className = "audience-item"; div.id = `audience-${idx}`;
    div.innerHTML = `
        <span class="audience-dot"></span>
        <span style="font-weight:600;font-size:14px;white-space:nowrap;">${name}</span>
        <select class="llm-select aud-model" data-idx="${idx}"><option value="">-- 模型 --</option></select>
        <input type="password" class="llm-input aud-key" data-idx="${idx}" placeholder="API Key">
        <input type="text" class="llm-input aud-base" data-idx="${idx}" placeholder="Base URL">
        <button class="btn-remove" onclick="removeAudience(${idx})">✕</button>
    `;
    list.appendChild(div);
    const sel = div.querySelector(".aud-model");
    llmOptions.forEach(o => {
        const opt = document.createElement("option");
        opt.value = o.id; opt.textContent = o.name;
        opt.dataset.model = o.model; opt.dataset.baseUrl = o.base_url;
        sel.appendChild(opt);
    });
    sel.addEventListener("change", function() {
        const opt = this.selectedOptions[0];
        if (opt && opt.dataset.baseUrl) div.querySelector(".aud-base").value = opt.dataset.baseUrl;
    });
    const gKey = document.getElementById("globalApiKey")?.value?.trim();
    const gBase = document.getElementById("globalBaseUrl")?.value?.trim();
    if (gKey) div.querySelector(".aud-key").value = gKey;
    if (gBase) div.querySelector(".aud-base").value = gBase;
}

function removeAudience(idx) { const el = document.getElementById(`audience-${idx}`); if (el) el.remove(); }

function getLLMConfig(prefix) {
    const sel = document.getElementById(`${prefix}ModelSelect`);
    const opt = sel.selectedOptions[0];
    return { model: opt ? (opt.dataset.model || opt.value) : "", apiKey: document.getElementById(`${prefix}ApiKey`).value.trim(), baseUrl: document.getElementById(`${prefix}BaseUrl`).value.trim(), name: opt ? opt.textContent : "" };
}

function getAudiences() {
    const result = [];
    document.querySelectorAll(".audience-item").forEach(el => {
        const name = el.querySelectorAll("span")[1].textContent;
        const sel = el.querySelector(".aud-model");
        const opt = sel.selectedOptions[0];
        result.push({ name, model: opt ? (opt.dataset.model || opt.value) : "", apiKey: el.querySelector(".aud-key").value.trim(), baseUrl: el.querySelector(".aud-base").value.trim() });
    });
    return result;
}

function startDebate() {
    const topic = document.getElementById("topicInput").value.trim();
    if (!topic) { document.getElementById("topicInput").focus(); return; }
    const pro = getLLMConfig("pro");
    const opp = getLLMConfig("opp");
    const audiences = getAudiences().filter(a => a.model && a.apiKey);
    if (!pro.model || !pro.apiKey) { alert("请配置正方 LLM"); return; }
    if (!opp.model || !opp.apiKey) { alert("请配置反方 LLM"); return; }
    if (audiences.length === 0) { alert("请至少配置1位观众评委"); return; }

    showLoading(true);
    fetch(`${API_BASE}/debates`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, rounds: selectedRounds, proponent_llm: pro, opponent_llm: opp, audiences, enable_search: document.getElementById("enableSearch").checked }),
    }).then(r => r.json()).then(data => {
        showLoading(false);
        if (data.error) { alert(data.error); return; }
        currentDebateId = data.id;
        const nAud = audiences.length;
        totalVoters = nAud;
        totalDebateTasks = 3 + selectedRounds * 3 + 2 + nAud * 2;
        completedTasks = 0; votes = []; reportContent = "";
        renderedOutputIds = new Set(); debatePhases = []; currentRoundTab = "all";
        lastMessagePhase = null; lastMessageRole = null; currentVoteRound = -1;
        debateStage = ""; currentStageOverride = null;
        document.getElementById("inputSection").classList.add("hidden");
        showDebateUI(data, pro.name, opp.name);
        connectSSE(data.id);
    }).catch(err => { showLoading(false); alert("创建失败：" + err.message); });
}

function showDebateUI(debate, proName, oppName) {
    document.getElementById("arenaSection").classList.remove("hidden");
    document.getElementById("currentTopic").textContent = debate.topic;
    document.getElementById("proMessages").innerHTML = "";
    document.getElementById("oppMessages").innerHTML = "";
    document.getElementById("resultMessages").innerHTML = "";
    document.getElementById("voterCards").innerHTML = "";
    document.getElementById("finalVoteCards").innerHTML = "";
    document.getElementById("resultMessages").innerHTML = "";
    document.getElementById("arenaSummary").classList.add("hidden");
    document.getElementById("roundTabs").innerHTML = "";
    document.getElementById("proModelLabel").textContent = proName || debate.proponent_llm || "";
    document.getElementById("oppModelLabel").textContent = oppName || debate.opponent_llm || "";
    resetGauge();
    resetVerdict();
    updateProgress("正在启动辩论...");
}

function resetGauge() {
    document.getElementById("gaugeFillPro").style.width = "50%";
    document.getElementById("gaugeScore").innerHTML = '<span class="pro-num">0</span> : <span class="opp-num">0</span>';
}

function resetVerdict() {
    document.getElementById("voteVerdict").className = "vote-verdict";
    document.getElementById("voteVerdict").innerHTML = '<div class="verdict-waiting">等待投票结果...</div>';
}

function getPhaseLabel(phase) {
    const labels = { research: "情报", summary: "总结", report: "分析" };
    if (labels[phase]) return labels[phase];
    if (phase && phase.startsWith("round_")) return `R${phase.replace("round_", "")}`;
    return phase;
}

function buildRoundTabs() {
    const tabs = document.getElementById("roundTabs");
    let html = '<button class="round-tab active" onclick="switchTab(\'all\', this)">全部</button>';
    html += '<button class="round-tab" onclick="switchTab(\'research\', this)">情报</button>';
    debatePhases.forEach(p => {
        html += `<button class="round-tab" onclick="switchTab('${p}', this)">${getPhaseLabel(p)}</button>`;
    });
    html += '<button class="round-tab" onclick="switchTab(\'summary\', this)">总结</button>';
    tabs.innerHTML = html;
}

function switchTab(tab, btn) {
    currentRoundTab = tab;
    document.querySelectorAll(".round-tab").forEach(t => t.classList.remove("active"));
    if (btn) btn.classList.add("active");
    filterMessages();
}

function filterMessages() {
    document.querySelectorAll(".msg-card[data-phase]").forEach(card => {
        if (currentRoundTab === "all") { card.style.display = ""; return; }
        const phase = card.dataset.phase;
        if (currentRoundTab === "research" && phase === "research") card.style.display = "";
        else if (currentRoundTab === "summary" && (phase === "summary" || phase === "report")) card.style.display = "";
        else if (phase === currentRoundTab) card.style.display = "";
        else card.style.display = "none";
    });
}

function showStepIndicator(data) {
    const agent = data.agent || "";
    const text = data.text || "";
    const side = agent.includes("正方") ? "pro" : agent.includes("反方") ? "opp" : "neutral";
    const container = side === "pro" ? document.getElementById("proMessages")
        : side === "opp" ? document.getElementById("oppMessages")
        : document.getElementById("resultMessages");

    let indicator = container.querySelector(".typing-indicator");
    if (!indicator) {
        indicator = document.createElement("div");
        indicator.className = "typing-indicator";
        container.appendChild(indicator);
    }
    const actionLabel = text.includes("Search") || text.includes("search") ? "正在搜索资料..."
        : text.length > 0 ? "正在思考..."
        : "正在生成回复...";
    indicator.innerHTML = `<span class="typing-dots"><span></span><span></span><span></span></span> ${actionLabel}`;
    indicator.dataset.side = side;
    container.scrollTop = container.scrollHeight;
}

function removeStepIndicators() {
    document.querySelectorAll(".typing-indicator").forEach(el => el.remove());
}

function connectSSE(id) {
    if (eventSource) eventSource.close();
    eventSource = new EventSource(`${API_BASE}/stream/${id}`);
    eventSource.onmessage = e => { try { handleSSEData(JSON.parse(e.data)); } catch(err) {} };
    eventSource.onerror = () => { if (eventSource) { eventSource.close(); eventSource = null; } };
}

function handleSSEData(data) {
    if (data.type === "debate_completed") { onDebateCompleted(); return; }
    if (data.type === "debate_error") { onDebateError(data.error); return; }
    if (data.type === "step") { showStepIndicator(data); return; }
    if (data.type === "vote" && data.vote) {
        const voteId = data.vote.id;
        if (voteId && renderedOutputIds.has("vote_" + voteId)) return;
        if (voteId) renderedOutputIds.add("vote_" + voteId);
        votes.push(data.vote);
        currentVoteRound = data.vote.round_num;
        completedTasks++;
        if (currentVoteRound === 0) setStage("initial_vote");
        else setStage("final_vote");
        renderVotes();
        return;
    }
    if (data.agent_role) {
        const outputId = data.id;
        if (outputId && renderedOutputIds.has(outputId)) return;
        if (outputId) renderedOutputIds.add(outputId);
        lastMessagePhase = data.phase;
        lastMessageRole = data.agent_role;
        autoSetStage(data);
        addMessage(data); completedTasks++;
        updateProgress();
    }
}

function addMessage(data) {
    removeStepIndicators();
    const phase = data.phase || "unknown";
    const phaseKey = phase.startsWith("round_") ? phase : phase;

    if (!debatePhases.includes(phaseKey) && phaseKey.startsWith("round_")) {
        debatePhases.push(phaseKey);
        buildRoundTabs();
    }

    const side = getSide(data.agent_role);
    const container = getTargetContainer(side);
    if (!container) return;

    const sideClass = side === "pro" ? "is-pro" : side === "opp" ? "is-opp" : "is-neutral";
    const nameClass = side === "pro" ? "pro" : side === "opp" ? "opp" : "neutral";
    const phaseTagClass = side === "neutral" ? "neutral" : side;

    const card = document.createElement("div");
    card.className = `msg-card ${sideClass}`;
    card.dataset.phase = phaseKey;
    card.innerHTML = `
        <div class="msg-phase-tag ${phaseTagClass}">${getPhaseLabel(phase)}</div>
        <div class="msg-name ${nameClass}">${escapeHtml(data.agent_name)}</div>
        <div class="msg-body">${renderMarkdown(data.content)}</div>
        <div class="msg-time">${formatTime(data.created_at)}</div>
    `;
    container.appendChild(card);

    if (data.agent_role === "analyst" && data.phase === "report") {
        reportContent = data.content;
    }

    if (currentRoundTab !== "all") filterMessages();
    container.scrollTop = container.scrollHeight;
}

function getSide(role) {
    if (role === "proponent") return "pro";
    if (role === "opponent") return "opp";
    return "neutral";
}

function getTargetContainer(side) {
    if (side === "pro") return document.getElementById("proMessages");
    if (side === "opp") return document.getElementById("oppMessages");
    document.getElementById("arenaSummary").classList.remove("hidden");
    return document.getElementById("resultMessages");
}

function renderVotes() {
    const leftContainer = document.getElementById("voterCards");
    const rightContainer = document.getElementById("finalVoteCards");
    const rounds = new Set();
    const voters = new Map();
    votes.forEach(v => {
        rounds.add(v.round_num);
        if (!voters.has(v.voter_name)) voters.set(v.voter_name, {});
        voters.get(v.voter_name)[v.round_num] = v;
    });
    const roundList = [...rounds].sort((a, b) => a - b);
    const lastRound = roundList.length > 0 ? roundList[roundList.length - 1] : -1;
    const firstRound = roundList.length > 0 ? roundList[0] : -1;
    const hasFinal = lastRound > 0;

    const initialTotals = { pro: 0, con: 0 };
    const finalTotals = { pro: 0, con: 0 };

    let leftHtml = "";
    let rightHtml = "";

    voters.forEach((roundsData, name) => {
        const initV = roundsData[0];
        const finalV = hasFinal ? roundsData[lastRound] : null;

        // LEFT: initial vote (round 0) with reasoning
        if (initV) {
            initialTotals.pro += initV.pro_votes;
            initialTotals.con += initV.con_votes;
            const pct = Math.round(initV.pro_votes / 10 * 100);
            leftHtml += `<div class="voter-card">
                <div class="voter-card-header">
                    <span class="voter-card-name">${escapeHtml(initV.voter_name)}</span>
                    <span class="voter-card-llm">${escapeHtml(initV.voter_llm)}</span>
                </div>
                <div class="voter-card-scores">
                    <span class="pro">${initV.pro_votes}</span>
                    <div class="voter-card-bar"><div class="voter-card-bar-fill" style="width:${pct}%"></div></div>
                    <span class="opp">${initV.con_votes}</span>
                </div>
                <div class="voter-card-reasoning">${renderMarkdown(initV.reasoning)}</div>
            </div>`;
        }

        // RIGHT: final vote with reasoning + swing
        if (finalV) {
            finalTotals.pro += finalV.pro_votes;
            finalTotals.con += finalV.con_votes;
            const pct = Math.round(finalV.pro_votes / 10 * 100);
            let swingLine = "";
            if (initV) {
                const swing = finalV.pro_votes - initV.pro_votes;
                const cls = swing > 0 ? "swing-up" : swing < 0 ? "swing-down" : "swing-neutral";
                const label = swing > 0 ? `正方+${swing}` : swing < 0 ? `反方+${Math.abs(swing)}` : "持平";
                swingLine = `<div class="final-vote-swing ${cls}">摇摆: ${label}</div>`;
            }
            rightHtml += `<div class="final-vote-card">
                <div class="final-vote-card-header">
                    <span class="final-vote-card-name">${escapeHtml(finalV.voter_name)}</span>
                    <span class="final-vote-card-llm">${escapeHtml(finalV.voter_llm)}</span>
                </div>
                <div class="final-vote-scores">
                    <span class="pro">${finalV.pro_votes}</span>
                    <div class="final-vote-bar"><div class="final-vote-bar-fill" style="width:${pct}%"></div></div>
                    <span class="opp">${finalV.con_votes}</span>
                </div>
                ${swingLine}
                <div class="final-vote-reasoning">${renderMarkdown(finalV.reasoning)}</div>
            </div>`;
        }
    });

    leftContainer.innerHTML = leftHtml;
    leftContainer.querySelectorAll(".voter-card-reasoning").forEach(el => {
        el.addEventListener("click", () => el.closest(".voter-card").classList.toggle("expanded"));
    });

    rightContainer.innerHTML = rightHtml;
    rightContainer.querySelectorAll(".final-vote-reasoning").forEach(el => {
        el.addEventListener("click", () => el.closest(".final-vote-card").classList.toggle("expanded"));
    });

    // Update left gauge (initial)
    if (initialTotals.pro + initialTotals.con > 0) {
        const iPct = Math.round(initialTotals.pro / (initialTotals.pro + initialTotals.con) * 100);
        document.getElementById("gaugeFillPro").style.width = `${iPct}%`;
        document.getElementById("gaugeScore").innerHTML = `<span class="pro-num">${initialTotals.pro}</span> : <span class="opp-num">${initialTotals.con}</span>`;
    }

    // Update right gauge (final) + verdict
    if (hasFinal && finalTotals.pro + finalTotals.con > 0) {
        const fPct = Math.round(finalTotals.pro / (finalTotals.pro + finalTotals.con) * 100);
        document.getElementById("finalGaugeFillPro").style.width = `${fPct}%`;
        document.getElementById("finalGaugeScore").innerHTML = `<span class="pro-num">${finalTotals.pro}</span> : <span class="opp-num">${finalTotals.con}</span>`;

        const swing = finalTotals.pro - initialTotals.pro;
        const verdict = document.getElementById("voteVerdict");
        const cls = swing > 0 ? "winner-pro" : swing < 0 ? "winner-con" : "winner-tie";
        verdict.className = `vote-verdict ${cls}`;
        if (swing > 0) verdict.innerHTML = `<h3 style="color:var(--pro)">正方 WINS</h3><p>票数摇摆: +${swing}</p>`;
        else if (swing < 0) verdict.innerHTML = `<h3 style="color:var(--opp)">反方 WINS</h3><p>票数摇摆: +${Math.abs(swing)}</p>`;
        else verdict.innerHTML = `<h3 style="color:var(--accent)">DRAW</h3><p>票数持平</p>`;
    }
}

function autoSetStage(data) {
    const phase = data.phase;
    const role = data.agent_role;
    if (phase === "research") {
        setStage("research");
    } else if (phase && phase.startsWith("round_")) {
        const r = parseInt(phase.replace("round_", ""));
        const cn = ["零","一","二","三","四","五"][r] || r;
        if (role === "proponent") setStage(`debate_r${r}`, `${cn}轮辩驳 · 正方发言`);
        else if (role === "opponent") setStage(`debate_r${r}`, `${cn}轮辩驳 · 反方反驳`);
        else setStage(`debate_r${r}`, `${cn}轮辩驳`);
    } else if (phase === "summary") {
        setStage("summary");
    }
}

const STAGE_LABELS = {
    "initial_vote": "观众思考投票中...",
    "research": "辩手准备中...",
    "debate_r1": "第一轮辩驳",
    "debate_r2": "第二轮辩驳",
    "debate_r3": "第三轮辩驳",
    "final_vote": "观众思考投票中...",
    "summary": "主席总结",
};

const STAGE_HINTS = {
    "initial_vote": "接下来：辩手准备",
    "research": "接下来：第一轮辩驳",
    "debate_r1": null,
    "debate_r2": null,
    "debate_r3": null,
    "final_vote": "接下来：主席总结",
    "summary": null,
};

let currentStageOverride = null;

function setStage(stage, labelOverride) {
    debateStage = stage;
    currentStageOverride = labelOverride || null;
    updateProgress();
}

function getStageLabel() {
    if (currentStageOverride) return currentStageOverride;
    return STAGE_LABELS[debateStage] || "准备中...";
}

function getStageHint() {
    if (debateStage && debateStage.startsWith("debate_r")) {
        const r = parseInt(debateStage.replace("debate_r", ""));
        if (r < selectedRounds) return `接下来：${["零","一","二","三","四","五"][r+1] || r+1}轮辩驳`;
        if (r === selectedRounds) return "接下来：观众最终投票";
        return null;
    }
    return STAGE_HINTS[debateStage] || null;
}

function getStageIcon() {
    if (debateStage === "initial_vote" || debateStage === "final_vote") return "🗳";
    if (debateStage === "research") return "🔍";
    if (debateStage && debateStage.startsWith("debate_r")) return "⚔";
    if (debateStage === "summary") return "⚖";
    return "⏳";
}

function updateProgress(label) {
    const pct = totalDebateTasks > 0 ? Math.round(completedTasks / totalDebateTasks * 100) : 0;
    const fill = document.getElementById("progressFill");
    fill.style.width = `${pct}%`;

    const bar = document.getElementById("globalProgress");
    bar.className = "global-progress";

    const desc = label || getStageLabel();
    const hint = getStageHint();
    const icon = getStageIcon();
    const dots = '<span class="dot"></span><span class="dot"></span><span class="dot"></span>';

    if (pct > 0 && pct < 100) fill.classList.add("animating");
    else fill.classList.remove("animating");

    const stageLabel = debateStage ? ` data-stage="${debateStage}"` : "";
    let html = `<span class="progress-icon">${icon}</span><span class="dot"></span><span class="dot"></span><span class="dot"></span><span class="progress-text-main">${desc}`;
    if (hint) html += ` <span class="progress-hint">— ${hint}</span>`;
    html += `</span><span class="progress-pct">${pct}%</span>`;

    document.getElementById("progressLabel").innerHTML = html;
}

function onDebateCompleted() {
    if (eventSource) { eventSource.close(); eventSource = null; }
    document.getElementById("statusBadge").className = "status-badge completed";
    document.getElementById("statusBadge").textContent = "论战结束";
    completedTasks = totalDebateTasks;
    const bar = document.getElementById("globalProgress");
    bar.className = "global-progress completed";
    document.getElementById("progressFill").style.width = "100%";
    document.getElementById("progressFill").classList.remove("animating");
    document.getElementById("progressLabel").innerHTML = "辩论结束";
    if (reportContent) showReport(reportContent);
}

function onDebateError(error) {
    if (eventSource) { eventSource.close(); eventSource = null; }
    document.getElementById("statusBadge").className = "status-badge failed";
    document.getElementById("statusBadge").textContent = "失败";
    const bar = document.getElementById("globalProgress");
    bar.className = "global-progress failed";
    document.getElementById("progressFill").classList.remove("animating");
    document.getElementById("progressLabel").innerHTML = "辩论失败";
    const c = document.getElementById("resultMessages");
    const card = document.createElement("div"); card.className = "msg-card is-opp";
    card.dataset.phase = "error";
    card.innerHTML = `<div class="msg-name opp">系统错误</div><div class="msg-body">${escapeHtml(error || "未知错误")}</div>`;
    c.appendChild(card);
}

function showReport(content) {
    document.getElementById("arenaSummary").classList.remove("hidden");
}

function copyReport() { navigator.clipboard.writeText(reportContent).then(() => alert("已复制")); }
function downloadReport() {
    const b = new Blob([reportContent], { type: "text/markdown;charset=utf-8" });
    const u = URL.createObjectURL(b); const a = document.createElement("a");
    a.href = u; a.download = `ronpa-${currentDebateId}.md`; a.click(); URL.revokeObjectURL(u);
}

function newDebate() {
    if (eventSource) { eventSource.close(); eventSource = null; }
    currentDebateId = null; completedTasks = 0; votes = []; reportContent = "";
    renderedOutputIds = new Set(); debatePhases = []; currentRoundTab = "all";
    document.getElementById("arenaSection").classList.add("hidden");
    document.getElementById("inputSection").classList.remove("hidden");
    document.getElementById("topicInput").value = "";
}

function toggleHistory() {
    const s = document.getElementById("sidebar"); const o = document.getElementById("sidebarOverlay");
    if (s.classList.contains("hidden")) { s.classList.remove("hidden"); o.classList.remove("hidden"); loadHistory(); }
    else { s.classList.add("hidden"); o.classList.add("hidden"); }
}

function loadHistory() {
    fetch(`${API_BASE}/debates`).then(r => r.json()).then(data => {
        const list = document.getElementById("historyList");
        if (!data.debates?.length) { list.innerHTML = '<p style="padding:20px;color:var(--text-muted);text-align:center">暂无记录</p>'; return; }
        list.innerHTML = data.debates.map(d => `
            <div class="history-item" onclick="viewDebate(${d.id})">
                <div class="history-topic">${escapeHtml(d.topic)}</div>
                <div class="history-meta">
                    <span class="history-status ${d.status}">${d.status === "completed" ? "完成" : d.status === "running" ? "进行中" : d.status === "failed" ? "失败" : "等待"}</span>
                    <span>${d.rounds}回合</span>
                </div>
            </div>`).join("");
    }).catch(() => {});
}

function viewDebate(id) {
    toggleHistory(); showLoading(true);
    fetch(`${API_BASE}/debates/${id}`).then(r => r.json()).then(data => {
        showLoading(false);
        currentDebateId = data.id; selectedRounds = data.rounds;
        const nAud = (data.audiences || []).length || 3;
        totalVoters = nAud;
        totalDebateTasks = 3 + data.rounds * 3 + 2 + nAud * 2;
        completedTasks = 0; votes = data.votes || []; reportContent = "";
        renderedOutputIds = new Set(); debatePhases = []; currentRoundTab = "all";
        lastMessagePhase = null; lastMessageRole = null; currentVoteRound = -1;
        debateStage = ""; currentStageOverride = null;
        document.getElementById("inputSection").classList.add("hidden");
        showDebateUI(data);
        if (data.status === "running") {
            connectSSE(data.id);
        } else {
            data.outputs.forEach(o => { addMessage(o); completedTasks++; });
            updateProgress();
            if (votes.length) renderVotes();
            if (data.status === "completed") onDebateCompleted();
            else if (data.status === "failed") {
                document.getElementById("statusBadge").className = "status-badge failed";
                document.getElementById("statusBadge").textContent = "失败";
            }
        }
        if (data.status === "completed") {
            document.getElementById("statusBadge").className = "status-badge completed";
            document.getElementById("statusBadge").textContent = "论战结束";
        }
    }).catch(err => { showLoading(false); alert("加载失败：" + err.message); });
}

function showLoading(show) { document.getElementById("loadingOverlay").classList.toggle("hidden", !show); }
function escapeHtml(t) { if (!t) return ""; const d = document.createElement("div"); d.textContent = t; return d.innerHTML; }
function renderMarkdown(t) { if (!t) return ""; try { return marked.parse(t); } catch { return escapeHtml(t).replace(/\n/g, "<br>"); } }
function formatTime(s) { if (!s) return ""; try { return new Date(s).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" }); } catch { return ""; } }

document.addEventListener("DOMContentLoaded", init);
document.getElementById("topicInput").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); startDebate(); } });

function toggleTheme() {
    const html = document.documentElement;
    const current = html.getAttribute("data-theme");
    const next = current === "light" ? "dark" : "light";
    html.setAttribute("data-theme", next);
    localStorage.setItem("ronpa-theme", next);
    document.getElementById("themeToggle").textContent = next === "light" ? "☀️" : "🌙";
}
(function() {
    const saved = localStorage.getItem("ronpa-theme");
    if (saved) {
        document.documentElement.setAttribute("data-theme", saved);
        document.addEventListener("DOMContentLoaded", () => {
            const btn = document.getElementById("themeToggle");
            if (btn) btn.textContent = saved === "light" ? "☀️" : "🌙";
        });
    }
})();
