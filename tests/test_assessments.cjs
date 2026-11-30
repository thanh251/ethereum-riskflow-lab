const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const context = {detectorNames: {rules: 'Bộ luật'}, percent: value => `${Math.round(value * 100)}%`};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../dashboard/assessments.js'), 'utf8'), context);
const row = (counts = {}, split = 'evaluation', intensity = 0, seed = 201) => ({split,
  config: {seed, adaptive_intensity: intensity}, result: {detectors: {rules: {
    tp: 12, fp: 8, fn: 3, tn: 78, precision: 0.6, recall: 0.8, f1: 0.6857,
    false_positive_rate: 8 / 86, threshold: 20, ...counts,
  }}}});

test('run explanation matches counts and identifies calibration', () => {
  const text = context.runAssessment(row(), 'rules');
  assert.match(text, /12\/15/);
  assert.match(text, /bỏ sót 3/);
  assert.match(text, /8\/86/);
  assert.match(text, /20 ví bị cảnh báo/);
  assert.match(context.runAssessment(row({}, 'calibration'), 'rules'), /không phải bằng chứng đánh giá độc lập/);
});

test('empty, no-positive, no-negative and no-prediction cases remain inconclusive', () => {
  const empty = context.runAssessment(row({tp: 0, fp: 0, fn: 0, tn: 0}), 'rules');
  assert.match(empty, /Không có ví được quan sát/);
  const negative = context.runAssessment(row({tp: 0, fp: 0, fn: 0, tn: 4}), 'rules');
  assert.match(negative, /chưa thể đánh giá recall/);
  assert.match(negative, /precision chưa xác định/);
  assert.match(context.runAssessment(row({fp: 0, tn: 0}), 'rules'), /chưa thể đánh giá FPR/);
  assert.doesNotMatch(empty + negative, /NaN|Infinity/);
});

test('intensity comparison pairs equal seeds and uses percentage points', () => {
  const rows = [row({f1: 0.6}, 'evaluation', 0), row({f1: 0.8}, 'evaluation', 1),
                row({f1: 1}, 'calibration', 1)];
  const text = context.intensityAssessment(rows, 1, 'rules', 0);
  assert.match(text, /80%/);
  assert.match(text, /tăng 20 điểm phần trăm/);
  assert.match(text, /1 seed ghép cặp/);
  assert.match(text, /Chỉ một seed/);
  assert.doesNotMatch(context.intensityAssessment([row({tp: 0, fn: 0})], 0, 'rules'), /cao nhất|100%/);
});

test('behavior explanations distinguish missed risks, false alarms and absent groups', () => {
  assert.match(context.behaviorAssessment('relay', {total: 5, detected: 3, missed: 2, recall: 0.6}), /3\/5 ví, bỏ sót 2/);
  assert.match(context.behaviorAssessment('normal', {total: 10, false_positives: 2, false_positive_rate: 0.2}), /Cảnh báo nhầm 2\/10/);
  assert.match(context.behaviorAssessment('adaptive', {total: 0, recall: null}), /chưa có dữ liệu/);
});
