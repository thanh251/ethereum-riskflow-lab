const $ = selector => document.querySelector(selector);
const detectorNames = {amount: 'Amount', fan: 'Fan-in/out', rules: 'Bộ luật'};
const detectorColors = {amount: '#778798', fan: '#c38329', rules: '#1d5e85'};
const metricNames = {precision: 'Precision', recall: 'Recall', f1: 'F1', false_positive_rate: 'FPR'};
const percent = value => `${(value * 100).toLocaleString('vi-VN', {maximumFractionDigits: 2})}%`;
const average = values => values.reduce((sum, value) => sum + value, 0) / values.length;
const spread = values => Math.sqrt(average(values.map(value => (value - average(values)) ** 2)));
let activeExperiment = null;
let selectedRunIndex = null;
let selectedDataset = null;
let experimentRequest = 0;

async function api(path, options) {
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || 'Không thể tải kết quả.');
  return payload;
}

function inputNumbers(selector, integers = false) {
  const parts = $(selector).value.trim().split(/[,\s]+/);
  if (!parts[0]) throw new Error('Vui lòng nhập đủ seed và cường độ.');
  const values = parts.map(Number);
  if (values.some(value => !Number.isFinite(value) || (integers && !Number.isSafeInteger(value)))) {
    throw new Error(integers ? 'Seed phải là số nguyên an toàn.' : 'Cường độ phải là số hữu hạn.');
  }
  return values;
}

function configuration() {
  return {agents: Number($('#experiment-agents').value), steps: Number($('#experiment-steps').value),
    calibration_seeds: inputNumbers('#calibration-seeds', true), evaluation_seeds: inputNumbers('#evaluation-seeds', true),
    intensities: inputNumbers('#experiment-intensities')};
}

function updateCount() {
  try {
    const cfg = configuration();
    $('#run-count').textContent = `${(cfg.calibration_seeds.length + cfg.evaluation_seeds.length) * cfg.intensities.length} lượt · ${cfg.evaluation_seeds.length * cfg.intensities.length} lượt đánh giá`;
  } catch { $('#run-count').textContent = ''; }
}

async function refreshHistory(preferred) {
  const history = await api('/api/experiments');
  const select = $('#experiment-history');
  select.replaceChildren();
  for (const item of history) {
    const option = document.createElement('option');
    option.value = item.id;
    option.textContent = `${new Date(item.created_at).toLocaleString('vi-VN')} · ${item.run_count} lượt · ${item.config.agents} tác tử`;
    select.append(option);
  }
  if (!history.length) {
    select.add(new Option('Chưa có thí nghiệm', ''));
    return;
  }
  select.value = history.some(item => item.id === preferred) ? preferred : history[0].id;
  await loadExperiment(select.value);
}

async function loadExperiment(identifier) {
  const request = ++experimentRequest;
  const experiment = await api(`/api/experiments/${identifier}`);
  if (request !== experimentRequest) return;
  activeExperiment = experiment;
  selectedRunIndex = null;
  selectedDataset = null;
  $('#run-assessment').hidden = true;
  $('#experiment-results').hidden = false;
  $('#download-report').href = `/api/experiments/${identifier}`;
  const cfg = experiment.configuration;
  $('#experiment-agents').value = cfg.base_config.agents;
  $('#experiment-steps').value = cfg.base_config.steps;
  $('#calibration-seeds').value = cfg.calibration_seeds.join(', ');
  $('#evaluation-seeds').value = cfg.evaluation_seeds.join(', ');
  $('#experiment-intensities').value = cfg.intensities.join(', ');
  updateCount();
  $('#experiment-status').className = '';
  $('#experiment-status').textContent = `Đang xem thí nghiệm lưu lúc ${new Date(experiment.created_at).toLocaleString('vi-VN')}.`;
  const evaluationRuns = experiment.report.runs.filter(row => row.split === 'evaluation');
  $('#experiment-description').textContent = `${experiment.report.runs.length} lượt tổng cộng; ${evaluationRuns.length} lượt đánh giá trên ${cfg.evaluation_seeds.length} seed × ${cfg.intensities.length} cường độ. ${cfg.base_config.agents} tác tử, ${cfg.base_config.steps} bước. Ngưỡng đã khóa: amount ${cfg.selected_thresholds.amount}, fan ${cfg.selected_thresholds.fan}, bộ luật ${cfg.selected_thresholds.rules}.`;
  renderComparison(); renderRuns();
  const first = experiment.report.runs.findIndex(row => row.split === 'evaluation');
  await selectRun(first);
}

function renderComparison() {
  if (!activeExperiment) return;
  const rows = activeExperiment.report.runs.filter(row => row.split === 'evaluation');
  const metric = $('#chart-metric').value;
  const intensities = [...new Set(rows.map(row => row.config.adaptive_intensity))].sort((a, b) => a - b);
  const groupWidth = 720 / intensities.length;
  const parts = [0, 0.5, 1].map(value => `<line x1="65" x2="805" y1="${230 - value * 190}" y2="${230 - value * 190}" stroke="#dfe5ea"/><text x="52" y="${235 - value * 190}" text-anchor="end">${value * 100}%</text>`);
  intensities.forEach((intensity, i) => {
    const group = rows.filter(row => row.config.adaptive_intensity === intensity);
    const center = 75 + groupWidth * (i + 0.5);
    const barWidth = Math.min(36, groupWidth / 5);
    Object.keys(detectorNames).forEach((detector, j) => {
      const values = group.map(row => row.result.detectors[detector][metric]);
      const value = average(values), deviation = spread(values);
      const x = center + (j - 1) * (barWidth + 5);
      const y = 230 - value * 190;
      const upper = 230 - Math.min(1, value + deviation) * 190;
      const lower = 230 - Math.max(0, value - deviation) * 190;
      parts.push(`<rect x="${x - barWidth / 2}" y="${y}" width="${barWidth}" height="${value * 190}" rx="3" fill="${detectorColors[detector]}"><title>${detectorNames[detector]} · ${metricNames[metric]}: ${percent(value)} ± ${percent(deviation)} · ${group.length} lượt</title></rect><path d="M${x},${upper} V${lower} M${x-4},${upper} H${x+4} M${x-4},${lower} H${x+4}" stroke="#17212b" fill="none"/>`);
    });
    parts.push(`<text x="${center}" y="257" text-anchor="middle">Cường độ ${intensity}</text>`);
  });
  $('#comparison-chart').innerHTML = `<title>${metricNames[metric]} trung bình theo cường độ trên seed đánh giá</title>${parts.join('')}`;
  const metrics = {};
  $('#aggregate-metrics').innerHTML = Object.keys(detectorNames).map(detector => {
    metrics[detector] = {};
    const cells = Object.keys(metricNames).map(name => {
      const values = rows.map(row => row.result.detectors[detector][name]);
      metrics[detector][name] = average(values);
      return `<td>${percent(average(values))} ± ${percent(spread(values))}</td>`;
    }).join('');
    return `<tr><th scope="row">${detectorNames[detector]}</th>${cells}</tr>`;
  }).join('');
  const bestF1 = Math.max(...Object.values(metrics).map(row => row.f1));
  const best = Object.keys(metrics).filter(name => Math.abs(metrics[name].f1 - bestF1) < 1e-10);
  const cfg = activeExperiment.configuration;
  const rulesF1 = rows.map(row => row.result.detectors.rules.f1);
  const hasPositive = rows.some(row => row.result.observed_positive_wallets > 0);
  $('#experiment-conclusion').textContent = `${hasPositive ? `${best.map(name => detectorNames[name]).join(' và ')} có F1 trung bình cao nhất trong thí nghiệm này (${percent(bestF1)}). F1 bộ luật dao động ${percent(Math.min(...rulesF1))}–${percent(Math.max(...rulesF1))}.` : 'Không có ví nhãn rủi ro trong tập đánh giá; chưa thể so sánh hiệu quả phát hiện.'} Kết quả gộp ${cfg.evaluation_seeds.length} seed đánh giá ở ${cfg.intensities.length} mức cường độ; các mức dùng lại cùng seed, không phải các mẫu độc lập hoàn toàn. Đây là mô tả dữ liệu mô phỏng, chưa chứng minh khác biệt có ý nghĩa thống kê hay hiệu quả phát hiện vi phạm trên Mainnet. Độ lệch chuẩn không phải khoảng tin cậy.`;
  $('#intensity-conclusions').replaceChildren(...intensities.map((intensity, index) => {
    const card = document.createElement('article');
    card.className = 'assessment-card';
    const title = document.createElement('h4');
    title.textContent = `Cường độ ${intensity}`;
    card.append(title);
    Object.keys(detectorNames).forEach(detector => {
      const paragraph = document.createElement('p');
      paragraph.textContent = intensityAssessment(rows, intensity, detector, intensities[index - 1]);
      card.append(paragraph);
    });
    return card;
  }));
}

function renderRuns() {
  if (!activeExperiment) return;
  const split = $('#run-split').value, detector = $('#run-detector').value;
  $('#experiment-runs').innerHTML = activeExperiment.report.runs.map((row, index) => {
    if (split !== 'all' && row.split !== split) return '';
    const metrics = row.result.detectors[detector];
    return `<tr data-run="${index}" class="${index === selectedRunIndex ? 'selected-run' : ''}"><td>${index + 1}</td><td>${row.split === 'evaluation' ? 'Đánh giá' : 'Chọn ngưỡng'}</td><td>${row.config.seed}</td><td>${row.config.adaptive_intensity}</td><td>${row.result.dataset.transfer_count}</td><td>${['tp','fp','fn','tn'].map(key => metrics[key]).join(' / ')}</td>${Object.keys(metricNames).map(key => `<td>${percent(metrics[key])}</td>`).join('')}<td class="run-comment"><details><summary>Đọc nhận xét lượt ${index + 1}</summary><p>${runAssessment(row, detector)}</p></details></td><td><button type="button" data-run="${index}" aria-label="Xem graph lượt ${index + 1}">Xem graph</button></td></tr>`;
  }).join('');
  $('#experiment-runs').querySelectorAll('button').forEach(button => button.onclick = () => selectRun(Number(button.dataset.run)).then(() => $('#selected-run-title').scrollIntoView({behavior: 'smooth'})).catch(showError));
}

async function selectRun(index) {
  const request = ++datasetRequest;
  const experiment = activeExperiment;
  const dataset = await api(`/api/experiments/${experiment.id}/runs/${index}`);
  if (request !== datasetRequest || activeExperiment !== experiment) return;
  const row = dataset.row;
  selectedRunIndex = index;
  selectedDataset = dataset;
  applyDataset(dataset, `ABM · seed ${row.config.seed} · cường độ ${row.config.adaptive_intensity}`);
  $('#selected-run-title').textContent = `Lượt ${index + 1} · ${row.split === 'evaluation' ? 'Đánh giá' : 'Chọn ngưỡng'} · seed ${row.config.seed}`;
  $('#selected-run-description').textContent = `Cường độ ${row.config.adaptive_intensity}; ${row.result.observed_wallets}/${row.result.created_agents} ví được quan sát. Ngưỡng phân loại bộ luật của thí nghiệm: ${row.result.detectors.rules.threshold}. Mức high trên graph vẫn từ 70 điểm, medium từ 40; đây là mức hiển thị, khác ngưỡng phân loại đã chọn.`;
  $('#experiment-runs').querySelectorAll('tr').forEach(tr => tr.classList.toggle('selected-run', Number(tr.dataset.run) === index));
  renderRunAssessment();
}

function renderRunAssessment() {
  if (!selectedDataset) return;
  const detector = $('#run-detector').value;
  $('#run-assessment').hidden = false;
  $('#run-conclusion').textContent = runAssessment(selectedDataset.row, detector);
  $('#assessment-title').textContent = `Nhận xét lượt ${selectedRunIndex + 1} · ${detectorNames[detector]}`;
  const names = {disperse: 'Phân tán tiền', consolidate: 'Gom tiền', relay: 'Chuyển tiếp', adaptive: 'Adaptive', normal: 'Bình thường / thanh toán hợp lệ'};
  $('#behavior-conclusions').innerHTML = Object.entries(selectedDataset.behavior_breakdown[detector]).map(([role, counts]) => `<tr><th scope="row">${names[role]}</th><td>${counts.total}</td><td>${role === 'normal' ? counts.false_positives : counts.detected}</td><td>${role === 'normal' ? '—' : counts.missed}</td><td>${behaviorAssessment(role, counts)}</td></tr>`).join('');
}

function showError(error) {
  $('#experiment-status').textContent = error.message;
  $('#experiment-status').className = 'error';
}

$('#experiment-form').addEventListener('input', updateCount);
$('#experiment-form').addEventListener('submit', async event => {
  event.preventDefault();
  try {
    const payload = configuration();
    $('#run-experiment').disabled = true;
    $('#experiment-form').setAttribute('aria-busy', 'true');
    $('#experiment-status').className = '';
    $('#experiment-status').textContent = 'Đang chạy các lượt mô phỏng và chọn ngưỡng… Kết quả sẽ được lưu khi hoàn tất.';
    const experiment = await api('/api/experiments', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
    await refreshHistory(experiment.id);
    $('#experiment-status').textContent = `Đã lưu ${experiment.report.runs.length} lượt. Bạn có thể so sánh hoặc mở graph từng lượt bên dưới.`;
  } catch (error) { showError(error); }
  finally { $('#run-experiment').disabled = false; $('#experiment-form').removeAttribute('aria-busy'); }
});
$('#experiment-history').onchange = event => { if (event.target.value) loadExperiment(event.target.value).catch(showError); };
$('#chart-metric').onchange = renderComparison;
$('#run-split').onchange = renderRuns;
$('#run-detector').onchange = () => { renderRuns(); renderRunAssessment(); };
$('#show-demo').onclick = () => loadDemo().then(() => {
  selectedRunIndex = null;
  selectedDataset = null;
  $('#run-assessment').hidden = true;
  $('#experiment-runs').querySelectorAll('tr').forEach(tr => tr.classList.remove('selected-run'));
  $('#selected-run-title').scrollIntoView({behavior: 'smooth'});
}).catch(showError);
updateCount();
loadDemo().then(() => refreshHistory()).catch(showError);
