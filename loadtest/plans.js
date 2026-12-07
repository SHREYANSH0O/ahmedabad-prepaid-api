import http from 'k6/http';
import { check } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const failures = new Rate('request_failures');
const latency = new Trend('plans_latency', true);
export const options = {
  scenarios: { ipl_peak: { executor: 'constant-arrival-rate', rate: Number(__ENV.RATE || 200), timeUnit: '1s', duration: __ENV.DURATION || '2m', gracefulStop: '5s', preAllocatedVUs: 120, maxVUs: 240 } },
  thresholds: { http_req_duration: ['p(95)<300'], http_req_failed: ['rate<0.01'], checks: ['rate>0.99'], dropped_iterations: ['count<1'], request_failures: ['rate<0.01'], plans_latency: ['p(95)<300'] },
};

export default function () {
  const res = http.get(`${__ENV.BASE_URL || 'http://localhost:8000'}/plans?circle_id=1&limit=20`, { timeout: '500ms' });
  if (res.status === 0) {
    failures.add(true);
    check(res, { 'status 200': () => false, 'page response': () => false });
    return;
  }
  latency.add(res.timings.duration);
  const ok = check(res, { 'status 200': r => r.status === 200, 'page response': r => r.json('items') !== null });
  failures.add(!ok);
}
