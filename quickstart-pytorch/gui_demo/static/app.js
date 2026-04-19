const els = {
  runForm: document.getElementById("runForm"),
  datasetSelect: document.getElementById("datasetSelect"),
  strategySelect: document.getElementById("strategySelect"),
  clientsSelect: document.getElementById("clientsSelect"),
  modeSelect: document.getElementById("modeSelect"),
  roundsInput: document.getElementById("roundsInput"),
  epochsInput: document.getElementById("epochsInput"),
  lrInput: document.getElementById("lrInput"),
  lognSelect: document.getElementById("lognSelect"),
  decryptModeSelect: document.getElementById("decryptModeSelect"),
  backendInput: document.getElementById("backendInput"),
  stopBtn: document.getElementById("stopBtn"),
  refreshBtn: document.getElementById("refreshBtn"),
  commandBox: document.getElementById("commandBox"),
  messageBox: document.getElementById("messageBox"),
  runStatePill: document.getElementById("runStatePill"),
  progressBadge: document.getElementById("progressBadge"),
  flowTrack: document.getElementById("flowTrack"),
  frameworkDiagram: document.getElementById("frameworkDiagram"),
  serviceFlowTrack: document.getElementById("serviceFlowTrack"),
  roundSelect: document.getElementById("roundSelect"),
  roundPrevBtn: document.getElementById("roundPrevBtn"),
  roundNextBtn: document.getElementById("roundNextBtn"),
  roundHint: document.getElementById("roundHint"),
  stageTitle: document.getElementById("stageTitle"),
  stageTag: document.getElementById("stageTag"),
  stageRoundTag: document.getElementById("stageRoundTag"),
  stageDesc: document.getElementById("stageDesc"),
  stageMetrics: document.getElementById("stageMetrics"),
  stageRaw: document.getElementById("stageRaw"),
  serviceStageTitle: document.getElementById("serviceStageTitle"),
  serviceStageTag: document.getElementById("serviceStageTag"),
  serviceStageRoundTag: document.getElementById("serviceStageRoundTag"),
  serviceStageDesc: document.getElementById("serviceStageDesc"),
  serviceStageMetrics: document.getElementById("serviceStageMetrics"),
  serviceStageRaw: document.getElementById("serviceStageRaw"),
  kpiAcc: document.getElementById("kpiAcc"),
  kpiLoss: document.getElementById("kpiLoss"),
  kpiAgg: document.getElementById("kpiAgg"),
  kpiDec: document.getElementById("kpiDec"),
  kpiComm: document.getElementById("kpiComm"),
  kpiKeyMem: document.getElementById("kpiKeyMem"),
  trendAcc: document.getElementById("trendAcc"),
  trendLoss: document.getElementById("trendLoss"),
  kmMode: document.getElementById("kmMode"),
  kmDecrypt: document.getElementById("kmDecrypt"),
  kmSlots: document.getElementById("kmSlots"),
  kmParticipants: document.getElementById("kmParticipants"),
  kmIds: document.getElementById("kmIds"),
  kmEstimate: document.getElementById("kmEstimate"),
  kmSecure: document.getElementById("kmSecure"),
  eventsBox: document.getElementById("eventsBox"),
  logOutput: document.getElementById("logOutput"),
  replaySelect: document.getElementById("replaySelect"),
  replayLoadBtn: document.getElementById("replayLoadBtn"),
  replayClearBtn: document.getElementById("replayClearBtn"),
  replayRefreshBtn: document.getElementById("replayRefreshBtn"),
  replayMeta: document.getElementById("replayMeta"),
  replayCount: document.getElementById("replayCount"),
};

const BACKEND_STAGE_ORDER = ["init", "train", "encrypt", "aggregate", "decrypt", "evaluate", "cleanup"];

const STAGE_META = {
  init: {
    title: "初始化系统",
    desc: "完成当前阶段系统准备。",
  },
  train: {
    title: "训练执行",
    desc: "执行本轮训练与参数更新。",
  },
  encrypt: {
    title: "加密上传",
    desc: "处理密文上传与接收。",
  },
  aggregate: {
    title: "密文聚合",
    desc: "执行同态聚合计算。",
  },
  decrypt: {
    title: "解密协同",
    desc: "完成分布式解密流程。",
  },
  evaluate: {
    title: "评估结果",
    desc: "输出本轮评估指标。",
  },
  cleanup: {
    title: "清理与推进",
    desc: "清理资源并推进到下一轮。",
  },
};

const CLIENT_WORKFLOW = [
  {
    id: "client_init",
    sourceStage: "init",
    metricProfile: "client_init",
    title: "会话与密钥准备",
    desc: "客户端确认本轮参数与多密钥上下文。",
    action: "确认参数",
  },
  {
    id: "client_train",
    sourceStage: "train",
    metricProfile: "client_train",
    title: "本地训练更新",
    desc: "客户端在本地数据上训练并形成模型更新。",
    action: "本地训练",
  },
  {
    id: "client_encrypt",
    sourceStage: "encrypt",
    metricProfile: "client_encrypt",
    title: "多密钥加密上传",
    desc: "客户端加密本地更新并上传密文。",
    action: "上传密文",
  },
  {
    id: "client_partial_decrypt",
    sourceStage: "decrypt",
    metricProfile: "client_partial_decrypt",
    title: "协同解密提交份额",
    desc: "客户端提交局部解密份额，协助恢复全局更新。",
    action: "提交份额",
  },
  {
    id: "client_sync_result",
    sourceStage: "evaluate",
    metricProfile: "client_sync_result",
    title: "接收全局模型结果",
    desc: "客户端接收评估结果并完成本轮同步。",
    action: "同步结果",
  },
];

const SERVER_WORKFLOW = [
  {
    id: "server_init",
    sourceStage: "init",
    metricProfile: "server_init",
    title: "服务会话初始化",
    desc: "服务器建立本轮会话并完成客户端登记。",
    action: "登记会话",
  },
  {
    id: "server_ingest_cipher",
    sourceStage: "encrypt",
    metricProfile: "server_ingest_cipher",
    title: "接收并校验密文更新",
    desc: "服务器接收客户端密文更新并校验载荷一致性。",
    action: "接收密文",
  },
  {
    id: "server_aggregate",
    sourceStage: "aggregate",
    metricProfile: "server_aggregate",
    title: "执行同态安全聚合",
    desc: "服务器在密文域完成安全聚合计算。",
    action: "执行聚合",
  },
  {
    id: "server_decrypt_coord",
    sourceStage: "decrypt",
    metricProfile: "server_decrypt_coord",
    title: "协调协同解密恢复",
    desc: "服务器收集解密份额并恢复全局明文更新。",
    action: "协调解密",
  },
  {
    id: "server_evaluate",
    sourceStage: "evaluate",
    metricProfile: "server_evaluate",
    title: "评估并广播结果",
    desc: "服务器评估全局模型并向客户端广播结果。",
    action: "发布结果",
  },
];

const STATUS_TEXT = {
  pending: "PENDING",
  running: "RUNNING",
  done: "DONE",
  skipped: "SKIPPED",
};

const DEFAULT_FLOW_STEPS = BACKEND_STAGE_ORDER.map((id) => ({
  id,
  title: STAGE_META[id].title,
  desc: STAGE_META[id].desc,
  status: "pending",
}));

const DEFAULT_CLIENT_FLOW = CLIENT_WORKFLOW.map((step) => ({ ...step, status: "pending" }));
const DEFAULT_SERVER_FLOW = SERVER_WORKFLOW.map((step) => ({ ...step, status: "pending" }));

let accuracyChart = null;
let secureChart = null;
let chartUnavailable = false;
let pollTimer = null;
let refreshInFlight = false;

let latestStageDetails = {};
let latestFlowSteps = DEFAULT_CLIENT_FLOW.slice();
let latestServerFlowSteps = DEFAULT_SERVER_FLOW.slice();
let latestFlowBaseSteps = DEFAULT_FLOW_STEPS.slice();
let roundSnapshots = [];
let roundSnapshotMap = new Map();
let activeRound = null;
let activeClientStepId = CLIENT_WORKFLOW[0]?.id || "";
let activeServerStepId = SERVER_WORKFLOW[0]?.id || "";

function fmtNumber(value, digits = 3) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return Number(value).toFixed(digits);
}

function bytesToMB(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return (Number(value) / (1024 * 1024)).toFixed(3);
}

function sanitizeEvalRows(rows) {
  const input = Array.isArray(rows) ? rows : [];
  const byRound = new Map();

  input.forEach((item) => {
    const round = Number(item?.round);
    const accuracy = Number(item?.accuracy);
    const loss = Number(item?.loss);
    if (Number.isNaN(round) || Number.isNaN(accuracy) || Number.isNaN(loss)) {
      return;
    }
    byRound.set(round, { round, accuracy, loss });
  });

  return Array.from(byRound.values()).sort((a, b) => a.round - b.round);
}

function sanitizeTrainRows(rows) {
  const input = Array.isArray(rows) ? rows : [];
  return input
    .filter((item) => item && item.round !== undefined)
    .map((item) => ({ ...item, round: Number(item.round) }))
    .filter((item) => !Number.isNaN(item.round))
    .sort((a, b) => a.round - b.round);
}

function estimateEncryptTotalMs(row) {
  const avgMs = Number(row?.client_encrypt_ms || 0);
  const participants = Number(row?.participant_count || 1);
  if (Number.isNaN(avgMs) || Number.isNaN(participants)) {
    return 0;
  }
  return avgMs * Math.max(1, participants);
}

function fmtSigned(value, digits = 4) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  const n = Number(value);
  return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}`;
}

function setTrendChip(node, label, valueText, state) {
  if (!node) {
    return;
  }
  node.className = `trend-chip ${state}`;
  node.textContent = `${label} ${valueText}`;
}

function renderAccuracyLossTrend(evalRows) {
  if (!els.trendAcc || !els.trendLoss) {
    return;
  }

  if (!Array.isArray(evalRows) || evalRows.length < 2) {
    setTrendChip(els.trendAcc, "Accuracy", "-", "neutral");
    setTrendChip(els.trendLoss, "Loss", "-", "neutral");
    return;
  }

  const first = evalRows[0];
  const last = evalRows[evalRows.length - 1];
  const accDelta = Number(last.accuracy) - Number(first.accuracy);
  const lossDelta = Number(last.loss) - Number(first.loss);

  const accState = accDelta > 0 ? "good" : accDelta < 0 ? "bad" : "neutral";
  const lossState = lossDelta < 0 ? "good" : lossDelta > 0 ? "bad" : "neutral";
  const accArrow = accDelta > 0 ? "↑" : accDelta < 0 ? "↓" : "→";
  const lossArrow = lossDelta > 0 ? "↑" : lossDelta < 0 ? "↓" : "→";

  setTrendChip(els.trendAcc, "Accuracy", `${accArrow} ${fmtSigned(accDelta, 4)}`, accState);
  setTrendChip(els.trendLoss, "Loss", `${lossArrow} ${fmtSigned(lossDelta, 4)}`, lossState);
}

function setMessage(text, isError = false) {
  els.messageBox.textContent = text || "";
  if (isError) {
    els.messageBox.classList.add("error");
  } else {
    els.messageBox.classList.remove("error");
  }
}

function setRunState(state) {
  const normalized = state || "idle";
  els.runStatePill.textContent = normalized.toUpperCase();
  els.runStatePill.className = `status-pill ${normalized}`;
}

async function fetchJSON(url, options = {}) {
  const { timeoutMs = 8000, ...fetchOptions } = options;
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const resp = await fetch(url, { ...fetchOptions, signal: controller.signal });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.error || data.message || "request failed");
    }
    return data;
  } catch (err) {
    if (err && err.name === "AbortError") {
      throw new Error("request timeout");
    }
    throw err;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

function createOption(target, value, label) {
  const node = document.createElement("option");
  node.value = String(value);
  node.textContent = label;
  target.appendChild(node);
}

function getDefaultActiveStep(flowSteps) {
  const running = flowSteps.find((item) => item.status === "running");
  if (running) {
    return running.id;
  }
  const done = flowSteps.filter((item) => item.status === "done");
  if (done.length > 0) {
    return done[done.length - 1].id;
  }
  return flowSteps[0]?.id || "";
}

function normalizeFlowSteps(flowSteps) {
  const input = Array.isArray(flowSteps) ? flowSteps : [];
  const map = new Map(input.map((item) => [item.id, item]));
  return BACKEND_STAGE_ORDER.map((id) => {
    const hit = map.get(id);
    return {
      id,
      title: hit?.title || STAGE_META[id].title,
      desc: hit?.desc || STAGE_META[id].desc,
      status: hit?.status || "pending",
    };
  });
}

function buildRoleFlowSteps(flowSteps, workflow) {
  const base = normalizeFlowSteps(flowSteps);
  const statusByStage = new Map(base.map((step) => [step.id, step.status]));
  return workflow.map((step) => {
    return {
      ...step,
      status: statusByStage.get(step.sourceStage) || "pending",
    };
  });
}

function normalizeRoundSnapshots(items) {
  const input = Array.isArray(items) ? items : [];
  return input
    .filter((item) => item && item.round !== undefined)
    .map((item) => {
      const round = Number(item.round);
      return {
        round,
        label: item.label || `R${round}`,
        summary: item.summary || {},
        flow_steps: normalizeFlowSteps(item.flow_steps || DEFAULT_FLOW_STEPS),
        stage_details: item.stage_details || {},
      };
    })
    .filter((item) => !Number.isNaN(item.round))
    .sort((a, b) => a.round - b.round);
}

function getSnapshotForRound(round) {
  if (round === null || round === undefined) {
    return null;
  }
  return roundSnapshotMap.get(Number(round)) || null;
}

function resolveFlowStepsForActiveRound() {
  const snapshot = getSnapshotForRound(activeRound);
  if (snapshot && Array.isArray(snapshot.flow_steps) && snapshot.flow_steps.length > 0) {
    return snapshot.flow_steps;
  }
  return latestFlowBaseSteps;
}

function pickDefaultRound(preferredRound) {
  if (roundSnapshots.length === 0) {
    return null;
  }

  const preferred = Number(preferredRound);
  if (!Number.isNaN(preferred)) {
    const exact = roundSnapshots.find((item) => item.round === preferred);
    if (exact) {
      return exact.round;
    }
    const earlier = roundSnapshots.filter((item) => item.round <= preferred);
    if (earlier.length > 0) {
      return earlier[earlier.length - 1].round;
    }
  }

  return roundSnapshots[roundSnapshots.length - 1].round;
}

function renderRoundToolbar() {
  if (!els.roundSelect || !els.roundPrevBtn || !els.roundNextBtn || !els.roundHint) {
    return;
  }

  els.roundSelect.innerHTML = "";

  if (roundSnapshots.length === 0) {
    createOption(els.roundSelect, "", "暂无轮次数据");
    els.roundSelect.disabled = true;
    els.roundPrevBtn.disabled = true;
    els.roundNextBtn.disabled = true;
    els.roundHint.textContent = "暂无轮次数据";
    return;
  }

  els.roundSelect.disabled = false;
  roundSnapshots.forEach((item) => {
    const acc = Number(item.summary?.accuracy);
    const accText = Number.isNaN(acc) ? "" : ` | acc ${(acc * 100).toFixed(2)}%`;
    createOption(els.roundSelect, item.round, `R${item.round}${accText}`);
  });

  if (activeRound === null) {
    activeRound = roundSnapshots[roundSnapshots.length - 1].round;
  }
  els.roundSelect.value = String(activeRound);

  const index = roundSnapshots.findIndex((item) => item.round === activeRound);
  els.roundPrevBtn.disabled = index <= 0;
  els.roundNextBtn.disabled = index < 0 || index >= roundSnapshots.length - 1;

  const snapshot = getSnapshotForRound(activeRound);
  if (!snapshot) {
    els.roundHint.textContent = "R-";
    return;
  }

  const summary = snapshot.summary || {};
  const acc = Number(summary.accuracy);
  const loss = Number(summary.loss);
  const comm = Number(summary.total_comm_mb);
  const accText = Number.isNaN(acc) ? "-" : `${(acc * 100).toFixed(2)}%`;
  const lossText = Number.isNaN(loss) ? "-" : loss.toFixed(4);
  const commText = Number.isNaN(comm) ? "-" : `${comm.toFixed(2)}MB`;
  els.roundHint.textContent = `R${snapshot.round} | acc ${accText} | loss ${lossText} | comm ${commText}`;
}

function setRoundSnapshots(items, preferredRound) {
  roundSnapshots = normalizeRoundSnapshots(items);
  roundSnapshotMap = new Map(roundSnapshots.map((item) => [item.round, item]));

  if (roundSnapshots.length === 0) {
    activeRound = null;
    renderRoundToolbar();
    return;
  }

  if (activeRound === null || !roundSnapshotMap.has(activeRound)) {
    activeRound = pickDefaultRound(preferredRound);
  }

  renderRoundToolbar();
}

function applyRoundSelection(roundValue) {
  const round = Number(roundValue);
  if (Number.isNaN(round) || !roundSnapshotMap.has(round)) {
    return;
  }

  activeRound = round;
  renderRoundToolbar();
  renderFlow(resolveFlowStepsForActiveRound());
}

function renderFlowList(target, flowSteps) {
  if (!target) {
    return;
  }

  target.innerHTML = flowSteps
    .map(
      (step, idx) => `
      <article class="flow-step ${step.status}" data-step-id="${step.id}">
        <h4>步骤${idx + 1}：${step.title}</h4>
        <p>${step.desc}</p>
        <div class="flow-action">
          <span class="flow-btn">${step.action || "执行"}</span>
          <span class="step-status">${STATUS_TEXT[step.status] || step.status}</span>
        </div>
      </article>
    `
    )
    .join("");
}

function renderFlow(flowSteps) {
  latestFlowBaseSteps = normalizeFlowSteps(flowSteps);
  latestFlowSteps = buildRoleFlowSteps(latestFlowBaseSteps, CLIENT_WORKFLOW);
  latestServerFlowSteps = buildRoleFlowSteps(latestFlowBaseSteps, SERVER_WORKFLOW);

  if (!activeClientStepId || !latestFlowSteps.some((item) => item.id === activeClientStepId)) {
    activeClientStepId = getDefaultActiveStep(latestFlowSteps);
  }
  if (!activeServerStepId || !latestServerFlowSteps.some((item) => item.id === activeServerStepId)) {
    activeServerStepId = getDefaultActiveStep(latestServerFlowSteps);
  }

  renderFlowList(els.flowTrack, latestFlowSteps);
  renderFlowList(els.serviceFlowTrack, latestServerFlowSteps);
  highlightActiveSteps();
  renderStageInspector();
}

function renderFrameworkDiagram() {
  // Legacy placeholder: service panel no longer uses SVG nodes.
}

function highlightActiveSteps() {
  if (els.flowTrack) {
    const clientNodes = els.flowTrack.querySelectorAll(".flow-step[data-step-id]");
    clientNodes.forEach((node) => {
      node.classList.toggle("active", node.getAttribute("data-step-id") === activeClientStepId);
    });
  }

  if (els.serviceFlowTrack) {
    const serverNodes = els.serviceFlowTrack.querySelectorAll(".flow-step[data-step-id]");
    serverNodes.forEach((node) => {
      node.classList.toggle("active", node.getAttribute("data-step-id") === activeServerStepId);
    });
  }
}

function metricArrayToMap(metrics) {
  const map = new Map();
  const input = Array.isArray(metrics) ? metrics : [];
  input.forEach((item) => {
    const name = String(item?.name || "").trim();
    if (!name) {
      return;
    }
    map.set(name, String(item?.value ?? "-"));
  });
  return map;
}

function pickMetricValue(metricMap, aliases, fallback = "-") {
  for (const key of aliases) {
    if (!metricMap.has(key)) {
      continue;
    }
    const value = String(metricMap.get(key) ?? "").trim();
    if (value !== "") {
      return value;
    }
  }
  return fallback;
}

function makeMetric(name, value) {
  return { name, value: String(value ?? "-") };
}

function buildRoleMetrics(metricProfile, role, metricMap, roundSnapshot) {
  const roundLabel = roundSnapshot ? `R${roundSnapshot.round}` : "-";
  const m = (aliases, fallback = "-") => pickMetricValue(metricMap, aliases, fallback);

  if (role === "client") {
    if (metricProfile === "client_init") {
      return [
        makeMetric("round", m(["round", "current_round"], roundLabel)),
        makeMetric("dataset", m(["dataset"])),
        makeMetric("strategy", m(["strategy"])),
        makeMetric("participants", m(["participants", "participant_count"])),
        makeMetric("logN", m(["logN"])),
      ];
    }
    if (metricProfile === "client_train") {
      return [
        makeMetric("avg_train_loss", m(["avg_train_loss"])),
        makeMetric("client_train_ms", m(["client_train_ms"])),
        makeMetric("participant_count", m(["participant_count", "participants"])),
        makeMetric("strategy_applied", m(["strategy_applied"])),
      ];
    }
    if (metricProfile === "client_encrypt") {
      return [
        makeMetric("client_encrypt_ms(avg)", m(["client_encrypt_ms(avg)", "client_encrypt_ms"])),
        makeMetric("upload_bytes(recorded)", m(["upload_bytes(recorded)", "upload_bytes"])),
        makeMetric("upload_per_client(est)", m(["upload_per_client(est)", "upload_per_client"])),
        makeMetric("encrypt_total_ms(est)", m(["encrypt_total_ms(est)"])),
      ];
    }
    if (metricProfile === "client_wait_aggregate") {
      return [
        makeMetric("server_aggregate_ms", m(["aggregate_ms"])),
        makeMetric("encrypted_compute_ms", m(["encrypted_compute_ms"])),
        makeMetric("input_cipher_count", m(["input_cipher_count"])),
        makeMetric("output_cipher_count", m(["output_cipher_count"])),
      ];
    }
    if (metricProfile === "client_partial_decrypt") {
      return [
        makeMetric("partial_decrypt_ms", m(["partial_decrypt_ms"])),
        makeMetric("partial_calls", m(["partial_calls", "partial_decrypt_calls"])),
        makeMetric("final_decrypt_ms", m(["final_decrypt_ms"])),
        makeMetric("decrypt_ms(total)", m(["decrypt_ms(total)", "decrypt_ms"])),
      ];
    }
    if (metricProfile === "client_sync_result") {
      return [
        makeMetric("accuracy", m(["accuracy", "final_accuracy"])),
        makeMetric("loss", m(["loss", "final_loss"])),
        makeMetric("round", m(["round", "current_round"], roundLabel)),
        makeMetric("secure_ratio", m(["secure_ratio", "secure_phase_ratio"])),
      ];
    }
  }

  if (metricProfile === "server_init") {
    return [
      makeMetric("round", m(["round", "current_round"], roundLabel)),
      makeMetric("registered", m(["registered", "participants", "participant_count"])),
      makeMetric("slots", m(["slots"])),
      makeMetric("participants", m(["participants", "participant_count"])),
      makeMetric("logN", m(["logN"])),
    ];
  }
  if (metricProfile === "server_collect") {
    return [
      makeMetric("participant_count", m(["participant_count", "participants"])),
      makeMetric("strategy_applied", m(["strategy_applied"])),
      makeMetric("avg_train_loss", m(["avg_train_loss"])),
      makeMetric("client_train_ms(avg)", m(["client_train_ms"])),
    ];
  }
  if (metricProfile === "server_ingest_cipher") {
    return [
      makeMetric("upload_bytes(recorded)", m(["upload_bytes(recorded)", "upload_bytes"])),
      makeMetric("participant_count", m(["participant_count", "participants"])),
      makeMetric("input_cipher_count", m(["input_cipher_count"])),
      makeMetric("encrypt_total_ms(est)", m(["encrypt_total_ms(est)"])),
    ];
  }
  if (metricProfile === "server_verify_cipher") {
    return [
      makeMetric("input_cipher_count", m(["input_cipher_count"])),
      makeMetric("output_cipher_count", m(["output_cipher_count"])),
      makeMetric("partial_calls", m(["partial_calls", "partial_decrypt_calls"])),
      makeMetric("upload_bytes(recorded)", m(["upload_bytes(recorded)", "upload_bytes"])),
    ];
  }
  if (metricProfile === "server_aggregate") {
    return [
      makeMetric("aggregate_ms", m(["aggregate_ms"])),
      makeMetric("encrypted_compute_ms", m(["encrypted_compute_ms"])),
      makeMetric("output_cipher_count", m(["output_cipher_count"])),
      makeMetric("input_cipher_count", m(["input_cipher_count"])),
    ];
  }
  if (metricProfile === "server_decrypt_coord") {
    return [
      makeMetric("decrypt_ms(total)", m(["decrypt_ms(total)", "decrypt_ms"])),
      makeMetric("partial_calls", m(["partial_calls", "partial_decrypt_calls"])),
      makeMetric("partial_decrypt_ms", m(["partial_decrypt_ms"])),
      makeMetric("final_decrypt_ms", m(["final_decrypt_ms"])),
    ];
  }
  if (metricProfile === "server_evaluate") {
    return [
      makeMetric("accuracy", m(["accuracy", "final_accuracy"])),
      makeMetric("loss", m(["loss", "final_loss"])),
      makeMetric("round", m(["round", "current_round"], roundLabel)),
      makeMetric("secure_ratio", m(["secure_ratio", "secure_phase_ratio"])),
    ];
  }
  return [
    makeMetric("mkhe_round_ms", m(["mkhe_round_ms"])),
    makeMetric("total_comm", m(["total_comm", "total_comm_bytes"])),
    makeMetric("latest_upload_bytes", m(["latest_upload_bytes", "upload_bytes(recorded)", "upload_bytes"])),
    makeMetric("latest_download_bytes", m(["latest_download_bytes", "download_bytes"])),
  ];
}

function buildRoleRawEvents(sourceStage, role, rawEvents, metricProfile) {
  const lines = Array.isArray(rawEvents) ? rawEvents.map((item) => String(item)) : [];
  if (lines.length === 0) {
    return [role === "server" ? "[role=server] 暂无服务器侧原始事件" : "[role=client] 暂无客户端侧原始事件"];
  }

  const roleKeywords = {
    client: {
      client_init: ["dataset", "participants", "logn"],
      client_train: ["train_loss", "client_train", "local_epoch"],
      client_encrypt: ["encrypt", "upload", "cipher"],
      client_wait_aggregate: ["aggregate", "cipher", "compute"],
      client_partial_decrypt: ["decrypt", "partial", "final"],
      client_sync_result: ["accuracy", "loss", "round", "comm", "memory"],
    },
    server: {
      server_init: ["init", "registered", "participants", "logn"],
      server_collect: ["participant", "strategy", "train"],
      server_ingest_cipher: ["cipher", "upload", "encrypt"],
      server_verify_cipher: ["cipher", "verify", "check", "partial"],
      server_aggregate: ["aggregate", "compute", "cipher"],
      server_decrypt_coord: ["decrypt", "partial", "final"],
      server_evaluate: ["accuracy", "loss", "eval"],
      server_cleanup: ["cleanup", "round", "comm", "memory"],
    },
  };

  const byProfile = roleKeywords[role]?.[metricProfile] || [];
  const fallbackKeywords = {
    init: ["init", "dataset", "participants", "logn"],
    train: ["train", "loss", "strategy", "participant"],
    encrypt: ["encrypt", "cipher", "upload"],
    aggregate: ["aggregate", "compute", "cipher"],
    decrypt: ["decrypt", "partial", "final"],
    evaluate: ["accuracy", "loss", "eval"],
    cleanup: ["cleanup", "round", "comm", "memory"],
  };
  const bySource = fallbackKeywords[sourceStage] || [];
  const keywords = [...byProfile, ...bySource].map((item) => item.toLowerCase());
  const filtered =
    keywords.length === 0
      ? lines
      : lines.filter((line) => {
          const lower = line.toLowerCase();
          return keywords.some((kw) => lower.includes(kw));
        });

  const roleLine =
    role === "server"
      ? "[role=server] 服务器职责视角：接收密文、执行聚合、协调解密。"
      : "[role=client] 客户端职责视角：本地训练、加密上传、参与解密。";

  return [roleLine, ...(filtered.length > 0 ? filtered : lines)].slice(0, 18);
}

function resolveRoleStageDetail(roleStep, role) {
  if (!roleStep) {
    return {
      title: "阶段详情",
      desc: "选择步骤查看指标和原始事件。",
      metrics: [],
      raw_events: [],
    };
  }

  const sourceStage = roleStep.sourceStage || BACKEND_STAGE_ORDER[0];
  const roundSnapshot = getSnapshotForRound(activeRound);
  const roundDetail = roundSnapshot?.stage_details?.[sourceStage] || null;
  const baseDetail = roundDetail || latestStageDetails?.[sourceStage] || null;
  const metricMap = metricArrayToMap(baseDetail?.metrics);
  const roleMetrics = buildRoleMetrics(roleStep.metricProfile, role, metricMap, roundSnapshot);
  const fallbackMetrics = Array.isArray(baseDetail?.metrics) ? baseDetail.metrics : [];

  return {
    title: roleStep.title || baseDetail?.title || "阶段详情",
    desc: roleStep.desc || baseDetail?.desc || "选择步骤查看指标和原始事件。",
    metrics: roleMetrics.length > 0 ? roleMetrics : fallbackMetrics,
    raw_events: buildRoleRawEvents(sourceStage, role, baseDetail?.raw_events, roleStep.metricProfile),
  };
}

function renderStageInspectorPanel(stepId, panel) {
  if (!panel?.title || !panel?.tag || !panel?.desc || !panel?.metrics || !panel?.raw) {
    return;
  }

  const role = panel.role === "server" ? "server" : "client";
  const flowSteps = role === "server" ? latestServerFlowSteps : latestFlowSteps;
  const step = flowSteps.find((item) => item.id === stepId) || flowSteps[0];
  const roundSnapshot = getSnapshotForRound(activeRound);
  const detail = resolveRoleStageDetail(step, role);

  panel.title.textContent = detail?.title || step?.title || "阶段详情";
  panel.tag.textContent = STATUS_TEXT[step?.status] || "DETAIL";
  if (panel.roundTag) {
    panel.roundTag.textContent = roundSnapshot ? `R${roundSnapshot.round}` : "LATEST";
  }
  panel.desc.textContent = detail?.desc || step?.desc || "选择步骤查看指标和原始事件。";

  const metrics = Array.isArray(detail?.metrics) ? detail.metrics : [];
  if (metrics.length === 0) {
    panel.metrics.innerHTML =
      "<div class='stage-metric'><div class='stage-metric-name'>note</div><div class='stage-metric-val'>暂无指标</div></div>";
  } else {
    panel.metrics.innerHTML = metrics
      .map(
        (item) => `
        <div class="stage-metric">
          <div class="stage-metric-name">${item.name || "metric"}</div>
          <div class="stage-metric-val">${item.value || "-"}</div>
        </div>
      `
      )
      .join("");
  }

  const raw = Array.isArray(detail?.raw_events) ? detail.raw_events : [];
  panel.raw.textContent = raw.length > 0 ? raw.join("\n") : "暂无原始事件";
}

function renderStageInspector() {
  renderStageInspectorPanel(activeClientStepId, {
    role: "client",
    title: els.stageTitle,
    tag: els.stageTag,
    roundTag: els.stageRoundTag,
    desc: els.stageDesc,
    metrics: els.stageMetrics,
    raw: els.stageRaw,
  });

  renderStageInspectorPanel(activeServerStepId, {
    role: "server",
    title: els.serviceStageTitle,
    tag: els.serviceStageTag,
    roundTag: els.serviceStageRoundTag,
    desc: els.serviceStageDesc,
    metrics: els.serviceStageMetrics,
    raw: els.serviceStageRaw,
  });
}

function setActiveStep(role, stepId) {
  if (role === "server") {
    activeServerStepId = stepId;
  } else {
    activeClientStepId = stepId;
  }
  highlightActiveSteps();
  renderStageInspector();
}

function renderKpis(kpis, keyPanel) {
  els.kpiAcc.textContent = fmtNumber(kpis?.final_accuracy, 4);
  els.kpiLoss.textContent = fmtNumber(kpis?.final_loss, 4);
  els.kpiAgg.textContent = fmtNumber(kpis?.avg_aggregate_ms, 2);
  els.kpiDec.textContent = fmtNumber(kpis?.avg_decrypt_ms, 2);
  els.kpiComm.textContent = bytesToMB(kpis?.total_comm_bytes);
  els.kpiKeyMem.textContent = bytesToMB(
    keyPanel?.latest_key_memory_bytes || keyPanel?.estimated_key_memory_bytes
  );
}

function renderKeyPanel(panel) {
  if (!panel) {
    els.kmMode.textContent = "-";
    els.kmDecrypt.textContent = "-";
    els.kmSlots.textContent = "-";
    els.kmParticipants.textContent = "-";
    els.kmIds.textContent = "-";
    els.kmEstimate.textContent = "-";
    els.kmSecure.textContent = "-";
    return;
  }

  els.kmMode.textContent = panel.mode || "-";
  els.kmDecrypt.textContent = panel.decrypt_mode || "-";
  els.kmSlots.textContent = `${panel.log_n || "-"} / ${panel.slots || "-"}`;
  els.kmParticipants.textContent = String(panel.participants || "-");

  const ids = Array.isArray(panel.registered_ids) ? panel.registered_ids : [];
  els.kmIds.textContent = ids.length > 0 ? ids.join(", ") : "-";
  els.kmEstimate.textContent = `${bytesToMB(panel.estimated_key_memory_bytes)} MB`;
  els.kmSecure.textContent = `${bytesToMB(panel.latest_secure_memory_bytes)} MB`;
}

function renderEvents(events) {
  if (!Array.isArray(events) || events.length === 0) {
    els.eventsBox.textContent = "暂无事件";
    return;
  }

  els.eventsBox.innerHTML = events
    .map((event) => {
      const round = event.round !== undefined ? `R${event.round}` : "R-";
      const status = event.status || "unknown";
      const duration =
        event.duration_ms !== undefined ? `${fmtNumber(event.duration_ms, 2)} ms` : "-";
      return `
        <article class="event-item">
          <div class="event-top">
            <span class="event-op">${event.operation || "unknown"}</span>
            <span>${round} | ${status}</span>
          </div>
          <div class="event-meta">duration=${duration}</div>
        </article>
      `;
    })
    .join("");
}

function initCharts() {
  if (typeof Chart === "undefined") {
    chartUnavailable = true;
    ["accuracyChart", "secureChart"].forEach((id) => {
      const canvas = document.getElementById(id);
      if (!canvas) {
        return;
      }
      canvas.style.display = "none";
      const hint = document.createElement("div");
      hint.className = "chart-fallback";
      hint.textContent = "图表资源加载失败，已切换为无图表模式。";
      canvas.parentElement?.appendChild(hint);
    });
    return;
  }

  const axisColor = "rgba(95, 114, 134, 0.95)";
  const gridColor = "rgba(176, 192, 208, 0.35)";

  accuracyChart = new Chart(document.getElementById("accuracyChart"), {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: "Accuracy",
          data: [],
          borderColor: "#2f7dd3",
          backgroundColor: "rgba(47, 125, 211, 0.12)",
          yAxisID: "yAcc",
          tension: 0.3,
          pointRadius: 2.2,
          pointHoverRadius: 4,
        },
        {
          label: "Loss",
          data: [],
          borderColor: "#c88a34",
          backgroundColor: "rgba(200, 138, 52, 0.12)",
          yAxisID: "yLoss",
          tension: 0.3,
          pointRadius: 2.2,
          pointHoverRadius: 4,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: "index",
        intersect: false,
      },
      scales: {
        x: {
          ticks: { color: axisColor },
          grid: { color: gridColor },
        },
        yAcc: {
          type: "linear",
          position: "left",
          min: 0,
          max: 1,
          ticks: {
            color: "#2f7dd3",
            callback(value) {
              return `${Number(value * 100).toFixed(0)}%`;
            },
          },
          grid: { color: gridColor },
          title: {
            display: true,
            text: "Accuracy",
            color: "#2f7dd3",
          },
        },
        yLoss: {
          type: "linear",
          position: "right",
          beginAtZero: true,
          ticks: { color: "#c88a34" },
          grid: { drawOnChartArea: false },
          title: {
            display: true,
            text: "Loss",
            color: "#c88a34",
          },
        },
      },
      plugins: {
        legend: { labels: { color: axisColor } },
        tooltip: {
          callbacks: {
            label(context) {
              if (context.dataset.label === "Accuracy") {
                return `Accuracy: ${(Number(context.parsed.y) * 100).toFixed(2)}%`;
              }
              return `Loss: ${Number(context.parsed.y).toFixed(4)}`;
            },
          },
        },
      },
    },
  });

  secureChart = new Chart(document.getElementById("secureChart"), {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: "Encrypt total ms(est)",
          data: [],
          borderColor: "#57b488",
          backgroundColor: "rgba(87, 180, 136, 0.18)",
          tension: 0.25,
          pointRadius: 2,
        },
        {
          label: "Aggregate ms",
          data: [],
          borderColor: "#62adff",
          backgroundColor: "rgba(98, 173, 255, 0.18)",
          tension: 0.25,
          pointRadius: 2,
        },
        {
          label: "Decrypt ms",
          data: [],
          borderColor: "#d87b7b",
          backgroundColor: "rgba(216, 123, 123, 0.18)",
          tension: 0.25,
          pointRadius: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: axisColor }, grid: { color: gridColor } },
        y: { ticks: { color: axisColor }, grid: { color: gridColor }, beginAtZero: true },
      },
      plugins: {
        legend: { labels: { color: axisColor } },
        tooltip: {
          callbacks: {
            label(context) {
              return `${context.dataset.label}: ${Number(context.parsed.y).toFixed(2)} ms`;
            },
            afterBody(items) {
              const first = items && items.length > 0 ? items[0] : null;
              if (!first) {
                return "";
              }
              const row = trainRowsCache[first.dataIndex];
              if (!row) {
                return "";
              }
              const avg = Number(row.client_encrypt_ms || 0);
              const count = Number(row.participant_count || 1);
              return `encrypt avg/client=${avg.toFixed(2)} ms, participants=${count}`;
            },
          },
        },
      },
    },
  });
}

let trainRowsCache = [];

function renderCharts(evalPoints, trainMetrics) {
  if (chartUnavailable || !accuracyChart || !secureChart) {
    return;
  }

  const evalRows = sanitizeEvalRows(evalPoints);
  const trainRows = sanitizeTrainRows(trainMetrics);
  trainRowsCache = trainRows;

  renderAccuracyLossTrend(evalRows);

  accuracyChart.data.labels = evalRows.map((item) => `R${item.round}`);
  accuracyChart.data.datasets[0].data = evalRows.map((item) => item.accuracy);
  accuracyChart.data.datasets[1].data = evalRows.map((item) => item.loss);

  const lossSeries = evalRows.map((item) => Number(item.loss)).filter((item) => !Number.isNaN(item));
  const lossPeak = lossSeries.length > 0 ? Math.max(...lossSeries) : 1;
  accuracyChart.options.scales.yLoss.suggestedMax = Math.max(1, Math.ceil(lossPeak * 1.15 * 10) / 10);
  accuracyChart.update();

  secureChart.data.labels = trainRows.map((item) => `R${item.round || "-"}`);
  secureChart.data.datasets[0].data = trainRows.map((item) => estimateEncryptTotalMs(item));
  secureChart.data.datasets[1].data = trainRows.map((item) => Number(item.aggregate_ms || 0));
  secureChart.data.datasets[2].data = trainRows.map((item) => Number(item.decrypt_ms || 0));
  secureChart.update();
}

function renderProgress(progress) {
  const currentRound = Number(progress?.current_round || 0);
  const totalRounds = Number(progress?.total_rounds || 0);
  const pct = Number(progress?.completion || 0) * 100;
  els.progressBadge.textContent = `Round ${currentRound} / ${totalRounds} (${pct.toFixed(1)}%)`;
}

function renderCommand(run) {
  if (!run) {
    els.commandBox.textContent = "等待运行...";
    return;
  }

  const command = run.command || "-";
  const experimentId = run.experiment_id || "pending";

  if (run.replay_source) {
    const src = run.replay_source;
    els.commandBox.textContent = `Replay: ${src.label}\nPath: ${src.path}\nExperiment: ${experimentId}\n${command}`;
    return;
  }

  els.commandBox.textContent = `Run ID: ${run.run_id}\nExperiment: ${experimentId}\n${command}`;
}

function renderReplayMeta(run) {
  if (run?.replay_source) {
    const src = run.replay_source;
    const note = src.note ? `\n${src.note}` : "";
    els.replayMeta.textContent = `${src.label}\n${src.path}${note}`;
  } else {
    els.replayMeta.textContent = "未选择回放源";
  }
}

async function refreshLog() {
  try {
    const payload = await fetchJSON("/api/runs/log?tail=140");
    const lines = Array.isArray(payload.lines) ? payload.lines : [];
    els.logOutput.textContent = lines.length > 0 ? lines.join("\n") : "暂无日志";
  } catch (err) {
    els.logOutput.textContent = "读取日志失败";
  }
}

async function refreshStatus() {
  try {
    const status = await fetchJSON("/api/runs/status");

    if (status.state === "idle") {
      setRunState("idle");
      latestStageDetails = {};
      latestFlowBaseSteps = DEFAULT_FLOW_STEPS.slice();
      setRoundSnapshots([], 0);
      renderFlow(DEFAULT_FLOW_STEPS);
      renderProgress({ current_round: 0, total_rounds: 0, completion: 0 });
      renderKpis({}, {});
      renderKeyPanel(null);
      renderEvents([]);
      renderCharts([], []);
      renderCommand(null);
      renderReplayMeta(null);
      return;
    }

    setRunState(status.state || "idle");
    renderCommand(status.run);
    renderReplayMeta(status.run);
    renderProgress(status.progress);

    latestStageDetails = status.stage_details || {};
    latestFlowBaseSteps = normalizeFlowSteps(status.flow_steps || DEFAULT_FLOW_STEPS);
    setRoundSnapshots(status.round_stage_details || [], status.progress?.current_round || 0);
    renderFlow(resolveFlowStepsForActiveRound());

    renderKpis(status.kpis, status.key_management);
    renderKeyPanel(status.key_management);
    renderEvents(status.experiment_events || []);
    renderCharts(status.eval_points || [], status.train_round_metrics || []);

    const hasErrors = Array.isArray(status.error_signals) && status.error_signals.length > 0;
    if (hasErrors) {
      setMessage(`检测到错误信号: ${status.error_signals[status.error_signals.length - 1]}`, true);
    } else if (status.state === "running") {
      setMessage("运行中: 正在采集最新指标...", false);
    } else if (status.state === "finished") {
      setMessage("运行完成，可以切换参数继续演示。", false);
    } else if (status.state === "failed") {
      setMessage("运行失败，请检查日志和后端状态。", true);
    } else if (status.state === "replay") {
      setMessage("当前处于离线回放模式。", false);
    }
  } catch (err) {
    setMessage(`状态刷新失败: ${err.message}`, true);
  }
}

async function refreshAll() {
  if (refreshInFlight) {
    return;
  }

  refreshInFlight = true;
  try {
    await Promise.all([refreshStatus(), refreshLog()]);
  } finally {
    refreshInFlight = false;
  }
}

function readFormPayload() {
  return {
    dataset: els.datasetSelect.value,
    strategy: els.strategySelect.value,
    clients: Number(els.clientsSelect.value),
    mode: els.modeSelect.value,
    rounds: Number(els.roundsInput.value),
    local_epochs: Number(els.epochsInput.value),
    learning_rate: Number(els.lrInput.value),
    decrypt_mode: els.decryptModeSelect.value,
    log_n: Number(els.lognSelect.value),
    backend_url: els.backendInput.value,
  };
}

async function startRun(event) {
  event.preventDefault();
  const payload = readFormPayload();

  try {
    const data = await fetchJSON("/api/runs/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    renderCommand(data.run);
    setRunState("running");
    setMessage("演示已启动，开始轮询状态...", false);
    await loadReplayCandidates();
    await refreshAll();
  } catch (err) {
    setMessage(`启动失败: ${err.message}`, true);
  }
}

async function stopRun() {
  try {
    await fetchJSON("/api/runs/stop", { method: "POST" });
    setMessage("已发送停止请求。", false);
    await refreshAll();
  } catch (err) {
    setMessage(`停止失败: ${err.message}`, true);
  }
}

async function loadReplayCandidates() {
  try {
    const payload = await fetchJSON("/api/replay/candidates");
    const items = Array.isArray(payload.items) ? payload.items : [];

    els.replaySelect.innerHTML = "";
    createOption(els.replaySelect, "", "请选择历史目录...");
    items.forEach((item) => {
      createOption(els.replaySelect, item.id || item.path, item.label);
    });
    els.replayCount.textContent = `${items.length} 条`;

    const activeKey = payload.active_id || payload.active_path || "";
    if (activeKey) {
      els.replaySelect.value = activeKey;
      if (els.replaySelect.value !== activeKey && payload.active_path) {
        els.replaySelect.value = payload.active_path;
      }

      const selectedValue = els.replaySelect.value;
      const hit = items.find((item) => (item.id || item.path) === selectedValue || item.path === selectedValue);
      if (hit) {
        const sourcePath = hit.log_path || hit.path;
        els.replayMeta.textContent = `${hit.label}\n${sourcePath}\n${hit.note || ""}`;
      }
    }
  } catch (err) {
    setMessage(`回放列表加载失败: ${err.message}`, true);
  }
}

async function activateReplay() {
  const selected = els.replaySelect.value;
  if (!selected) {
    setMessage("请先选择历史目录", true);
    return;
  }

  try {
    await fetchJSON("/api/replay/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: selected, path: selected }),
    });
    setMessage("回放源已加载", false);
    await loadReplayCandidates();
    await refreshAll();
  } catch (err) {
    setMessage(`加载回放失败: ${err.message}`, true);
  }
}

async function clearReplay() {
  try {
    await fetchJSON("/api/replay/clear", { method: "POST" });
    setMessage("已退出回放模式", false);
    await loadReplayCandidates();
    await refreshAll();
  } catch (err) {
    setMessage(`退出回放失败: ${err.message}`, true);
  }
}

async function loadOptions() {
  const payload = await fetchJSON("/api/options");

  payload.datasets.forEach((item) => createOption(els.datasetSelect, item, item));
  payload.strategies.forEach((item) => createOption(els.strategySelect, item, item));
  payload.clients.forEach((item) => createOption(els.clientsSelect, item, String(item)));
  payload.modes.forEach((item) => createOption(els.modeSelect, item, item));
  payload.decrypt_modes.forEach((item) => createOption(els.decryptModeSelect, item, item));
  payload.log_n.forEach((item) => createOption(els.lognSelect, item, String(item)));

  const d = payload.defaults || {};
  els.datasetSelect.value = d.dataset || "mnist";
  els.strategySelect.value = d.strategy || "weighted_average";
  els.clientsSelect.value = String(d.clients || 10);
  els.modeSelect.value = d.mode || "mkhe";
  els.roundsInput.value = String(d.rounds || 12);
  els.epochsInput.value = String(d.local_epochs || 2);
  els.lrInput.value = String(d.learning_rate || 0.005);
  els.decryptModeSelect.value = d.decrypt_mode || "distributed";
  els.lognSelect.value = String(d.log_n || 14);
  els.backendInput.value = d.backend_url || "http://127.0.0.1:8082/api/v1";
}

function bindEvents() {
  els.runForm.addEventListener("submit", startRun);
  els.stopBtn.addEventListener("click", stopRun);
  els.refreshBtn.addEventListener("click", refreshAll);
  els.replayLoadBtn.addEventListener("click", activateReplay);
  els.replayClearBtn.addEventListener("click", clearReplay);
  els.replayRefreshBtn.addEventListener("click", loadReplayCandidates);

  if (els.roundSelect) {
    els.roundSelect.addEventListener("change", (event) => {
      const target = event.target;
      if (!target) {
        return;
      }
      applyRoundSelection(target.value);
    });
  }

  if (els.roundPrevBtn) {
    els.roundPrevBtn.addEventListener("click", () => {
      if (roundSnapshots.length === 0 || activeRound === null) {
        return;
      }
      const idx = roundSnapshots.findIndex((item) => item.round === activeRound);
      if (idx > 0) {
        applyRoundSelection(roundSnapshots[idx - 1].round);
      }
    });
  }

  if (els.roundNextBtn) {
    els.roundNextBtn.addEventListener("click", () => {
      if (roundSnapshots.length === 0 || activeRound === null) {
        return;
      }
      const idx = roundSnapshots.findIndex((item) => item.round === activeRound);
      if (idx >= 0 && idx < roundSnapshots.length - 1) {
        applyRoundSelection(roundSnapshots[idx + 1].round);
      }
    });
  }

  if (els.flowTrack) {
    els.flowTrack.addEventListener("click", (event) => {
      const target = event.target.closest(".flow-step[data-step-id]");
      if (!target) {
        return;
      }
      const stepId = target.getAttribute("data-step-id");
      if (stepId) {
        setActiveStep("client", stepId);
      }
    });
  }

  if (els.serviceFlowTrack) {
    els.serviceFlowTrack.addEventListener("click", (event) => {
      const target = event.target.closest(".flow-step[data-step-id]");
      if (!target) {
        return;
      }
      const stepId = target.getAttribute("data-step-id");
      if (stepId) {
        setActiveStep("server", stepId);
      }
    });
  }
}

function bootstrap() {
  initCharts();
  if (chartUnavailable) {
    setMessage("图表资源加载失败，已自动切换无图表展示。", false);
  }

  bindEvents();
  setRoundSnapshots([], 0);
  renderFlow(DEFAULT_FLOW_STEPS);

  loadOptions()
    .then(loadReplayCandidates)
    .then(refreshAll)
    .catch((err) => setMessage(`初始化失败: ${err.message}`, true));

  pollTimer = window.setInterval(refreshAll, 3000);
}

bootstrap();
