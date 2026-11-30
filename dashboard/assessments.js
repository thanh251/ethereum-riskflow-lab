// Descriptive statements from observed counts; no inference about unlawful activity.
function runAssessment(row, detector) {
  const m = row.result.detectors[detector];
  const positives = m.tp + m.fn, negatives = m.fp + m.tn, predicted = m.tp + m.fp;
  const context = `Seed ${row.config.seed}, cường độ ${row.config.adaptive_intensity}, ${detectorNames[detector]}, ngưỡng ${m.threshold}.`;
  if (positives + negatives === 0) return `${context} Không có ví được quan sát; chưa thể đánh giá khả năng phát hiện hoặc cảnh báo nhầm.`;
  const detection = positives
    ? `Phát hiện ${m.tp}/${positives} ví có nhãn rủi ro (recall ${percent(m.recall)}), bỏ sót ${m.fn} ví.`
    : 'Không có ví mang nhãn rủi ro được quan sát; chưa thể đánh giá recall.';
  const mistakes = negatives
    ? `Cảnh báo nhầm ${m.fp}/${negatives} ví bình thường (FPR ${percent(m.false_positive_rate)}).`
    : 'Không có ví nhãn bình thường được quan sát; chưa thể đánh giá FPR.';
  const precision = predicted
    ? `Trong ${predicted} ví bị cảnh báo, ${m.tp} ví đúng nhãn rủi ro (precision ${percent(m.precision)}).`
    : 'Không phát cảnh báo; precision chưa xác định.';
  const caveat = row.split === 'calibration'
    ? 'Đây là lượt dùng chọn ngưỡng, không phải bằng chứng đánh giá độc lập.'
    : 'Đây là kết quả của riêng lượt đánh giá này, chưa thể suy rộng từ một seed.';
  return `${context} ${detection} ${mistakes} ${precision} ${caveat}`;
}

function intensityAssessment(rows, intensity, detector, previousIntensity) {
  const group = rows.filter(row => row.split === 'evaluation' && row.config.adaptive_intensity === intensity);
  const name = detectorNames[detector];
  const positives = group.reduce((sum, row) => sum + row.result.detectors[detector].tp + row.result.detectors[detector].fn, 0);
  if (!positives) return `${name}: không có ví nhãn rủi ro được quan sát trong nhóm này; chưa thể so sánh hiệu quả phát hiện.`;
  const values = group.map(row => row.result.detectors[detector].f1);
  const meanF1 = values.reduce((sum, value) => sum + value, 0) / values.length;
  const withNegatives = group.filter(row => row.result.detectors[detector].fp + row.result.detectors[detector].tn > 0);
  const falseAlarm = withNegatives.length
    ? `FPR trung bình ${percent(withNegatives.reduce((sum, row) => sum + row.result.detectors[detector].false_positive_rate, 0) / withNegatives.length)} trên ${withNegatives.length} lượt có ví bình thường.`
    : 'Không có ví bình thường để đánh giá FPR.';
  let comparison = '';
  if (previousIntensity !== undefined) {
    const previous = rows.filter(row => row.split === 'evaluation' && row.config.adaptive_intensity === previousIntensity);
    const paired = group.map(row => {
      const before = previous.find(candidate => candidate.config.seed === row.config.seed);
      return before ? row.result.detectors[detector].f1 - before.result.detectors[detector].f1 : null;
    }).filter(value => value !== null);
    if (paired.length) {
      const change = paired.reduce((sum, value) => sum + value, 0) / paired.length;
      comparison = Math.abs(change) < 1e-10
        ? ` F1 trung bình không đổi so với cường độ ${previousIntensity} trên ${paired.length} seed ghép cặp.`
        : ` F1 trung bình ${change > 0 ? 'tăng' : 'giảm'} ${(Math.abs(change) * 100).toLocaleString('vi-VN', {maximumFractionDigits: 2})} điểm phần trăm so với cường độ ${previousIntensity} trên ${paired.length} seed ghép cặp.`;
    }
  }
  return `${name}: F1 trung bình ${percent(meanF1)}, dao động ${percent(Math.min(...values))}–${percent(Math.max(...values))} qua ${group.length} seed. ${falseAlarm}${comparison}${group.length === 1 ? ' Chỉ một seed: chưa đánh giá được biến thiên giữa các seed.' : ''} Chưa kiểm định ý nghĩa thống kê; cường độ chỉ thay đổi một phần hành vi trong bộ sinh.`;
}

function behaviorAssessment(role, counts) {
  if (!counts.total) return 'Không có ví thuộc nhóm này được quan sát; chưa có dữ liệu để nhận xét.';
  if (role === 'normal') return `Cảnh báo nhầm ${counts.false_positives}/${counts.total} ví nhãn bình thường (FPR ${percent(counts.false_positive_rate)}).`;
  return `Phát hiện ${counts.detected}/${counts.total} ví, bỏ sót ${counts.missed}; recall ${percent(counts.recall)} trong nhóm của lượt này.`;
}
