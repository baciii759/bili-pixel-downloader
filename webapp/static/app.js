"use strict";

const form = document.getElementById("download-form");
const urlInput = document.getElementById("url");
const qualitySelect = document.getElementById("quality");
const pasteButton = document.getElementById("paste-button");
const downloadButton = document.getElementById("download-button");
const statusText = document.getElementById("status-text");
const percentText = document.getElementById("percent");
const detailText = document.getElementById("detail");
const progress = document.getElementById("progress");
const fileLink = document.getElementById("file-link");

const STATUS_LABELS = {
  queued: "排队中",
  downloading: "正在下载",
  merging: "正在合并",
  completed: "下载完成",
  failed: "下载失败",
};

const segments = [];
for (let index = 0; index < 28; index += 1) {
  const segment = document.createElement("span");
  progress.appendChild(segment);
  segments.push(segment);
}

let activeJobId = null;
let pollTimer = null;

function setProgress(percent) {
  const value = Math.max(0, Math.min(100, Number(percent) || 0));
  percentText.textContent = `${Math.round(value)}%`;
  progress.setAttribute("aria-valuenow", String(Math.round(value)));
  const filled = Math.round(value / 100 * segments.length);
  segments.forEach((segment, index) => {
    segment.classList.toggle("on", index < filled);
  });
}

function formatBytes(value) {
  if (!value) return "";
  let size = Number(value);
  const units = ["B", "KB", "MB", "GB"];
  for (const unit of units) {
    if (size < 1024 || unit === "GB") {
      return `${size.toFixed(1)} ${unit}`;
    }
    size /= 1024;
  }
  return "";
}

function formatEta(value) {
  if (value === null || value === undefined) return "";
  let seconds = Math.max(0, Number(value));
  const hours = Math.floor(seconds / 3600);
  seconds %= 3600;
  const minutes = Math.floor(seconds / 60);
  seconds = Math.floor(seconds % 60);
  const pad = (part) => String(part).padStart(2, "0");
  return hours ? `${pad(hours)}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}

function setBusy(busy) {
  urlInput.disabled = busy;
  qualitySelect.disabled = busy;
  pasteButton.disabled = busy;
  downloadButton.disabled = busy;
  downloadButton.textContent = busy ? "处理中..." : "开始下载 >";
}

function buildDetail(job) {
  if (job.status === "downloading") {
    const parts = [];
    if (job.speed) parts.push(formatBytes(job.speed) + "/s");
    if (job.eta !== null && job.eta !== undefined) parts.push("剩余 " + formatEta(job.eta));
    if (job.fragment_index && job.fragment_count) {
      parts.push(`分片 ${job.fragment_index}/${job.fragment_count}`);
    }
    return "> " + (parts.length ? parts.join("  |  ") : "正在从哔哩哔哩下载数据...");
  }
  if (job.status === "completed") {
    let text = `> ${job.title}\n> 文件：${job.filename}`;
    return text;
  }
  if (job.status === "failed") {
    return `> ERROR: ${job.error || "下载失败"}`;
  }
  return "> " + (job.detail || "请稍候...");
}

async function readError(response) {
  try {
    const data = await response.json();
    return data.error || `请求失败 (${response.status})`;
  } catch {
    return `请求失败 (${response.status})`;
  }
}

async function pollJob() {
  if (!activeJobId) return;
  try {
    const response = await fetch(`api/jobs/${activeJobId}`, { cache: "no-store" });
    if (!response.ok) throw new Error(await readError(response));
    const job = await response.json();
    statusText.textContent = STATUS_LABELS[job.status] || job.status;
    setProgress(job.percent);
    detailText.textContent = buildDetail(job);

    if (job.status === "completed") {
      fileLink.href = job.download_url;
      fileLink.hidden = false;
      setBusy(false);
      activeJobId = null;
      return;
    }
    if (job.status === "failed") {
      setBusy(false);
      activeJobId = null;
      return;
    }
    pollTimer = window.setTimeout(pollJob, 800);
  } catch (error) {
    detailText.textContent = `> ERROR: ${error.message}`;
    statusText.textContent = "连接失败";
    setBusy(false);
    activeJobId = null;
  }
}

async function loadConfig() {
  try {
    const response = await fetch("api/config", { cache: "no-store" });
    if (!response.ok) throw new Error(await readError(response));
    const config = await response.json();
    qualitySelect.replaceChildren();
    config.qualities.forEach((quality) => {
      const option = document.createElement("option");
      option.value = quality;
      option.textContent = quality;
      option.selected = quality === config.default_quality;
      qualitySelect.appendChild(option);
    });
  } catch (error) {
    detailText.textContent = `> ERROR: ${error.message}`;
    statusText.textContent = "服务不可用";
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (activeJobId) return;
  const url = urlInput.value.trim();
  if (!url) {
    statusText.textContent = "链接有误";
    detailText.textContent = "> 请先粘贴 B 站视频链接。";
    urlInput.focus();
    return;
  }

  if (pollTimer) {
    window.clearTimeout(pollTimer);
    pollTimer = null;
  }
  activeJobId = null;
  fileLink.hidden = true;
  setBusy(true);
  setProgress(0);
  statusText.textContent = "正在提交";
  detailText.textContent = "> 正在创建下载任务...";

  try {
    const response = await fetch("api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, quality: qualitySelect.value }),
    });
    if (!response.ok) throw new Error(await readError(response));
    const job = await response.json();
    activeJobId = job.id;
    statusText.textContent = "排队中";
    detailText.textContent = "> 任务已进入队列，准备解析视频。";
    pollTimer = window.setTimeout(pollJob, 500);
  } catch (error) {
    statusText.textContent = "提交失败";
    detailText.textContent = `> ERROR: ${error.message}`;
    setBusy(false);
  }
});

pasteButton.addEventListener("click", async () => {
  try {
    urlInput.value = await navigator.clipboard.readText();
    urlInput.focus();
  } catch {
    statusText.textContent = "无法读取剪贴板";
    detailText.textContent = "> 浏览器未授权剪贴板访问，请手动粘贴链接。";
    urlInput.focus();
  }
});

urlInput.addEventListener("input", () => {
  if (statusText.textContent === "链接有误") {
    statusText.textContent = "准备就绪";
  }
});

loadConfig();
setProgress(0);
