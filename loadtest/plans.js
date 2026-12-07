import http from 'k6/http';
import { check } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const failures = new Rate('request_failures');
const latency = new Trend('plans_latency', true);
export const options = {
  scenarios: { ipl_peak: { executor: 'constant-arrival-rate', rate: 200, timeUnit: '1s', duration: __ENV.DURATION || '2m', preAllocatedVUs: 80, maxVUs: 500 } },
  thresholds: { http_req_duration: ['p(95)<300'], request_failures: ['rate<0.01'], plans_latency: ['p(95)<300'] },
};

export default function () {
  const res = http.get(`${__ENV.BASE_URL || 'http://localhost:8000'}/plans?circle_id=1&limit=20`);
  latency.add(res.timings.duration);
  const ok = check(res, { 'status 200': r => r.status === 200, 'page response': r => r.json('items') !== null });
  failures.add(!ok);
}
